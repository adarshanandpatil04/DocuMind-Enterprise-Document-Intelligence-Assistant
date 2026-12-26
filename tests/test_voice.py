import builtins
import pytest
from documind.voice import transcribe_audio, synthesize_speech


def test_transcribe_rejects_empty_audio():
    with pytest.raises(ValueError, match="empty"):
        transcribe_audio(b"")


def test_tts_rejects_empty_text():
    with pytest.raises(ValueError, match="answer text"):
        synthesize_speech("  ")


def test_voice_dependencies_are_optional(monkeypatch):
    original_import = builtins.__import__
    def blocked(name, *args, **kwargs):
        if name in {"faster_whisper", "pyttsx3"}:
            raise ImportError("blocked for test")
        return original_import(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "__import__", blocked)
    with pytest.raises(RuntimeError, match="speech recognition is not installed"):
        transcribe_audio(b"fake audio")
    with pytest.raises(RuntimeError, match="text-to-speech is not installed"):
        synthesize_speech("Hello")
