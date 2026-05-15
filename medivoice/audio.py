"""Microphone capture with WebRTC voice-activity detection.

Streams 16 kHz mono PCM from the default input device into a queue of
"utterance" numpy arrays. An utterance is anything bounded by configurable
trailing silence — the transcriber receives one utterance at a time and
returns text that is then injected into the focused window.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np
import sounddevice as sd
import webrtcvad

log = logging.getLogger(__name__)

# WebRTC VAD only accepts 10/20/30 ms frames at 8/16/32/48 kHz.
FRAME_MS = 30
SAMPLE_RATE = 16000
FRAME_SAMPLES = SAMPLE_RATE * FRAME_MS // 1000  # 480
BYTES_PER_SAMPLE = 2  # int16


@dataclass
class Utterance:
    """A speech segment ready for transcription."""
    pcm: np.ndarray          # int16 mono, SAMPLE_RATE
    duration_s: float
    peak_level: float        # 0..1, useful for UI level meters


class AudioCapture:
    """Continuously listens to the mic and emits utterances.

    Usage:
        cap = AudioCapture(silence_ms=700, vad_aggressiveness=2)
        cap.start()
        for utt in cap.utterances():
            ...   # transcribe
        cap.stop()
    """

    def __init__(
        self,
        *,
        device: str | int | None = None,
        silence_ms: int = 700,
        vad_aggressiveness: int = 2,
        min_utterance_ms: int = 250,
        max_utterance_s: float = 30.0,
    ) -> None:
        self._device = device or None
        self._vad = webrtcvad.Vad(int(vad_aggressiveness))
        self._silence_frames_needed = max(1, silence_ms // FRAME_MS)
        self._min_utterance_frames = max(1, min_utterance_ms // FRAME_MS)
        self._max_utterance_frames = int(max_utterance_s * 1000 // FRAME_MS)

        self._frame_q: queue.Queue[bytes] = queue.Queue(maxsize=200)
        self._utt_q: queue.Queue[Utterance] = queue.Queue()

        self._stream: sd.RawInputStream | None = None
        self._worker: threading.Thread | None = None
        self._running = threading.Event()
        self._listening = threading.Event()   # gated by hotkey / toggle
        self._level = 0.0
        self._level_lock = threading.Lock()

    # ------------------------------------------------------------------ API

    def start(self) -> None:
        if self._stream is not None:
            return
        self._running.set()
        self._stream = sd.RawInputStream(
            samplerate=SAMPLE_RATE,
            blocksize=FRAME_SAMPLES,
            device=self._device,
            channels=1,
            dtype="int16",
            callback=self._on_audio,
        )
        self._stream.start()
        self._worker = threading.Thread(target=self._segment_loop, name="audio-vad", daemon=True)
        self._worker.start()
        log.info("Audio capture started (device=%s)", self._device)

    def stop(self) -> None:
        self._running.clear()
        self._listening.clear()
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                log.exception("Error stopping audio stream")
            self._stream = None
        if self._worker is not None:
            self._worker.join(timeout=2.0)
            self._worker = None

    def set_listening(self, on: bool) -> None:
        """Gate utterance emission without tearing the stream down."""
        if on:
            self._listening.set()
        else:
            self._listening.clear()

    def listening(self) -> bool:
        return self._listening.is_set()

    def current_level(self) -> float:
        with self._level_lock:
            return self._level

    def utterances(self) -> Iterator[Utterance]:
        """Blocking iterator. Returns until stop() is called."""
        while self._running.is_set():
            try:
                yield self._utt_q.get(timeout=0.25)
            except queue.Empty:
                continue

    # -------------------------------------------------------------- internal

    def _on_audio(self, indata, frames, time_info, status) -> None:  # noqa: ANN001 — sounddevice cb
        if status:
            log.debug("Audio status: %s", status)
        # indata is a CFFI buffer of int16 samples
        try:
            self._frame_q.put_nowait(bytes(indata))
        except queue.Full:
            # Drop frames under back-pressure rather than block the audio thread.
            pass

    def _segment_loop(self) -> None:
        ring: list[bytes] = []
        triggered = False
        silence_frames = 0

        while self._running.is_set():
            try:
                frame = self._frame_q.get(timeout=0.25)
            except queue.Empty:
                continue

            # Update peak level for the UI even when not listening.
            samples = np.frombuffer(frame, dtype=np.int16)
            peak = float(np.max(np.abs(samples))) / 32768.0 if samples.size else 0.0
            with self._level_lock:
                # Smooth a bit so the UI bar doesn't jitter.
                self._level = 0.6 * self._level + 0.4 * peak

            if not self._listening.is_set():
                ring.clear()
                triggered = False
                silence_frames = 0
                continue

            is_speech = self._vad.is_speech(frame, SAMPLE_RATE)

            if not triggered:
                ring.append(frame)
                # Keep ~300ms of pre-roll so we don't clip onsets.
                if len(ring) > 10:
                    ring.pop(0)
                if is_speech:
                    triggered = True
                    silence_frames = 0
            else:
                ring.append(frame)
                if is_speech:
                    silence_frames = 0
                else:
                    silence_frames += 1

                long_enough = len(ring) >= self._min_utterance_frames
                hit_silence = silence_frames >= self._silence_frames_needed
                hit_max = len(ring) >= self._max_utterance_frames

                if (hit_silence and long_enough) or hit_max:
                    self._emit(ring)
                    ring = []
                    triggered = False
                    silence_frames = 0

    def _emit(self, frames: list[bytes]) -> None:
        pcm = np.frombuffer(b"".join(frames), dtype=np.int16)
        duration = pcm.size / SAMPLE_RATE
        peak = float(np.max(np.abs(pcm))) / 32768.0 if pcm.size else 0.0
        utt = Utterance(pcm=pcm, duration_s=duration, peak_level=peak)
        self._utt_q.put(utt)
        log.debug("Emitted utterance: %.2fs, peak=%.2f", duration, peak)


def list_input_devices() -> list[tuple[int, str]]:
    """For the Settings dialog dropdown."""
    out: list[tuple[int, str]] = []
    for idx, dev in enumerate(sd.query_devices()):
        if dev.get("max_input_channels", 0) > 0:
            out.append((idx, dev["name"]))
    return out
