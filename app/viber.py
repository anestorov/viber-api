"""Drives a logged-in Viber Desktop running on a virtual X display.

Viber has no official API for personal accounts, so this module controls
the desktop app the way a person would: it opens a chat with a
viber://chat?number=... link, pastes the text through the clipboard and
presses Enter.
"""
import os
import re
import sqlite3
import subprocess
import threading
import time

DISPLAY = os.environ.get("DISPLAY", ":99")
VIBER_BIN = os.environ.get("VIBER_BIN", "/opt/viber/Viber")
CHAT_OPEN_DELAY = float(os.environ.get("CHAT_OPEN_DELAY", "2.5"))
SEND_MIN_INTERVAL = float(os.environ.get("SEND_MIN_INTERVAL", "3"))
VIBER_DATA_DIR = os.environ.get(
    "VIBER_DATA_DIR", os.path.join(os.path.expanduser("~"), ".ViberPC"))

_ENV = {**os.environ, "DISPLAY": DISPLAY}
_lock = threading.Lock()
_last_send = 0.0

PHONE_RE = re.compile(r"^\+?\d{7,15}$")


class ViberError(RuntimeError):
    pass


def _run(cmd, input_bytes=None, timeout=10):
    try:
        r = subprocess.run(cmd, env=_ENV, input=input_bytes, timeout=timeout,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except FileNotFoundError:
        raise ViberError(f"{cmd[0]} is not installed - run install.sh")
    except subprocess.TimeoutExpired:
        raise ViberError(f"{cmd[0]} timed out")
    if r.returncode != 0:
        raise ViberError(f"{cmd[0]} failed: {r.stderr.decode(errors='replace').strip()}")
    return r.stdout


def normalize_phone(phone: str) -> str:
    """Return digits only (international format, no '+')."""
    p = re.sub(r"[\s\-().]", "", phone)
    if p.startswith("00"):
        p = p[2:]
    if not PHONE_RE.match(p):
        raise ViberError("phone must be in international format, e.g. +359888123456")
    return p.lstrip("+")


def find_window() -> str:
    try:
        out = _run(["xdotool", "search", "--onlyvisible", "--class", "Viber"])
    except ViberError:
        raise ViberError("Viber window not found - is Viber running and logged in?")
    ids = out.decode().split()
    if not ids:
        raise ViberError("Viber window not found")
    return ids[-1]


def _set_clipboard(text: str):
    # xclip forks to serve the clipboard, so its output must not be piped.
    subprocess.run(["xclip", "-selection", "clipboard", "-i"], env=_ENV,
                   input=text.encode("utf-8"), timeout=5, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def open_chat(digits: str):
    # A second Viber process hands the link to the running instance and exits.
    subprocess.Popen([VIBER_BIN, f"viber://chat?number=%2B{digits}"], env=_ENV,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    time.sleep(CHAT_OPEN_DELAY)


def send_message(phone: str, text: str) -> dict:
    global _last_send
    if not text.strip():
        raise ViberError("text is empty")
    digits = normalize_phone(phone)

    with _lock:
        wait = SEND_MIN_INTERVAL - (time.monotonic() - _last_send)
        if wait > 0:
            time.sleep(wait)

        open_chat(digits)
        wid = find_window()
        _run(["xdotool", "windowactivate", "--sync", wid])
        _set_clipboard(text)
        _run(["xdotool", "key", "--clearmodifiers", "ctrl+v"])
        time.sleep(0.4)
        _run(["xdotool", "key", "--clearmodifiers", "Return"])
        time.sleep(0.5)

        _last_send = time.monotonic()
    return {"to": "+" + digits, "status": "sent"}


def screenshot_png() -> bytes:
    return _run(["import", "-window", "root", "png:-"], timeout=15)


def is_running() -> bool:
    try:
        find_window()
        return True
    except ViberError:
        return False


def _viber_pids() -> list[int]:
    exe = os.path.basename(VIBER_BIN)
    pids = []
    for d in os.listdir("/proc"):
        if not d.isdigit():
            continue
        try:
            with open(f"/proc/{d}/cmdline", "rb") as f:
                argv0 = f.read().split(b"\0", 1)[0].decode(errors="replace")
        except OSError:
            continue
        if os.path.basename(argv0) == exe:
            pids.append(int(d))
    return pids


def _is_loopback(hex_ip: str) -> bool:
    if len(hex_ip) == 8:                       # IPv4, little-endian
        return hex_ip.endswith("7F")
    if hex_ip == "00000000000000000000000001000000":
        return True                            # ::1
    # ::ffff:127.x.x.x
    return hex_ip.startswith("0000000000000000FFFF0000") and hex_ip.endswith("7F")


def _server_connections(pids: list[int]) -> int:
    """Count established TCP connections from Viber to non-loopback hosts."""
    inodes = set()
    for pid in pids:
        try:
            for fd in os.listdir(f"/proc/{pid}/fd"):
                try:
                    link = os.readlink(f"/proc/{pid}/fd/{fd}")
                except OSError:
                    continue
                if link.startswith("socket:["):
                    inodes.add(link[8:-1])
        except OSError:
            continue
    count = 0
    for table in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            with open(table) as f:
                next(f)
                for line in f:
                    cols = line.split()
                    remote_ip = cols[2].split(":")[0]
                    if cols[3] == "01" and cols[9] in inodes and not _is_loopback(remote_ip):
                        count += 1
        except OSError:
            continue
    return count


def _account() -> dict | None:
    """The default account from Viber's config.db (no tokens are read)."""
    path = os.path.join(VIBER_DATA_DIR, "config.db")
    if not os.path.exists(path):
        return None
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=2)
        try:
            row = con.execute(
                "SELECT ID, IsValid FROM Accounts ORDER BY IsDefault DESC LIMIT 1"
            ).fetchone()
        finally:
            con.close()
    except sqlite3.Error:
        return None
    if not row:
        return None
    return {"number": "+" + str(row[0]).lstrip("+"), "valid": bool(row[1])}


def status() -> dict:
    """Process, window, login and server-connection state of Viber.

    state is one of: not_running, not_logged_in, offline, connected.
    """
    pids = _viber_pids()
    window = is_running()
    account = _account()
    logged_in = bool(account and account["valid"])
    connections = _server_connections(pids) if pids else 0

    if not pids or not window:
        state = "not_running"
    elif not logged_in:
        state = "not_logged_in"
    elif connections == 0:
        state = "offline"
    else:
        state = "connected"

    return {
        "state": state,
        "connected": state == "connected",
        "process_running": bool(pids),
        "window": window,
        "logged_in": logged_in,
        "account": account["number"] if account else None,
        "server_connections": connections,
    }
