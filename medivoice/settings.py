"""User settings persisted to %APPDATA%\\MediVoice\\settings.json.

Kept deliberately small and JSON-serializable so a user can hand-edit it
if the GUI breaks. Defaults are tuned for a quiet clinic environment on
a mid-range laptop with an integrated mic.
"""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

import appdirs

log = logging.getLogger(__name__)

_APP_NAME = "MediVoice"
_APP_AUTHOR = "MediVoice"


def config_dir() -> Path:
    p = Path(appdirs.user_config_dir(_APP_NAME, _APP_AUTHOR))
    p.mkdir(parents=True, exist_ok=True)
    return p


def data_dir() -> Path:
    p = Path(appdirs.user_data_dir(_APP_NAME, _APP_AUTHOR))
    p.mkdir(parents=True, exist_ok=True)
    return p


def settings_path() -> Path:
    return config_dir() / "settings.json"


@dataclass
class Settings:
    # --- speech engine ------------------------------------------------------
    engine: str = "faster-whisper"      # or "openai-cloud", "azure-cloud"
    model_size: str = "medium.en"       # tiny.en | base.en | small.en | medium.en | large-v3
    device: str = "auto"                # "auto" | "cpu" | "cuda"
    compute_type: str = "auto"          # "auto" | "int8" | "int8_float16" | "float16" | "float32"
    language: str = "en"

    # cloud creds (only read when engine != faster-whisper)
    openai_api_key: str = ""
    azure_speech_key: str = ""
    azure_speech_region: str = ""

    # --- audio --------------------------------------------------------------
    input_device: str = ""              # empty => system default
    sample_rate: int = 16000
    vad_aggressiveness: int = 2         # 0 (loose) .. 3 (strict)
    silence_ms_to_finalize: int = 700   # stop a phrase after this much silence

    # --- hotkeys ------------------------------------------------------------
    hotkey_toggle: str = "ctrl+alt+space"   # toggle dictation on/off
    hotkey_push_to_talk: str = "right ctrl" # hold-to-talk
    hotkey_undo_last: str = "ctrl+alt+z"    # undo last injected utterance

    # --- behavior -----------------------------------------------------------
    auto_capitalize: bool = True
    smart_punctuation: bool = True
    inject_method: str = "sendinput"    # "sendinput" | "clipboard"
    clipboard_threshold: int = 240      # chars; switch to clipboard above this
    play_sounds: bool = True
    start_minimized: bool = True
    show_floating_toolbar: bool = True

    # --- medical features ---------------------------------------------------
    medical_mode: bool = True
    specialty: str = "general"          # general|cardiology|radiology|pathology|...
    custom_vocabulary: list[str] = field(default_factory=list)
    biasing_prompt: str = (
        "Clinical dictation. Use correct medical terminology, "
        "drug names, anatomical structures, and standard SI units."
    )

    # --- macros -------------------------------------------------------------
    # spoken phrase -> expansion. Loaded from macros.json by macros.py too,
    # but the small built-in set lives here so it survives a fresh install.
    macros: dict[str, str] = field(default_factory=lambda: {
        "insert normal cardiac exam": (
            "Cardiovascular: Regular rate and rhythm. No murmurs, rubs, or gallops. "
            "S1 and S2 normal. No JVD. Peripheral pulses 2+ bilaterally."
        ),
        "insert normal lung exam": (
            "Pulmonary: Clear to auscultation bilaterally. No wheezes, rales, or rhonchi. "
            "Symmetric chest expansion. No accessory muscle use."
        ),
    })

    # ------------------------------------------------------------------ I/O
    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, sort_keys=True)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Settings":
        # Drop keys we don't know about (forward-compat across versions).
        known = {f.name for f in fields(cls)}
        clean = {k: v for k, v in data.items() if k in known}
        return cls(**clean)


_lock = threading.Lock()
_cached: Settings | None = None


def load() -> Settings:
    global _cached
    with _lock:
        if _cached is not None:
            return _cached
        path = settings_path()
        if not path.exists():
            _cached = Settings()
            save(_cached)
            return _cached
        try:
            _cached = Settings.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            log.exception("Failed to read settings; using defaults")
            _cached = Settings()
        return _cached


def save(s: Settings) -> None:
    global _cached
    with _lock:
        settings_path().write_text(s.to_json(), encoding="utf-8")
        _cached = s
