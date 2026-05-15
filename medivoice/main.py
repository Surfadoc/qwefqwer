"""MediVoice entry point.

Architecture
------------
                +-----------------+     +-----------------+
   mic ──▶      | AudioCapture    | ──▶ | Transcriber     |
                | (VAD-segmented) |     | (faster-whisper)|
                +-----------------+     +-----------------+
                                                  │
                                                  ▼
                                         +-----------------+
                                         | Vocabulary      |
                                         | (fuzzy correct) |
                                         +-----------------+
                                                  │
                                                  ▼
                                         +-----------------+
                                         | Formatter +     |
                                         | Command parser  |
                                         +-----------------+
                                                  │
                                                  ▼
                                         +-----------------+
                                         | Injector        | ──▶ focused window
                                         | (SendInput/Clip)|
                                         +-----------------+

The PyQt event loop owns the main thread (required for the floating
toolbar and settings dialog). Audio + transcription run on background
threads and post results back via a Qt signal so UI updates are safe.
"""

from __future__ import annotations

import logging
import queue
import sys
import threading
from pathlib import Path

from . import settings as settings_mod
from .audio import AudioCapture, Utterance
from .commands import CommandContext, apply_next_format, maybe_handle_command
from .formatter import format_transcript
from .hotkeys import HotkeyManager
from .injector import Injector
from .transcriber import Backend, Transcript, build_backend
from .vocabulary import Vocabulary

log = logging.getLogger(__name__)


def _configure_logging() -> None:
    log_dir = settings_mod.data_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    handlers: list[logging.Handler] = [
        logging.FileHandler(log_dir / "medivoice.log", encoding="utf-8"),
        logging.StreamHandler(sys.stderr),
    ]
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


class MediVoiceApp:
    """Coordinator. Owns audio, transcriber, injector, hotkeys, and UI."""

    def __init__(self) -> None:
        self.settings = settings_mod.load()
        self.vocab = Vocabulary(self.settings)
        self.injector = Injector(clipboard_threshold=self.settings.clipboard_threshold)

        self.audio = AudioCapture(
            device=self.settings.input_device or None,
            silence_ms=self.settings.silence_ms_to_finalize,
            vad_aggressiveness=self.settings.vad_aggressiveness,
        )

        # Transcriber load can take several seconds — do it lazily on a thread.
        self.backend: Backend | None = None
        self._backend_ready = threading.Event()
        threading.Thread(target=self._init_backend, name="backend-init", daemon=True).start()

        self.cmd_ctx = CommandContext(
            injector=self.injector,
            macros={k.lower(): v for k, v in self.settings.macros.items()},
            set_listening=self.set_listening,
            on_undo_last=self._undo_last,
        )

        self.hotkeys = HotkeyManager()

        # Lazy UI imports — we want a clean error if PyQt6 is missing on a
        # headless box where someone is using us as a library.
        from PyQt6 import QtCore, QtWidgets  # noqa: F401 — ensure import works
        from .ui.toolbar import FloatingToolbar
        from .ui.tray import TrayIcon

        self._QtWidgets = QtWidgets
        self._QtCore = QtCore

        self.qt_app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
        self.qt_app.setQuitOnLastWindowClosed(False)

        self.toolbar = FloatingToolbar()
        if self.settings.show_floating_toolbar:
            self.toolbar.show()
        self.toolbar.toggle_mic_requested.connect(self.toggle_listening)  # type: ignore[attr-defined]
        self.toolbar.settings_requested.connect(self.open_settings)       # type: ignore[attr-defined]

        self.tray = TrayIcon(
            on_toggle=self._tray_toggle,
            on_settings=self._tray_settings,
            on_quit=self.shutdown,
            is_listening=self.audio.listening,
        )

        # Queue of finished utterances awaiting transcription.
        self._utt_q: queue.Queue[Utterance] = queue.Queue()

        # Drive UI from the Qt thread.
        self._ui_timer = QtCore.QTimer()
        self._ui_timer.timeout.connect(self._tick_ui)  # type: ignore[attr-defined]
        self._ui_timer.start(80)

        self._stopping = False

    # ---------------------------------------------------------------- start

    def run(self) -> int:
        _configure_logging()
        log.info("Starting MediVoice %s", _version())

        self.audio.start()
        self.tray.start()

        # Pipe utterances from audio thread → transcribe thread.
        threading.Thread(target=self._audio_pump, name="audio-pump", daemon=True).start()
        threading.Thread(target=self._transcribe_loop, name="transcribe", daemon=True).start()

        self._register_hotkeys()

        if not self.settings.start_minimized:
            self.toolbar.show()

        return int(self.qt_app.exec())

    # ----------------------------------------------------------- backend init

    def _init_backend(self) -> None:
        try:
            log.info("Initializing backend: %s", self.settings.engine)
            self.backend = build_backend(self.settings)
            self._backend_ready.set()
            log.info("Backend ready.")
        except Exception:
            log.exception("Failed to initialize speech backend")

    # --------------------------------------------------------------- hotkeys

    def _register_hotkeys(self) -> None:
        s = self.settings
        if s.hotkey_toggle:
            self.hotkeys.register_toggle(s.hotkey_toggle, self.toggle_listening)
        if s.hotkey_undo_last:
            self.hotkeys.register_undo(s.hotkey_undo_last, self._undo_last)
        if s.hotkey_push_to_talk:
            self.hotkeys.register_push_to_talk(s.hotkey_push_to_talk, self.set_listening)

    # --------------------------------------------------------------- listen

    def set_listening(self, on: bool) -> None:
        self.audio.set_listening(on)
        self.toolbar.set_listening(on)
        self.tray.refresh()
        log.info("Listening = %s", on)

    def toggle_listening(self) -> None:
        self.set_listening(not self.audio.listening())

    def _tray_toggle(self) -> None:
        # pystray calls us from its own thread — bounce to Qt via a single-shot.
        self._QtCore.QTimer.singleShot(0, self.toggle_listening)

    def _tray_settings(self) -> None:
        self._QtCore.QTimer.singleShot(0, self.open_settings)

    # ------------------------------------------------------------- pipelines

    def _audio_pump(self) -> None:
        for utt in self.audio.utterances():
            self._utt_q.put(utt)

    def _transcribe_loop(self) -> None:
        self._backend_ready.wait()
        while not self._stopping:
            try:
                utt = self._utt_q.get(timeout=0.25)
            except queue.Empty:
                continue
            if self.backend is None:
                continue
            try:
                tr = self.backend.transcribe(
                    utt,
                    biasing=self.settings.biasing_prompt,
                    hotwords=self.vocab.hotwords(),
                )
                self._handle_transcript(tr)
            except Exception:
                log.exception("Transcription error")

    # ---------------------------------------------------------- handle output

    def _handle_transcript(self, tr: Transcript) -> None:
        text = tr.text.strip()
        if not text:
            return
        log.info("Transcript (%.2fs, conf=%.2f, %s): %s",
                 tr.duration_s, tr.confidence, tr.backend, text)

        # 1) try command/macro
        if maybe_handle_command(text, self.cmd_ctx):
            self.toolbar.set_last_text(f"[cmd] {text}")
            return

        # 2) format + correct + inject
        text = self.vocab.correct(text)
        text = format_transcript(
            text,
            auto_capitalize=self.settings.auto_capitalize,
            smart_punctuation=self.settings.smart_punctuation,
            medical_units=self.settings.medical_mode,
        )
        text = apply_next_format(text, self.cmd_ctx)

        # 3) flow: prefix a space so successive dictations don't glue together
        self.injector.type_text(" " + text if not text.startswith(" ") else text)
        self.toolbar.set_last_text(text)

    def _undo_last(self) -> None:
        if self.injector.undo_last():
            log.info("Undid last injection.")

    # ----------------------------------------------------------------- UI

    def _tick_ui(self) -> None:
        self.toolbar.set_level(self.audio.current_level())

    def open_settings(self) -> None:
        from .ui.settings_dialog import SettingsDialog
        dlg = SettingsDialog(self.settings)
        dlg.settings_applied.connect(self._apply_settings)  # type: ignore[attr-defined]
        dlg.exec()

    def _apply_settings(self, s: settings_mod.Settings) -> None:
        log.info("Applying updated settings")
        self.settings = s

        # Rebuild things that depend on settings.
        self.vocab = Vocabulary(s)
        self.cmd_ctx.macros = {k.lower(): v for k, v in s.macros.items()}
        self.injector = Injector(clipboard_threshold=s.clipboard_threshold)
        self.cmd_ctx.injector = self.injector

        if s.show_floating_toolbar:
            self.toolbar.show()
        else:
            self.toolbar.hide()

        # Hotkeys
        self.hotkeys.unregister_all()
        self._register_hotkeys()

        # Audio + backend: only restart if they actually changed.
        self.audio.stop()
        self.audio = AudioCapture(
            device=s.input_device or None,
            silence_ms=s.silence_ms_to_finalize,
            vad_aggressiveness=s.vad_aggressiveness,
        )
        self.audio.start()
        threading.Thread(target=self._audio_pump, name="audio-pump", daemon=True).start()

        # Backend swap
        try:
            new_backend = build_backend(s)
            old = self.backend
            self.backend = new_backend
            if old is not None:
                try:
                    old.close()
                except Exception:
                    pass
        except Exception:
            log.exception("Failed to switch backend; keeping previous")

    # ---------------------------------------------------------------- exit

    def shutdown(self) -> None:
        if self._stopping:
            return
        self._stopping = True
        log.info("Shutting down")
        self.hotkeys.unregister_all()
        self.audio.stop()
        if self.backend:
            try:
                self.backend.close()
            except Exception:
                pass
        self.tray.stop()
        self.qt_app.quit()


def _version() -> str:
    try:
        from . import __version__
        return __version__
    except Exception:
        return "?"


def main() -> int:
    app = MediVoiceApp()
    return app.run()


if __name__ == "__main__":
    raise SystemExit(main())
