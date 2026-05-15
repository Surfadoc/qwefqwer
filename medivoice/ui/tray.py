"""System tray icon. Click the icon → toggle dictation; right-click → menu."""

from __future__ import annotations

import logging
import threading
from typing import Callable

import pystray
from PIL import Image, ImageDraw

log = logging.getLogger(__name__)


def _make_icon(active: bool) -> Image.Image:
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Mic body
    body = (220, 60, 60) if active else (140, 140, 140)
    d.rounded_rectangle((22, 10, 42, 38), radius=10, fill=body)
    # Stand
    d.line((32, 38, 32, 50), fill=body, width=3)
    d.line((22, 50, 42, 50), fill=body, width=3)
    return img


class TrayIcon:
    def __init__(
        self,
        *,
        on_toggle: Callable[[], None],
        on_settings: Callable[[], None],
        on_quit: Callable[[], None],
        is_listening: Callable[[], bool],
    ) -> None:
        self._on_toggle = on_toggle
        self._on_settings = on_settings
        self._on_quit = on_quit
        self._is_listening = is_listening
        self._icon: pystray.Icon | None = None
        self._thread: threading.Thread | None = None

    def _build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(
                lambda _i: ("Stop dictation" if self._is_listening() else "Start dictation"),
                self._invoke_toggle,
                default=True,
            ),
            pystray.MenuItem("Settings…", self._invoke_settings),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit MediVoice", self._invoke_quit),
        )

    def _invoke_toggle(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self._on_toggle()
        self.refresh()

    def _invoke_settings(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self._on_settings()

    def _invoke_quit(self, _icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        self._on_quit()
        if self._icon is not None:
            self._icon.stop()

    def start(self) -> None:
        self._icon = pystray.Icon(
            "MediVoice",
            _make_icon(active=False),
            "MediVoice — idle",
            menu=self._build_menu(),
        )
        self._thread = threading.Thread(target=self._icon.run, name="tray", daemon=True)
        self._thread.start()

    def refresh(self) -> None:
        if self._icon is None:
            return
        listening = self._is_listening()
        self._icon.icon = _make_icon(active=listening)
        self._icon.title = "MediVoice — listening" if listening else "MediVoice — idle"
        self._icon.update_menu()

    def stop(self) -> None:
        if self._icon is not None:
            self._icon.stop()
            self._icon = None
