"""Is the internet the kind you want to download on? (Wi-Fi only switch.)"""

from __future__ import annotations

import shutil
import subprocess


def connection_kind(runner=subprocess.run) -> str:
    """'wifi', 'ethernet', 'mobile' (modem, phone tethering by USB or Bluetooth), 'none' or 'unknown'."""
    if not shutil.which("nmcli") and runner is subprocess.run:
        return "unknown"
    try:
        res = runner(["nmcli", "-t", "-f", "TYPE,STATE,DEVICE", "device"], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    kinds = []
    for line in (res.stdout or "").splitlines():
        parts = line.split(":")
        if len(parts) < 2 or parts[1] not in ("connected", "connected (externally)"):
            continue
        t = parts[0]
        if t == "wifi":
            kinds.append("wifi")
        elif t == "ethernet":
            kinds.append("ethernet")
        elif t in ("gsm", "cdma", "bt", "modem", "wwan"):
            kinds.append("mobile")
    for k in ("ethernet", "wifi", "mobile"):
        if k in kinds:
            return k
    return "none" if res.returncode == 0 else "unknown"


def metered(runner=subprocess.run) -> bool | None:
    """NetworkManager's own guess: phone hotspots are usually marked metered."""
    try:
        res = runner(["nmcli", "-t", "-f", "GENERAL.METERED", "device", "show"], capture_output=True, text=True,
                     timeout=5)
    except (OSError, subprocess.SubprocessError):
        return None
    vals = [ln.split(":", 1)[1] for ln in (res.stdout or "").splitlines() if ln.startswith("GENERAL.METERED:")]
    if any(v.startswith("yes") for v in vals):
        return True
    if vals:
        return False
    return None


def allowed(wifi_only: bool, runner=subprocess.run) -> tuple[bool, str]:
    """(may we download now, why not)."""
    if not wifi_only:
        return True, ""
    kind = connection_kind(runner)
    if kind == "unknown":
        return True, ""          # can't tell: don't block
    if kind == "none":
        return False, "No internet connection."
    if kind == "mobile":
        return False, "On mobile data: waiting for Wi-Fi (switch off 'Only on Wi-Fi' to download anyway)."
    if metered(runner):
        return False, "This Wi-Fi is marked as metered (a phone hotspot?): waiting for another Wi-Fi."
    return True, ""
