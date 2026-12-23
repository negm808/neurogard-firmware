"""Show a QR code on the laptop that the phone app scans to connect (address + access token).

Run while the backend is running:  scripts\\connect_phone.ps1
The token is never printed; it is only inside the QR page, which is written to data/ (git-ignored,
never part of the submission zip) and deleted a few seconds after the browser has opened it.
"""
from __future__ import annotations

import ipaddress
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

import segno

ROOT = Path(__file__).resolve().parents[1]
PORT = int(os.getenv("BACKEND_PORT", "8100"))


def read_token() -> str:
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("BRACELET_ADMIN_TOKEN="):
                return line.split("=", 1)[1].strip().strip('"\'')
    return os.getenv("BRACELET_ADMIN_TOKEN", "")


def lan_ips() -> list[str]:
    """Private IPv4 addresses of this laptop, the default-route one first."""
    found: list[str] = []
    try:  # UDP connect sends no packet; it only asks Windows which interface would be used
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.254.254.254", 1))
            found.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        found += socket.gethostbyname_ex(socket.gethostname())[2]
    except OSError:
        pass
    out = []
    for ip in found:
        a = ipaddress.ip_address(ip)
        if a.is_private and not a.is_loopback and not a.is_link_local and ip not in out:
            out.append(ip)
    return out


def backend_ok(ip: str) -> bool:
    try:
        with urllib.request.urlopen(f"http://{ip}:{PORT}/health", timeout=3) as r:
            return json.load(r).get("status") == "ok"
    except Exception:
        return False


def public_networks() -> list[str]:
    """Wi-Fi networks Windows treats as Public."""
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-NetConnectionProfile | Where-Object NetworkCategory -eq 'Public' | ForEach-Object Name"],
            capture_output=True, text=True, timeout=15).stdout
        return [l.strip() for l in out.splitlines() if l.strip()]
    except Exception:
        return []


def main() -> int:
    token = read_token()
    if not token:
        print("BRACELET_ADMIN_TOKEN is empty in .env - generate tokens first (see README).")
        return 1
    ips = [ip for ip in lan_ips() if backend_ok(ip)]
    if not ips:
        print(f"The backend is not reachable on any Wi-Fi address on port {PORT}.")
        print("Start it first:  scripts\\run_backend.ps1   (and connect the laptop to Wi-Fi)")
        return 1
    url = f"http://{ips[0]}:{PORT}"
    payload = "memoryassistant://connect?" + urlencode({"url": url, "token": token})
    qr = segno.make(payload, error="m")

    pub = public_networks()
    warn = ""
    html = f"""<!doctype html><html lang=ar dir=rtl><meta charset=utf-8><title>اتصال الموبايل</title>
<style>body{{font-family:Segoe UI,Tahoma,sans-serif;background:#f4f0ff;color:#2a1f4f;text-align:center;padding:24px}}
.card{{display:inline-block;background:#fff;border-radius:28px;padding:28px 36px;box-shadow:0 12px 40px #7c5cff33}}
h1{{margin:0 0 8px}} ol{{text-align:right;display:inline-block;font-size:18px;line-height:1.9}}
code{{direction:ltr;display:inline-block;background:#efeaff;border-radius:8px;padding:2px 10px;font-size:20px}}
.warn{{color:#b3261e;font-weight:700;max-width:560px;margin:12px auto}}</style>
<div class=card><h1>وصّل الموبايل بمساعد الذاكرة</h1>
{qr.svg_inline(scale=9, dark="#2a1f4f", light="#ffffff")}
<p>عنوان اللاب: <code>{url}</code></p>{warn}
<ol><li>الموبايل يكون على نفس الواي فاي بتاع اللاب.</li>
<li>افتح التطبيق ← «اتصال» ← «امسح الكود من اللاب».</li>
<li>وجّه الكاميرا على الكود ده.</li></ol></div></html>"""
    out = ROOT / "data" / "connect_phone_qr.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"Backend address for the phone: {url}")
    try:
        os.startfile(out)  # noqa: S606 (Windows only, local file)
        time.sleep(8)      # the browser has loaded the page by then; it stays on screen
    finally:
        out.unlink(missing_ok=True)  # the token never stays on disk, even if this script is killed later
    print("QR opened in the browser (the file is already deleted). It contains the access token:")
    print("don't share a screenshot of it, and close the browser tab after the phone connects.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
