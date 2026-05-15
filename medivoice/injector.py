"""Insert text into whatever Win32/UWP control currently has focus.

We use the lowest common denominator that works in every textbox we've
tested (Notepad, Word, Outlook, Teams, Edge/Chrome content-editables,
Epic Hyperspace, Cerner PowerChart, RDP guests): SendInput with Unicode
keystrokes. For long blocks we fall back to clipboard-paste because
SendInput at one WM_CHAR per glyph is slow at >~250 chars.

This module is Windows-only by design. On non-Windows it degrades to a
stub so the rest of the app can still be unit-tested.
"""

from __future__ import annotations

import collections
import ctypes
import logging
import sys
import time
from ctypes import wintypes
from dataclasses import dataclass

log = logging.getLogger(__name__)


# ----------------------------------------------------------------- Win32 ABI

if sys.platform == "win32":
    user32 = ctypes.WinDLL("user32", use_last_error=True)

    INPUT_KEYBOARD = 1
    KEYEVENTF_KEYUP = 0x0002
    KEYEVENTF_UNICODE = 0x0004
    KEYEVENTF_SCANCODE = 0x0008

    ULONG_PTR = ctypes.c_size_t

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _INPUTunion(ctypes.Union):
        _fields_ = [("ki", KEYBDINPUT)]

    class INPUT(ctypes.Structure):
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]

    SendInput = user32.SendInput
    SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
    SendInput.restype = wintypes.UINT


def _key_event(scan: int, flags: int) -> "INPUT":
    inp = INPUT(type=INPUT_KEYBOARD)
    inp.ki = KEYBDINPUT(wVk=0, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def _send(inputs: list["INPUT"]) -> None:
    n = len(inputs)
    if n == 0:
        return
    arr = (INPUT * n)(*inputs)
    sent = SendInput(n, arr, ctypes.sizeof(INPUT))
    if sent != n:
        err = ctypes.get_last_error()
        log.warning("SendInput sent %d/%d (err=%d)", sent, n, err)


# --------------------------------------------------------------- public API

@dataclass
class InjectedAction:
    """Recorded so we can implement 'undo last utterance' via backspace."""
    char_count: int
    description: str


class Injector:
    """Stateless w.r.t. focus — relies on the OS to deliver to whatever has it."""

    def __init__(self, *, clipboard_threshold: int = 240) -> None:
        self._history: collections.deque[InjectedAction] = collections.deque(maxlen=32)
        self._clip_threshold = clipboard_threshold

    # ---------------------------------------------------------------- typing

    def type_text(self, text: str) -> None:
        if not text:
            return
        if sys.platform != "win32":
            log.info("[stub] would type: %r", text)
            self._history.append(InjectedAction(len(text), "type"))
            return

        if len(text) >= self._clip_threshold:
            if self._paste_via_clipboard(text):
                self._history.append(InjectedAction(len(text), "paste"))
                return
            # fall through to SendInput on clipboard failure

        inputs: list[INPUT] = []
        for ch in text:
            # Surrogate pairs are emitted as two UTF-16 code units, which is
            # exactly what KEYEVENTF_UNICODE expects.
            for code in _utf16_units(ch):
                inputs.append(_key_event(code, KEYEVENTF_UNICODE))
                inputs.append(_key_event(code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP))
            # Batch in chunks so a 4-KB transcript doesn't allocate one huge array.
            if len(inputs) >= 256:
                _send(inputs)
                inputs.clear()
        if inputs:
            _send(inputs)
        self._history.append(InjectedAction(len(text), "type"))

    # ----------------------------------------------------------- key commands

    def press(self, vk: int, *, modifiers: tuple[int, ...] = ()) -> None:
        """Tap a virtual-key code with optional modifiers. Used by voice cmds."""
        if sys.platform != "win32":
            log.info("[stub] would press vk=%#x mods=%s", vk, modifiers)
            return
        events: list[INPUT] = []
        for m in modifiers:
            events.append(_vk_event(m, down=True))
        events.append(_vk_event(vk, down=True))
        events.append(_vk_event(vk, down=False))
        for m in reversed(modifiers):
            events.append(_vk_event(m, down=False))
        _send(events)

    # -------------------------------------------------------------------- undo

    def undo_last(self) -> bool:
        """Backspace out the most recently injected utterance."""
        if not self._history:
            return False
        last = self._history.pop()
        if last.description == "paste" and sys.platform == "win32":
            # Ctrl+Z is much faster and respects app-specific undo grouping.
            self.press(VK_Z, modifiers=(VK_CONTROL,))
            return True
        # Otherwise emit backspaces. Capped to a sane number to avoid runaway.
        for _ in range(min(last.char_count, 4096)):
            self.press(VK_BACK)
        return True

    # ------------------------------------------------------------ clipboard

    def _paste_via_clipboard(self, text: str) -> bool:
        try:
            import pyperclip
            prior = ""
            try:
                prior = pyperclip.paste()
            except Exception:
                prior = ""
            pyperclip.copy(text)
            # Small settle so apps that watch the clipboard latch the new contents.
            time.sleep(0.02)
            self.press(VK_V, modifiers=(VK_CONTROL,))
            # Best-effort restore the user's prior clipboard after a beat.
            if prior:
                time.sleep(0.15)
                try:
                    pyperclip.copy(prior)
                except Exception:
                    pass
            return True
        except Exception:
            log.exception("Clipboard paste failed; falling back to SendInput")
            return False


# ------------------------------------------------------------ VK helpers

VK_BACK = 0x08
VK_CONTROL = 0x11
VK_SHIFT = 0x10
VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_HOME = 0x24
VK_END = 0x23
VK_RETURN = 0x0D
VK_TAB = 0x09
VK_DELETE = 0x2E
VK_V = 0x56
VK_Z = 0x5A
VK_A = 0x41


def _vk_event(vk: int, *, down: bool) -> "INPUT":
    inp = INPUT(type=INPUT_KEYBOARD)
    flags = 0 if down else KEYEVENTF_KEYUP
    inp.ki = KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0)
    return inp


def _utf16_units(ch: str) -> list[int]:
    # ch is one Python code point; encode-to-UTF-16-LE then split into u16s.
    b = ch.encode("utf-16-le")
    return [int.from_bytes(b[i : i + 2], "little") for i in range(0, len(b), 2)]
