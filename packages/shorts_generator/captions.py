"""Subtitle generation for transcript slices."""
from pathlib import Path
from typing import Dict, List, Optional

from .config import DEFAULT_CAPTION_MAX_WORDS


def _format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _chunk_text(text: str, words_per_line: int = DEFAULT_CAPTION_MAX_WORDS) -> List[str]:
    words = text.split()
    if not words:
        return []
    return [" ".join(words[i:i + words_per_line]) for i in range(0, len(words), words_per_line)]


def create_short_subtitles(transcript: Dict, highlights: List[Dict], output_dir: str) -> List[Optional[str]]:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths: List[Optional[str]] = []
    segments = transcript.get("segments", [])

    for index, highlight in enumerate(highlights, start=1):
        start_time = float(highlight["start_time"])
        end_time = float(highlight["end_time"])
        relevant = [segment for segment in segments if float(segment["end"]) > start_time and float(segment["start"]) < end_time]
        if not relevant:
            paths.append(None)
            continue

        subtitle_path = out_dir / f"short_{index:02d}.srt"
        lines = []
        cue = 1
        for segment in relevant:
            seg_start = max(0.0, float(segment["start"]) - start_time)
            seg_end = min(end_time, float(segment["end"])) - start_time
            chunks = _chunk_text(str(segment.get("text", "")).strip())
            if not chunks:
                continue
            chunk_duration = max(0.4, (seg_end - seg_start) / len(chunks))
            for chunk_index, chunk in enumerate(chunks):
                chunk_start = seg_start + (chunk_index * chunk_duration)
                chunk_end = min(seg_end, chunk_start + chunk_duration)
                lines.extend(
                    [
                        str(cue),
                        f"{_format_srt_timestamp(chunk_start)} --> {_format_srt_timestamp(chunk_end)}",
                        chunk,
                        "",
                    ]
                )
                cue += 1
        subtitle_path.write_text("\n".join(lines), encoding="utf-8")
        paths.append(str(subtitle_path))

    return paths
