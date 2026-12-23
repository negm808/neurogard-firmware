$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root ".venv\Scripts\python.exe"
$ruleName = "Alzheimer Smart Bracelet Backend TCP 8100"
$groupName = "Alzheimer Smart Safety Bracelet"

$identity = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = [Security.Principal.WindowsPrincipal]::new($identity)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    throw "Run this firewall setup through scripts/connect_phone.ps1 and approve its Windows administrator prompt."
}
if (-not (Test-Path -LiteralPath $python)) {
    throw "Project Python executable was not found at $python."
}

$rule = Get-NetFirewallRule -PolicyStore PersistentStore -ErrorAction SilentlyContinue |
    Where-Object Name -eq $ruleName | Select-Object -First 1
if (-not $rule) {
    New-NetFirewallRule -Name $ruleName -DisplayName $ruleName -Group $groupName `
        -Enabled True -Direction Inbound -Action Allow -Profile Public `
        -Program $python -Protocol TCP -LocalPort 8100 -RemoteAddress LocalSubnet | Out-Null
} else {
    Set-NetFirewallRule -InputObject $rule -Enabled True -Direction Inbound -Action Allow `
        -Profile Public -Program $python | Out-Null
    $rule | Set-NetFirewallPortFilter -Protocol TCP -LocalPort 8100 | Out-Null
    $rule | Set-NetFirewallAddressFilter -RemoteAddress LocalSubnet | Out-Null
}

$verified = Get-NetFirewallRule -PolicyStore PersistentStore -Name $ruleName
$ports = $verified | Get-NetFirewallPortFilter
$addresses = $verified | Get-NetFirewallAddressFilter
$app = $verified | Get-NetFirewallApplicationFilter
if ($verified.Enabled -ne "True" -or $verified.Direction -ne "Inbound" -or
    $verified.Action -ne "Allow" -or $verified.Profile.ToString() -ne "Public" -or
    $ports.Protocol -ne "TCP" -or $ports.LocalPort -notcontains "8100" -or
    $addresses.RemoteAddress -notcontains "LocalSubnet" -or $app.Program -ne $python) {
    throw "The project firewall rule did not match the requested settings."
}
Write-Host "Configured project firewall rule: inbound TCP 8100, Allow, Public, LocalSubnet."
