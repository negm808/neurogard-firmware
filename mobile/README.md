# Memory Assistant — Flutter Android app

Second frontend for the Alzheimer Assistant. All AI (HuBERT STT, KemeTone TTS, InsightFace) and
all data stay on the laptop; the phone talks to `backend/` (FastAPI, port 8100) over the home Wi-Fi.
This is now the only frontend (Streamlit was retired 2026-11-29).

- **Patient mode:** big microphone orb, "who is this?", today's reminders, important memories, help.
  Long-press the greeting to switch to caregiver mode.
- **Caregiver mode:** dashboard, people (+ face photos), memories, reminders, devices, alerts, settings.
- Arabic-first (RTL, Cairo font), English available. State: Riverpod. HTTP: dio. Navigation: go_router.

## Setup (this PC)
```powershell
# tools live on D: (see docs/FLUTTER_IMPLEMENTATION_PLAN.md §5)
$env:Path = "D:\dev_tools\flutter\bin;D:\dev_tools\android-sdk\platform-tools;$env:Path"
$env:GRADLE_USER_HOME = "D:\dev_tools\gradle"; $env:PUB_CACHE = "D:\dev_tools\pub-cache"
cd D:\Alzheimer_Assistant\mobile
flutter pub get
flutter run            # phone connected by USB with USB debugging on
```
Network (done on this PC 2026-11-29): Windows Firewall rule
"Alzheimer Assistant backend (TCP 8100, private only)" allows port 8100 on **Private** networks only,
and the home Wi-Fi is set to Private. On a new network: mark it Private in Windows settings (only if you
trust it), or test over USB with `adb reverse tcp:8100 tcp:8100` and the address `127.0.0.1:8100`.

In the app: enter the laptop's Wi-Fi IPv4 (e.g. `192.168.1.3:8100`) and the access token
(scan the QR from `scripts\connect_phone.ps1`, or type `BRACELET_ADMIN_TOKEN` from the project `.env`). The token is kept in Android secure storage.
Optional build-time defaults: `--dart-define=API_BASE_URL=http://192.168.1.3:8100`.

## Tests
```powershell
flutter analyze
flutter test test/widget_test.dart          # UI, navigation, RTL, sizes, error states (test-only API double)
flutter test test/api_integration_test.dart --dart-define=API_BASE_URL=http://127.0.0.1:8100 --dart-define=API_TOKEN=<token>
```
`test/data/question_synthetic_kemetone.wav` is **synthetic** speech used only to exercise the
phone→HuBERT path; it says nothing about real-world recognition accuracy.

Status per feature: `../docs/FEATURE_PARITY_CHECKLIST.md`.
