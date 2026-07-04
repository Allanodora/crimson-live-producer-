"""End-to-end orchestrator for the fully local pipeline."""
from pathlib import Path
from typing import Dict, Optional

from .captions import create_short_subtitles
from .exports import export_text_bundle
from .highlights import get_highlights
from .local.clipper import crop_highlights_local
from .local.transcriber import transcribe_local
from .longform import create_longform_edit
from .notes import generate_auto_jamie_notes


def produce_project(
    source_path: str,
    output_dir: str,
    num_clips: int,
    aspect_ratio: str,
    language: Optional[str],
    min_clip_seconds: int,
    max_clip_seconds: int,
    silence_threshold_db: str,
    min_silence_duration: float,
    keep_padding: float,
    longform_backend: str = "ffmpeg",
) -> Dict:
    source_path = str(Path(source_path).resolve())
    output_dir = str(Path(output_dir).resolve())

    transcript = transcribe_local(source_path, language=language)
    if not transcript["segments"]:
        raise RuntimeError("Whisper produced no segments. The video may have no detectable speech.")

    highlights_result = get_highlights(
        transcript,
        num_clips=num_clips,
        min_clip_seconds=min_clip_seconds,
        max_clip_seconds=max_clip_seconds,
    )
    all_highlights = highlights_result.get("highlights", [])
    if not all_highlights:
        raise RuntimeError("Highlight generator returned zero clips.")

    selected_highlights = sorted(
        all_highlights,
        key=lambda item: int(item.get("score", 0)),
        reverse=True,
    )[:num_clips]
    subtitle_paths = create_short_subtitles(transcript, selected_highlights, output_dir)
    shorts = crop_highlights_local(
        source_path,
        selected_highlights,
        aspect_ratio=aspect_ratio,
        out_dir=output_dir,
        subtitle_paths=subtitle_paths,
    )
    longform_path = create_longform_edit(
        source_path=source_path,
        output_dir=output_dir,
        silence_threshold_db=silence_threshold_db,
        min_silence_duration=min_silence_duration,
        keep_padding=keep_padding,
        backend=longform_backend,
    )
    auto_jamie_notes = generate_auto_jamie_notes(transcript)
    transcript_path, notes_path, upload_pack_path = export_text_bundle(
        output_dir=output_dir,
        transcript=transcript,
        shorts=shorts,
        longform_path=longform_path,
        notes=auto_jamie_notes,
    )

    return {
        "mode": "local-only",
        "source_video_url": source_path,
        "transcript": transcript,
        "highlights": all_highlights,
        "shorts": shorts,
        "longform_path": longform_path,
        "auto_jamie_notes": auto_jamie_notes,
        "transcript_path": transcript_path,
        "notes_path": notes_path,
        "upload_pack_path": upload_pack_path,
        "output_dir": output_dir,
    }


def generate_shorts(
    source_path: str,
    output_dir: str,
    num_clips: int = 5,
    aspect_ratio: str = "9:16",
    language: Optional[str] = None,
    min_clip_seconds: int = 25,
    max_clip_seconds: int = 55,
    silence_threshold_db: str = "-35dB",
    min_silence_duration: float = 0.6,
    keep_padding: float = 0.25,
    longform_backend: str = "ffmpeg",
) -> Dict:
    return produce_project(
        source_path=source_path,
        output_dir=output_dir,
        num_clips=num_clips,
        aspect_ratio=aspect_ratio,
        language=language,
        min_clip_seconds=min_clip_seconds,
        max_clip_seconds=max_clip_seconds,
        silence_threshold_db=silence_threshold_db,
        min_silence_duration=min_silence_duration,
        keep_padding=keep_padding,
        longform_backend=longform_backend,
    )
