"""Drives a logged-in Viber Desktop running on a virtual X display.

Viber has no official API for personal accounts, so this module controls
the desktop app the way a person would: it opens a chat with a
viber://chat?number=... link, pastes the text through the clipboard and
presses Enter.
"""
import os
import re
import subprocess
import threading
import time

DISPLAY = os.environ.get("DISPLAY", ":99")
VIBER_BIN = os.environ.get("VIBER_BIN", "/opt/viber/Viber")
CHAT_OPEN_DELAY = float(os.environ.get("CHAT_OPEN_DELAY", "2.5"))
SEND_MIN_INTERVAL = float(os.environ.get("SEND_MIN_INTERVAL", "3"))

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
