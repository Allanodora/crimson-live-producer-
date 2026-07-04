import os

from dotenv import load_dotenv

load_dotenv()

LOCAL_WHISPER_MODEL = os.getenv("LOCAL_WHISPER_MODEL", "small")
LOCAL_WHISPER_DEVICE = os.getenv("LOCAL_WHISPER_DEVICE", "auto")  # auto / cpu / cuda
LOCAL_OUTPUT_DIR = os.getenv("LOCAL_OUTPUT_DIR", "output")
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "").strip()
DEFAULT_NUM_SHORTS = int(os.getenv("DEFAULT_NUM_SHORTS", "5"))
DEFAULT_SHORT_MIN_SECONDS = int(os.getenv("DEFAULT_SHORT_MIN_SECONDS", "25"))
DEFAULT_SHORT_MAX_SECONDS = int(os.getenv("DEFAULT_SHORT_MAX_SECONDS", "55"))
DEFAULT_SILENCE_THRESHOLD_DB = os.getenv("DEFAULT_SILENCE_THRESHOLD_DB", "-35dB")
DEFAULT_SILENCE_MIN_SECONDS = float(os.getenv("DEFAULT_SILENCE_MIN_SECONDS", "0.6"))
DEFAULT_KEEP_PADDING_SECONDS = float(os.getenv("DEFAULT_KEEP_PADDING_SECONDS", "0.25"))
DEFAULT_CAPTION_MAX_WORDS = int(os.getenv("DEFAULT_CAPTION_MAX_WORDS", "7"))
DEFAULT_LONGFORM_BACKEND = os.getenv("DEFAULT_LONGFORM_BACKEND", "ffmpeg").strip().lower()

# VAD (Voice Activity Detection) settings for faster-whisper
LOCAL_WHISPER_VAD_FILTER = os.getenv("LOCAL_WHISPER_VAD_FILTER", "false").strip().lower() == "true"
_vad_params_env = os.getenv("LOCAL_WHISPER_VAD_PARAMETERS", "")
if _vad_params_env:
    import json

    LOCAL_WHISPER_VAD_PARAMETERS = json.loads(_vad_params_env)
else:
    LOCAL_WHISPER_VAD_PARAMETERS = {
        "threshold": 0.5,
        "min_speech_duration_ms": 250,
        "max_speech_duration_s": float("inf"),
        "min_silence_duration_ms": 2000,
        "speech_pad_ms": 400,
    }
