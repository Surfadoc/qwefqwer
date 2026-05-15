# MediVoice

**Offline-capable medical dictation for Windows 11.** A free, open-source
alternative to Nuance Dragon Medical One that runs in the system tray and
inserts transcribed speech into *any* focused text box — Notepad, Word,
Outlook, Teams, Edge/Chrome content-editables, Epic, Cerner, RDP guests.

> **Status:** v0.1.0 — works end-to-end on Windows 11. Day-one accuracy on
> rare medical terminology will not beat Nuance, which has decades of
> clinically-trained acoustic models behind it. MediVoice closes the gap
> with (a) Whisper's strong general English model, (b) a built-in medical
> hotword vocabulary that biases the recognizer, and (c) user-extensible
> custom vocabulary + macros. If you need clinical-grade accuracy *today*,
> switch the engine to **azure-cloud** in Settings — Azure AI Speech uses
> the same Nuance-trained models under the hood.

---

## Features

| Capability                              | Dragon Medical One | MediVoice |
|-----------------------------------------|--------------------|-----------|
| Dictates into any Windows text box      | ✅                  | ✅ (SendInput + clipboard fallback) |
| Global hotkey / push-to-talk            | ✅                  | ✅ (configurable) |
| Floating microphone toolbar             | ✅ ("DragonBar")    | ✅ |
| System tray control                     | ✅                  | ✅ |
| Voice commands ("new paragraph" etc.)   | ✅                  | ✅ |
| Auto-text / macros / templates          | ✅                  | ✅ (spoken phrase → expansion) |
| Custom user vocabulary                  | ✅                  | ✅ (hotwords + fuzzy correction) |
| Medical unit normalization (mmHg, mg/dL)| ✅                  | ✅ |
| Specialty language models               | ✅ (built-in)       | ⚠️ via hotword biasing only |
| Offline / on-device transcription       | ❌                  | ✅ (faster-whisper) |
| Cloud transcription option              | ✅                  | ✅ (OpenAI, Azure) |
| Direct EHR integration (Epic, Cerner)   | ✅                  | ❌ — uses keyboard injection |
| Per-clinician profile training          | ✅                  | ❌ (planned) |
| HIPAA BAA on cloud transport            | ✅                  | Use Azure backend + your BAA |

## How it works

```
mic ──▶ AudioCapture (16 kHz, WebRTC VAD)
            │
            ▼
        Transcriber (faster-whisper | OpenAI | Azure)
            │
            ▼
        Vocabulary (medical hotwords + fuzzy correction)
            │
            ▼
        Formatter (units, capitalization, punctuation)
            │
            ▼
        Command parser ──── voice commands & macros
            │
            ▼
        Injector (Win32 SendInput, clipboard fallback)
            │
            ▼
        focused text box
```

Audio capture and transcription run on background threads; the PyQt event
loop owns the toolbar and settings dialog. No PHI leaves the device when
running on the default `faster-whisper` backend.

## Install

### End-user (Windows 11)

1. Download `MediVoiceSetup-x.y.z.exe` from the
   [Releases](../../releases) page.
2. Run it. By default it installs to `%LOCALAPPDATA%\Programs\MediVoice`
   and **does not** require administrator rights.
3. On first launch MediVoice downloads the selected Whisper model (about
   470 MB for `medium.en`) into `%APPDATA%\MediVoice\models\`.

### From source

Requires Python 3.10+. On Windows 11 in PowerShell:

```powershell
git clone https://github.com/surfadoc/qwefqwer.git
cd qwefqwer
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run_medivoice.py
```

### Building the installer

```powershell
.\scripts\build.bat
.\installer\build_installer.bat
```

The PyInstaller output lands in `dist\MediVoice\` and the signed-able
installer in `installer\Output\`.

## Usage

* **Toggle dictation:** default `Ctrl+Alt+Space` (configurable).
* **Push-to-talk:** hold `Right Ctrl` (configurable; works best on a
  single key, not a combo).
* **Undo last utterance:** `Ctrl+Alt+Z`. Removes the most recently
  injected text with backspaces, or `Ctrl+Z` when the chunk was pasted.
* **Right-click the tray icon or the floating toolbar** for menu access.

### Voice commands

| You say                   | MediVoice does                       |
|---------------------------|--------------------------------------|
| "new line"                | Enter                                |
| "new paragraph"           | Enter, Enter                         |
| "period" / "comma" / etc. | Inserts that punctuation             |
| "open quote" / "close…"   | `"`                                  |
| "scratch that"            | Undo the last utterance              |
| "delete last word"        | Ctrl+Backspace                       |
| "select last sentence"    | Shift+Home                           |
| "select all"              | Ctrl+A                               |
| "all caps" / "no caps"    | Next utterance forced upper / lower  |
| "cap that"                | Title-case next utterance            |
| "stop listening"          | Pauses dictation (toolbar stays up)  |
| "insert <macro name>"     | Expand a macro from Settings → Macros|

### Built-in macros (extend in Settings → Macros)

* `insert normal cardiac exam`
* `insert normal lung exam`

### Medical formatting

MediVoice rewrites spoken units into clinical shorthand automatically:

| Spoken                            | Inserted    |
|-----------------------------------|-------------|
| "millimeters of mercury"          | `mmHg`      |
| "milligrams per deciliter"        | `mg/dL`     |
| "milliequivalents per liter"      | `mEq/L`     |
| "micrograms per milliliter"       | `mcg/mL`    |
| "beats per minute"                | `bpm`       |
| "degrees Celsius / Fahrenheit"    | `°C` / `°F` |

## Engine choices

Settings → Engine lets you pick a backend at runtime.

* **faster-whisper** *(default, recommended)*: fully on-device. No PHI
  leaves the machine. `medium.en` gives the best accuracy/CPU balance;
  `large-v3` is more accurate but needs a GPU to be real-time.
* **openai-cloud**: sends audio to OpenAI's `whisper-1`. Good accuracy,
  but **not HIPAA-eligible** unless you have an enterprise contract.
* **azure-cloud**: Azure AI Speech. This is the same speech stack Nuance
  (now part of Microsoft) ships in Dragon Medical One. HIPAA-eligible
  under a Microsoft BAA. Set `azure_speech_key` and `azure_speech_region`
  in Settings.

## Data & privacy

* Settings JSON: `%APPDATA%\MediVoice\settings.json`
* Whisper models: `%APPDATA%\MediVoice\models\`
* Logs: `%APPDATA%\MediVoice\logs\medivoice.log`

Nothing is uploaded by default. When using a cloud backend, your audio is
sent over TLS to that provider; check the provider's BAA before using on
PHI.

## Limitations / honesty section

* The "any text box" trick is keyboard injection. It works in nearly
  every Windows control we've tried, but a UAC-elevated foreground app
  will reject input from a non-elevated MediVoice unless you also run
  MediVoice elevated.
* Whisper does **not** ship Nuance's per-specialty acoustic models.
  Hotword biasing pushes the language model in the right direction but
  can't conjure a word it has never seen. For best accuracy on a
  specialty, add your terms in Settings → Vocabulary.
* Speaker adaptation / per-clinician profiles is on the roadmap; today
  every utterance is treated independently.
* MediVoice is not a medical device and has not been cleared by the FDA.
  Verify everything it writes into a clinical chart.

## License

MIT. See [LICENSE](LICENSE).

## Acknowledgements

Built on [faster-whisper](https://github.com/SYSTRAN/faster-whisper),
[CTranslate2](https://github.com/OpenNMT/CTranslate2), and
[OpenAI Whisper](https://github.com/openai/whisper). Hotkey support via
[boppreh/keyboard](https://github.com/boppreh/keyboard). UI built with
[PyQt6](https://www.riverbankcomputing.com/software/pyqt/) and
[pystray](https://github.com/moses-palmer/pystray). System icon
generated with [Pillow](https://python-pillow.org/).
