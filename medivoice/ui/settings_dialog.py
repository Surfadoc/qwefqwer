"""Settings dialog. Tabs for engine, audio, hotkeys, vocabulary, macros."""

from __future__ import annotations

import logging

from PyQt6 import QtCore, QtWidgets

from .. import settings as settings_mod
from ..audio import list_input_devices

log = logging.getLogger(__name__)


class SettingsDialog(QtWidgets.QDialog):
    settings_applied = QtCore.pyqtSignal(object)   # emits Settings

    def __init__(self, current: settings_mod.Settings, parent: QtWidgets.QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("MediVoice — Settings")
        self.resize(640, 520)
        self._s = settings_mod.Settings(**vars(current).copy()) if False else current

        tabs = QtWidgets.QTabWidget(self)
        tabs.addTab(self._build_engine_tab(), "Engine")
        tabs.addTab(self._build_audio_tab(), "Audio")
        tabs.addTab(self._build_hotkeys_tab(), "Hotkeys")
        tabs.addTab(self._build_vocab_tab(), "Vocabulary")
        tabs.addTab(self._build_macros_tab(), "Macros")
        tabs.addTab(self._build_behavior_tab(), "Behavior")

        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._accept)  # type: ignore[attr-defined]
        buttons.rejected.connect(self.reject)   # type: ignore[attr-defined]

        layout = QtWidgets.QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)

    # --------------------------------------------------------------- engine

    def _build_engine_tab(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        f = QtWidgets.QFormLayout(w)

        self.engine = QtWidgets.QComboBox()
        self.engine.addItems(["faster-whisper", "openai-cloud", "azure-cloud"])
        self.engine.setCurrentText(self._s.engine)
        f.addRow("Backend:", self.engine)

        self.model = QtWidgets.QComboBox()
        self.model.addItems([
            "tiny.en", "base.en", "small.en", "medium.en", "large-v3",
            "tiny", "base", "small", "medium",
        ])
        self.model.setCurrentText(self._s.model_size)
        f.addRow("Whisper model:", self.model)

        self.device = QtWidgets.QComboBox()
        self.device.addItems(["auto", "cpu", "cuda"])
        self.device.setCurrentText(self._s.device)
        f.addRow("Compute device:", self.device)

        self.compute = QtWidgets.QComboBox()
        self.compute.addItems(["auto", "int8", "int8_float16", "float16", "float32"])
        self.compute.setCurrentText(self._s.compute_type)
        f.addRow("Quantization:", self.compute)

        self.language = QtWidgets.QLineEdit(self._s.language)
        f.addRow("Language code:", self.language)

        self.openai_key = QtWidgets.QLineEdit(self._s.openai_api_key)
        self.openai_key.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        f.addRow("OpenAI API key:", self.openai_key)

        self.azure_key = QtWidgets.QLineEdit(self._s.azure_speech_key)
        self.azure_key.setEchoMode(QtWidgets.QLineEdit.EchoMode.Password)
        f.addRow("Azure Speech key:", self.azure_key)

        self.azure_region = QtWidgets.QLineEdit(self._s.azure_speech_region)
        f.addRow("Azure region:", self.azure_region)

        return w

    # ---------------------------------------------------------------- audio

    def _build_audio_tab(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        f = QtWidgets.QFormLayout(w)

        self.input_device = QtWidgets.QComboBox()
        self.input_device.addItem("(system default)", "")
        try:
            for _idx, name in list_input_devices():
                self.input_device.addItem(name, name)
        except Exception:
            log.exception("Could not enumerate audio devices")
        current_idx = self.input_device.findData(self._s.input_device)
        self.input_device.setCurrentIndex(max(0, current_idx))
        f.addRow("Microphone:", self.input_device)

        self.vad = QtWidgets.QSpinBox()
        self.vad.setRange(0, 3)
        self.vad.setValue(self._s.vad_aggressiveness)
        f.addRow("VAD aggressiveness (0–3):", self.vad)

        self.silence = QtWidgets.QSpinBox()
        self.silence.setRange(100, 3000)
        self.silence.setSingleStep(50)
        self.silence.setSuffix(" ms")
        self.silence.setValue(self._s.silence_ms_to_finalize)
        f.addRow("Silence to finalize:", self.silence)

        return w

    # -------------------------------------------------------------- hotkeys

    def _build_hotkeys_tab(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        f = QtWidgets.QFormLayout(w)

        self.hk_toggle = QtWidgets.QLineEdit(self._s.hotkey_toggle)
        f.addRow("Toggle dictation:", self.hk_toggle)
        self.hk_ptt = QtWidgets.QLineEdit(self._s.hotkey_push_to_talk)
        f.addRow("Push-to-talk (single key):", self.hk_ptt)
        self.hk_undo = QtWidgets.QLineEdit(self._s.hotkey_undo_last)
        f.addRow("Undo last utterance:", self.hk_undo)

        return w

    # ------------------------------------------------------------ vocab tab

    def _build_vocab_tab(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)
        v.addWidget(QtWidgets.QLabel(
            "One term per line. These are passed to the recognizer as a "
            "biasing vocabulary in addition to the built-in medical lexicon."
        ))
        self.vocab = QtWidgets.QPlainTextEdit("\n".join(self._s.custom_vocabulary))
        v.addWidget(self.vocab)

        self.medical_mode = QtWidgets.QCheckBox("Enable built-in medical vocabulary")
        self.medical_mode.setChecked(self._s.medical_mode)
        v.addWidget(self.medical_mode)

        return w

    # ------------------------------------------------------------ macros tab

    def _build_macros_tab(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        v = QtWidgets.QVBoxLayout(w)
        v.addWidget(QtWidgets.QLabel(
            "One macro per line, formatted: spoken phrase => expansion. "
            "Use \\n for newlines in the expansion."
        ))
        nl = "\n"
        esc_nl = "\\n"
        lines = [f"{k} => {v_.replace(nl, esc_nl)}" for k, v_ in self._s.macros.items()]
        self.macros = QtWidgets.QPlainTextEdit("\n".join(lines))
        v.addWidget(self.macros)
        return w

    # ---------------------------------------------------------- behavior tab

    def _build_behavior_tab(self) -> QtWidgets.QWidget:
        w = QtWidgets.QWidget()
        f = QtWidgets.QFormLayout(w)

        self.autocap = QtWidgets.QCheckBox()
        self.autocap.setChecked(self._s.auto_capitalize)
        f.addRow("Auto-capitalize sentences:", self.autocap)

        self.smartpunct = QtWidgets.QCheckBox()
        self.smartpunct.setChecked(self._s.smart_punctuation)
        f.addRow("Smart punctuation cleanup:", self.smartpunct)

        self.inject = QtWidgets.QComboBox()
        self.inject.addItems(["sendinput", "clipboard"])
        self.inject.setCurrentText(self._s.inject_method)
        f.addRow("Default insert method:", self.inject)

        self.toolbar = QtWidgets.QCheckBox()
        self.toolbar.setChecked(self._s.show_floating_toolbar)
        f.addRow("Show floating mic toolbar:", self.toolbar)

        self.sounds = QtWidgets.QCheckBox()
        self.sounds.setChecked(self._s.play_sounds)
        f.addRow("Play start/stop sounds:", self.sounds)

        return w

    # --------------------------------------------------------------- accept

    def _accept(self) -> None:
        s = self._s
        s.engine = self.engine.currentText()
        s.model_size = self.model.currentText()
        s.device = self.device.currentText()
        s.compute_type = self.compute.currentText()
        s.language = self.language.text().strip() or "en"
        s.openai_api_key = self.openai_key.text().strip()
        s.azure_speech_key = self.azure_key.text().strip()
        s.azure_speech_region = self.azure_region.text().strip()

        s.input_device = self.input_device.currentData() or ""
        s.vad_aggressiveness = int(self.vad.value())
        s.silence_ms_to_finalize = int(self.silence.value())

        s.hotkey_toggle = self.hk_toggle.text().strip()
        s.hotkey_push_to_talk = self.hk_ptt.text().strip()
        s.hotkey_undo_last = self.hk_undo.text().strip()

        s.custom_vocabulary = [
            line.strip() for line in self.vocab.toPlainText().splitlines() if line.strip()
        ]
        s.medical_mode = self.medical_mode.isChecked()

        new_macros: dict[str, str] = {}
        for line in self.macros.toPlainText().splitlines():
            if "=>" in line:
                key, val = line.split("=>", 1)
                new_macros[key.strip().lower()] = val.strip().replace("\\n", "\n")
        s.macros = new_macros

        s.auto_capitalize = self.autocap.isChecked()
        s.smart_punctuation = self.smartpunct.isChecked()
        s.inject_method = self.inject.currentText()
        s.show_floating_toolbar = self.toolbar.isChecked()
        s.play_sounds = self.sounds.isChecked()

        settings_mod.save(s)
        self.settings_applied.emit(s)
        self.accept()
