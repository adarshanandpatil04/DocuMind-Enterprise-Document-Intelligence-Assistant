"""Optional local voice utilities. No audio is sent to a hosted service."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path


def transcribe_audio(audio_bytes: bytes, model_size: str | None = None) -> str:
    """Transcribe uploaded audio with optional faster-whisper (local inference)."""
    if not audio_bytes:
        raise ValueError("The audio recording is empty.")
    try:
        from faster_whisper import WhisperModel
    except ImportError as exc:
        raise RuntimeError(
            "Local speech recognition is not installed. Install the optional packages "
            "from requirements-voice.txt and try again."
        ) from exc

    size = model_size or os.getenv("DOCUMIND_WHISPER_MODEL", "tiny")
    suffix = ".wav"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as temp:
        temp.write(audio_bytes)
        audio_path = temp.name
    try:
        model = WhisperModel(size, device="cpu", compute_type="int8")
        segments, _ = model.transcribe(audio_path, vad_filter=True)
        transcript = " ".join(segment.text.strip() for segment in segments).strip()
        if not transcript:
            raise ValueError("No speech could be recognised. Try recording more clearly.")
        return transcript
    finally:
        Path(audio_path).unlink(missing_ok=True)


def synthesize_speech(text: str, rate: int = 175) -> bytes:
    """Create a WAV response using optional offline pyttsx3 text-to-speech."""
    clean = (text or "").strip()
    if not clean:
        raise ValueError("There is no answer text to speak.")
    try:
        import pyttsx3
    except ImportError as exc:
        raise RuntimeError(
            "Offline text-to-speech is not installed. Install the optional packages "
            "from requirements-voice.txt and try again."
        ) from exc

    fd, output_path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    engine = None
    try:
        engine = pyttsx3.init()
        engine.setProperty("rate", max(100, min(int(rate), 250)))
        engine.save_to_file(clean, output_path)
        engine.runAndWait()
        data = Path(output_path).read_bytes()
        if not data:
            raise RuntimeError("The speech engine did not produce an audio file.")
        return data
    finally:
        if engine is not None:
            try:
                engine.stop()
            except Exception:
                pass
        Path(output_path).unlink(missing_ok=True)
