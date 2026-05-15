"""Global hotkey wiring.

We use the `keyboard` library because it gives us a process-wide hook
that works whether or not our window has focus, plus push-to-talk via
press/release events. The library requires admin only when the foreground
process itself was elevated (e.g. dictating into Task Manager) — for
day-to-day use it works fine under a standard user.
"""

from __future__ import annotations

import logging
from typing import Callable

log = logging.getLogger(__name__)


class HotkeyManager:
    def __init__(self) -> None:
        self._registrations: list[object] = []
        self._ptt_active = False
        self._on_ptt_change: Callable[[bool], None] | None = None

    def register_toggle(self, combo: str, callback: Callable[[], None]) -> None:
        try:
            import keyboard
            ref = keyboard.add_hotkey(combo, callback, suppress=False, trigger_on_release=False)
            self._registrations.append(ref)
            log.info("Registered toggle hotkey: %s", combo)
        except Exception:
            log.exception("Failed to register toggle hotkey %r", combo)

    def register_undo(self, combo: str, callback: Callable[[], None]) -> None:
        try:
            import keyboard
            ref = keyboard.add_hotkey(combo, callback, suppress=False)
            self._registrations.append(ref)
            log.info("Registered undo hotkey: %s", combo)
        except Exception:
            log.exception("Failed to register undo hotkey %r", combo)

    def register_push_to_talk(self, combo: str, on_change: Callable[[bool], None]) -> None:
        """`on_change(True)` on press, `on_change(False)` on release."""
        self._on_ptt_change = on_change
        try:
            import keyboard

            def _down(_e: object) -> None:
                if not self._ptt_active:
                    self._ptt_active = True
                    on_change(True)

            def _up(_e: object) -> None:
                if self._ptt_active:
                    self._ptt_active = False
                    on_change(False)

            # `keyboard.on_press_key` matches a single key; for multi-key combos
            # we fall back to a hotkey toggling state on press only, which is
            # not ideal — keep PTT bound to a single modifier like "right ctrl".
            if "+" in combo:
                log.warning("Push-to-talk works best on a single key; got %r", combo)
                ref = keyboard.add_hotkey(combo, lambda: on_change(not self._ptt_active))
                self._registrations.append(ref)
                return

            d = keyboard.on_press_key(combo, _down, suppress=False)
            u = keyboard.on_release_key(combo, _up, suppress=False)
            self._registrations.extend([d, u])
            log.info("Registered push-to-talk: %s", combo)
        except Exception:
            log.exception("Failed to register push-to-talk %r", combo)

    def unregister_all(self) -> None:
        try:
            import keyboard
            for ref in self._registrations:
                try:
                    keyboard.remove_hotkey(ref)
                except (KeyError, ValueError):
                    pass
            self._registrations.clear()
        except Exception:
            log.exception("Error while unregistering hotkeys")
