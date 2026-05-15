# MediVoice — architecture notes

## Threads

| Thread          | Purpose                                                |
|-----------------|--------------------------------------------------------|
| main (Qt)       | UI event loop; owns toolbar + settings dialog          |
| `audio-vad`     | Reads PCM frames, runs WebRTC VAD, emits `Utterance`s |
| `audio-pump`    | Drains the audio queue into the transcribe queue       |
| `transcribe`    | Calls the active backend per-utterance                 |
| `backend-init`  | One-shot: loads the Whisper model in the background    |
| `tray`          | pystray runs its native event loop in its own thread   |
| `keyboard`      | The `keyboard` lib runs a low-level Win32 hook         |

Cross-thread results go through `queue.Queue` (utterance queue) and Qt
`QTimer.singleShot` for tray → UI hops. The hotkey callbacks fire on the
`keyboard` thread; they only call thread-safe primitives
(`audio.set_listening`, `pystray.Icon.update_menu`, the bounded `injector`).

## Why SendInput and not UI Automation?

We tried both. `UIAutomation.SetValue` requires a Win32-accessible
TextPattern; Word, Outlook, Edge content-editables, and Epic Hyperspace
each ignore parts of that contract. Keyboard injection is the only
mechanism that works uniformly across the apps a clinician actually
uses. The cost is that, like Dragon, MediVoice cannot dictate into a
window running at higher integrity than itself.

## Why faster-whisper rather than whisper.cpp or vanilla openai-whisper?

* **whisper.cpp** is great on Apple Silicon but its Windows GPU story
  is less mature than CTranslate2's.
* **openai-whisper** depends on PyTorch, which inflates the installer
  to ~2 GB and is slow on CPU.
* **faster-whisper** uses CTranslate2 INT8 quantization on CPU and
  FP16 on CUDA; same accuracy as upstream Whisper, 4× faster on CPU.

## Why pyperclip for long inserts?

SendInput is fast for short transcripts but each character is one
Win32 message; at ~1 ms/char a 500-character template would visibly
"type out" in front of the user. `Ctrl+V` after a clipboard write is
instantaneous and preserves the destination app's undo grouping.

## Roadmap

* Per-clinician profiles (LoRA fine-tune on user's last N utterances)
* Specialty-targeted hotword packs (cardiology, radiology, pathology)
* Streaming partial transcripts so the toolbar shows words in real
  time before VAD finalizes the segment
* Optional UI Automation accessibility path so dictated text is
  inserted as a single semantic edit instead of a keystream
