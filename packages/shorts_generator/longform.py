"""Create a rough long-form edit by removing dead air locally."""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import List, Tuple


def _probe_duration(source_path: str) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        source_path,
    ]
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    return float(result.stdout.strip())


def _parse_silencedetect(stderr_output: str) -> List[Tuple[float, float]]:
    silence_start = None
    silences: List[Tuple[float, float]] = []
    for line in stderr_output.splitlines():
        start_match = re.search(r"silence_start:\s*([0-9.]+)", line)
        if start_match:
            silence_start = float(start_match.group(1))
            continue
        end_match = re.search(r"silence_end:\s*([0-9.]+)", line)
        if end_match and silence_start is not None:
            silences.append((silence_start, float(end_match.group(1))))
            silence_start = None
    return silences


def _invert_silences(duration: float, silences: List[Tuple[float, float]], keep_padding: float) -> List[Tuple[float, float]]:
    keeps: List[Tuple[float, float]] = []
    cursor = 0.0
    for start, end in silences:
        keep_end = max(cursor, start - keep_padding)
        if keep_end > cursor:
            keeps.append((cursor, keep_end))
        cursor = min(duration, end + keep_padding)
    if cursor < duration:
        keeps.append((cursor, duration))
    merged: List[Tuple[float, float]] = []
    for start, end in keeps:
        if end - start < 0.2:
            continue
        if merged and start <= merged[-1][1] + 0.05:
            merged[-1] = (merged[-1][0], end)
        else:
            merged.append((start, end))
    return merged


def _ffmpeg_longform(source_path: str, output_path: str, silence_threshold_db: str, min_silence_duration: float, keep_padding: float) -> str:
    detect_cmd = [
        "ffmpeg",
        "-i",
        source_path,
        "-af",
        f"silencedetect=noise={silence_threshold_db}:d={min_silence_duration}",
        "-f",
        "null",
        "-",
    ]
    detect = subprocess.run(detect_cmd, capture_output=True, text=True, check=True)
    duration = _probe_duration(source_path)
    silences = _parse_silencedetect(detect.stderr)
    keeps = _invert_silences(duration, silences, keep_padding=keep_padding)
    if not keeps:
        raise RuntimeError("Dead-air detection removed the entire video. Loosen the silence settings.")

    with tempfile.TemporaryDirectory(prefix="crimson-longform-") as temp_dir:
        segment_paths = []
        for index, (start, end) in enumerate(keeps):
            segment_path = os.path.join(temp_dir, f"segment_{index:04d}.mp4")
            cmd = [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-ss",
                f"{start:.3f}",
                "-to",
                f"{end:.3f}",
                "-i",
                source_path,
                "-c:v",
                "libx264",
                "-preset",
                "fast",
                "-crf",
                "20",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                segment_path,
            ]
            subprocess.run(cmd, check=True)
            segment_paths.append(segment_path)

        concat_list = os.path.join(temp_dir, "concat.txt")
        Path(concat_list).write_text(
            "\n".join(f"file '{path}'" for path in segment_paths),
            encoding="utf-8",
        )
        concat_cmd = [
            "ffmpeg",
            "-y",
            "-loglevel",
            "error",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            concat_list,
            "-c",
            "copy",
            output_path,
        ]
        subprocess.run(concat_cmd, check=True)
    return output_path


def _auto_editor_longform(source_path: str, output_path: str, silence_threshold_db: str) -> str:
    executable = shutil.which("auto-editor")
    if not executable:
        raise RuntimeError("auto-editor is not installed. Use ffmpeg backend or install auto-editor.")
    cmd = [
        executable,
        source_path,
        "--edit",
        f"audio:{silence_threshold_db}",
        "--margin",
        "0.2sec",
        "--output",
        output_path,
    ]
    subprocess.run(cmd, check=True)
    return output_path


def create_longform_edit(
    source_path: str,
    output_dir: str,
    silence_threshold_db: str,
    min_silence_duration: float,
    keep_padding: float,
    backend: str = "ffmpeg",
) -> str:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    output_path = str(out_dir / "edited_long.mp4")
    if backend == "auto-editor":
        return _auto_editor_longform(source_path, output_path, silence_threshold_db)
    return _ffmpeg_longform(
        source_path=source_path,
        output_path=output_path,
        silence_threshold_db=silence_threshold_db,
        min_silence_duration=min_silence_duration,
        keep_padding=keep_padding,
    )
