from __future__ import annotations

import os
import shutil
import subprocess
from time import perf_counter
from pathlib import Path
from tempfile import TemporaryDirectory


DEFAULT_MODEL_CANDIDATES = [
    os.environ.get("CRIMSON_WHISPER_MODEL", ""),
    "/Users/allanodora/Downloads/ggml-small.bin",
    "/Users/allanodora/Downloads/small.bin",
]

CONTENT_TYPE_SUFFIXES = {
    "audio/webm": ".webm",
    "audio/ogg": ".ogg",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
}


class LocalTranscriber:
    def __init__(self, whisper_path: str | None, ffmpeg_path: str | None, model_path: Path | None):
        self.whisper_path = whisper_path
        self.ffmpeg_path = ffmpeg_path
        self.model_path = model_path

    @classmethod
    def discover(cls) -> "LocalTranscriber":
        whisper_path = shutil.which("whisper-cli")
        ffmpeg_path = shutil.which("ffmpeg")
        model_path = next((Path(path) for path in DEFAULT_MODEL_CANDIDATES if path and Path(path).exists()), None)
        return cls(whisper_path=whisper_path, ffmpeg_path=ffmpeg_path, model_path=model_path)

    def is_available(self) -> bool:
        return bool(self.whisper_path and self.ffmpeg_path and self.model_path)

    def status(self) -> dict[str, object]:
        return {
            "available": self.is_available(),
            "backend": "whisper-cli" if self.is_available() else "unavailable",
            "whisper_path": self.whisper_path or "",
            "ffmpeg_path": self.ffmpeg_path or "",
            "model_path": str(self.model_path) if self.model_path else "",
        }

    def transcribe_bytes(self, audio_bytes: bytes, content_type: str = "audio/webm") -> dict[str, object]:
        if not self.is_available():
            raise RuntimeError("Local transcription backend is not available.")

        started = perf_counter()
        suffix = CONTENT_TYPE_SUFFIXES.get(content_type.split(";")[0].strip().lower(), ".webm")
        with TemporaryDirectory(prefix="crimson-whisper-") as temp_dir:
            temp_path = Path(temp_dir)
            input_path = temp_path / f"input{suffix}"
            wav_path = temp_path / "input.wav"
            output_base = temp_path / "transcript"
            input_path.write_bytes(audio_bytes)

            convert_cmd = [
                self.ffmpeg_path or "ffmpeg",
                "-y",
                "-i",
                str(input_path),
                "-ac",
                "1",
                "-ar",
                "16000",
                str(wav_path),
            ]
            subprocess.run(convert_cmd, check=True, capture_output=True, text=True)

            whisper_cmd = [
                self.whisper_path or "whisper-cli",
                "-m",
                str(self.model_path),
                "-f",
                str(wav_path),
                "-l",
                "en",
                "-otxt",
                "-of",
                str(output_base),
                "-nt",
                "-np",
            ]
            completed = subprocess.run(whisper_cmd, check=True, capture_output=True, text=True)

            text_path = output_base.with_suffix(".txt")
            if text_path.exists():
                text = text_path.read_text(encoding="utf-8").strip()
            else:
                text = completed.stdout.strip()
            return {
                "text": " ".join(text.split()),
                "latency_ms": (perf_counter() - started) * 1000,
            }
