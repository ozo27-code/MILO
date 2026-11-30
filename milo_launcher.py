import os
import re
import socket
import subprocess
import sys
import time

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_SCRIPT = os.path.join(PROJECT_DIR, "backend", "main.py")
PYTHON_EXE = re.sub(r"pythonw\.exe$", "python.exe", sys.executable, flags=re.IGNORECASE)
WS_PORT = 8765


def is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def is_esp32_usb_plugged() -> bool:
    cmd = (
        "Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | "
        "Where-Object { $_.InstanceId -match 'VID_303A|VID_1A86|VID_10C4' }"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", cmd],
            stderr=subprocess.DEVNULL,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return bool(out.strip())
    except Exception:
        return False


def is_esp32_wifi_alive() -> bool:
    try:
        out = subprocess.check_output(
            ["arp", "-a"],
            stderr=subprocess.DEVNULL,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        for octet in set(re.findall(r"192\.168\.137\.(\d+)", out)):
            n = int(octet)
            if 2 <= n <= 254:
                ip = f"192.168.137.{n}"
                res = subprocess.run(
                    ["ping", "-n", "1", "-w", "250", ip],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if res.returncode == 0:
                    return True
    except Exception:
        pass
    return False


def main() -> None:
    proc = None
    cooldown_until = 0.0

    while True:
        if proc is not None and proc.poll() is not None:
            proc = None
            cooldown_until = time.monotonic() + 15.0

        if time.monotonic() >= cooldown_until and proc is None and not is_port_open(WS_PORT):
            if is_esp32_usb_plugged() or is_esp32_wifi_alive():
                flags = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
                proc = subprocess.Popen(
                    [PYTHON_EXE, BACKEND_SCRIPT],
                    cwd=PROJECT_DIR,
                    creationflags=flags,
                )
                time.sleep(6.0)

        time.sleep(2.5)


if __name__ == "__main__":
    main()
