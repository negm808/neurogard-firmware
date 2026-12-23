# Maintain the project-scoped Public-profile rule before showing the phone QR.
$root = Split-Path -Parent $PSScriptRoot
$ensureFirewall = Join-Path $PSScriptRoot "ensure_phone_firewall.ps1"
$expectedProgram = Join-Path $root ".venv\Scripts\python.exe"
$ruleName = "Alzheimer Smart Bracelet Backend TCP 8100"
$rule = Get-NetFirewallRule -PolicyStore ActiveStore -ErrorAction SilentlyContinue |
    Where-Object Name -eq $ruleName | Select-Object -First 1
$firewallReady = $false
if ($rule -and $rule.Enabled -eq "True" -and $rule.Direction -eq "Inbound" -and
    $rule.Action -eq "Allow" -and $rule.Profile.ToString() -eq "Public") {
    $portFilter = $rule | Get-NetFirewallPortFilter
    $addressFilter = $rule | Get-NetFirewallAddressFilter
    $programFilter = $rule | Get-NetFirewallApplicationFilter
    $firewallReady = ($portFilter.Protocol -eq "TCP" -and
        ($portFilter.LocalPort -contains "8100") -and
        ($addressFilter.RemoteAddress -contains "LocalSubnet") -and
        $programFilter.Program -eq $expectedProgram)
}
if (-not $firewallReady) {
    Write-Host "Configuring the project firewall rule. Windows may ask for administrator approval."
    $arguments = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$ensureFirewall`"")
    $elevated = Start-Process -FilePath "powershell.exe" -Verb RunAs -Wait -PassThru -ArgumentList $arguments
    if ($elevated.ExitCode -ne 0) {
        throw "Firewall rule setup did not complete (exit code $($elevated.ExitCode))."
    }
}
& (Join-Path $root ".venv\Scripts\python.exe") -X utf8 (Join-Path $PSScriptRoot "connect_phone.py")
