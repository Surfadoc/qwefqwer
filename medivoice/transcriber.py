"""Whisper-based transcription with pluggable backends.

Backends:
    * faster-whisper  (default; runs locally on CPU or CUDA, no PHI leaves device)
    * openai-cloud    (OpenAI gpt-4o-transcribe / whisper-1)
    * azure-cloud     (Azure AI Speech — closest commercial substitute for Nuance,
                       which Azure now owns)

The faster-whisper backend supports an `initial_prompt` that biases the
language model toward medical terminology, plus a "hotwords" list which
is the same trick Dragon uses to boost custom vocabulary.
"""

from __future__ import annotations

import logging
import os
import tempfile
import wave
from dataclasses import dataclass
from typing import Protocol

import numpy as np

from . import settings as settings_mod
from .audio import SAMPLE_RATE, Utterance

log = logging.getLogger(__name__)


@dataclass
class Transcript:
    text: str
    confidence: float       # 0..1, averaged across segments
    duration_s: float
    backend: str


class Backend(Protocol):
    name: str
    def transcribe(self, utt: Utterance, *, biasing: str, hotwords: list[str]) -> Transcript: ...
    def close(self) -> None: ...


# --------------------------------------------------------------------- local

class FasterWhisperBackend:
    name = "faster-whisper"

    def __init__(self, *, model_size: str, device: str, compute_type: str, language: str) -> None:
        # Imported lazily so the cloud-only build doesn't pay the CT2 startup cost.
        from faster_whisper import WhisperModel

        # `auto` lets CT2 pick the best for the hardware.
        ct_device = None if device == "auto" else device
        ct_compute = None if compute_type == "auto" else compute_type
        log.info("Loading faster-whisper model=%s device=%s compute=%s",
                 model_size, ct_device or "auto", ct_compute or "auto")

        kwargs: dict = {}
        if ct_device:
            kwargs["device"] = ct_device
        if ct_compute:
            kwargs["compute_type"] = ct_compute

        # Models live under %APPDATA%\MediVoice\models so they survive uninstall.
        kwargs["download_root"] = str(settings_mod.data_dir() / "models")

        self._model = WhisperModel(model_size, **kwargs)
        self._language = language

    def transcribe(self, utt: Utterance, *, biasing: str, hotwords: list[str]) -> Transcript:
        # faster-whisper accepts a numpy float32 array directly.
        audio = utt.pcm.astype(np.float32) / 32768.0

        # `hotwords` is supported by faster-whisper >=1.0 and behaves like a
        # custom-vocabulary boost. We also fold them into initial_prompt for
        # the language-model side of the decoder.
        hot = ", ".join(hotwords[:200]) if hotwords else ""
        prompt = biasing
        if hot:
            prompt = f"{biasing} Vocabulary: {hot}."

        segments, info = self._model.transcribe(
            audio,
            language=self._language,
            beam_size=5,
            vad_filter=False,           # we already VAD upstream
            initial_prompt=prompt,
            hotwords=hot or None,
            condition_on_previous_text=False,
            temperature=[0.0, 0.2, 0.4],
        )

        # Aggregate.
        parts: list[str] = []
        logprobs: list[float] = []
        for seg in segments:
            parts.append(seg.text.strip())
            if seg.avg_logprob is not None:
                logprobs.append(seg.avg_logprob)
        text = " ".join(p for p in parts if p)
        # Map avg log-prob (~-1.0..0) to 0..1 confidence.
        conf = float(np.clip(np.exp(np.mean(logprobs)) if logprobs else 0.5, 0.0, 1.0))
        return Transcript(text=text, confidence=conf, duration_s=utt.duration_s, backend=self.name)

    def close(self) -> None:
        # CT2 releases on GC; nothing explicit needed.
        self._model = None  # type: ignore[assignment]


# --------------------------------------------------------------------- cloud

def _pcm_to_wav_tempfile(utt: Utterance) -> str:
    fd, path = tempfile.mkstemp(prefix="medivoice-", suffix=".wav")
    os.close(fd)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(utt.pcm.tobytes())
    return path


class OpenAICloudBackend:
    name = "openai-cloud"

    def __init__(self, *, api_key: str, language: str) -> None:
        from openai import OpenAI
        if not api_key:
            raise RuntimeError("OpenAI API key is not configured")
        self._client = OpenAI(api_key=api_key)
        self._language = language

    def transcribe(self, utt: Utterance, *, biasing: str, hotwords: list[str]) -> Transcript:
        path = _pcm_to_wav_tempfile(utt)
        try:
            with open(path, "rb") as f:
                resp = self._client.audio.transcriptions.create(
                    model="whisper-1",
                    file=f,
                    language=self._language,
                    prompt=(biasing + " " + ", ".join(hotwords[:200])).strip(),
                    response_format="json",
                )
            text = resp.text if hasattr(resp, "text") else resp.get("text", "")
            return Transcript(text=text, confidence=0.85, duration_s=utt.duration_s, backend=self.name)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    def close(self) -> None:
        self._client = None  # type: ignore[assignment]


class AzureSpeechBackend:
    """Azure AI Speech via REST. Closest commercial parity to Nuance/Dragon."""
    name = "azure-cloud"

    def __init__(self, *, key: str, region: str, language: str) -> None:
        if not key or not region:
            raise RuntimeError("Azure Speech key/region not configured")
        self._key = key
        self._region = region
        self._language = language

    def transcribe(self, utt: Utterance, *, biasing: str, hotwords: list[str]) -> Transcript:
        import requests
        path = _pcm_to_wav_tempfile(utt)
        url = (
            f"https://{self._region}.stt.speech.microsoft.com/speech/recognition/"
            f"conversation/cognitiveservices/v1?language={self._language}"
        )
        headers = {
            "Ocp-Apim-Subscription-Key": self._key,
            "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000",
            "Accept": "application/json",
        }
        try:
            with open(path, "rb") as f:
                r = requests.post(url, headers=headers, data=f, timeout=30)
            r.raise_for_status()
            j = r.json()
            text = j.get("DisplayText", "") or j.get("NBest", [{}])[0].get("Display", "")
            return Transcript(text=text, confidence=0.85, duration_s=utt.duration_s, backend=self.name)
        finally:
            try:
                os.unlink(path)
            except OSError:
                pass

    def close(self) -> None:
        pass


# ------------------------------------------------------------------ factory

def build_backend(s: settings_mod.Settings) -> Backend:
    if s.engine == "openai-cloud":
        return OpenAICloudBackend(api_key=s.openai_api_key, language=s.language)
    if s.engine == "azure-cloud":
        return AzureSpeechBackend(
            key=s.azure_speech_key, region=s.azure_speech_region, language=s.language,
        )
    return FasterWhisperBackend(
        model_size=s.model_size,
        device=s.device,
        compute_type=s.compute_type,
        language=s.language,
    )
