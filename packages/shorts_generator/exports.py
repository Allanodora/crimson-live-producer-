"""Export transcript and supporting text artifacts."""
from pathlib import Path
from typing import Dict, Iterable, List, Tuple


def _transcript_lines(transcript: Dict) -> Iterable[str]:
    for segment in transcript.get("segments", []):
        yield f"[{float(segment['start']):8.1f}s - {float(segment['end']):8.1f}s] {str(segment.get('text', '')).strip()}"


def export_text_bundle(
    output_dir: str,
    transcript: Dict,
    shorts: List[Dict],
    longform_path: str,
    notes: List[str],
) -> Tuple[str, str, str]:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    transcript_path = out_dir / "transcript.txt"
    transcript_path.write_text("\n".join(_transcript_lines(transcript)), encoding="utf-8")

    notes_path = out_dir / "auto_jamie_notes.txt"
    notes_path.write_text("\n".join(notes), encoding="utf-8")

    upload_pack_path = out_dir / "upload_pack.txt"
    pack_lines = [f"edited_long.mp4: {longform_path}", ""]
    for index, short in enumerate(shorts, start=1):
        pack_lines.extend(
            [
                f"short_{index}.mp4: {short.get('clip_url')}",
                f"title: {short.get('title')}",
                f"hook: {short.get('hook_sentence')}",
                f"reason: {short.get('virality_reason')}",
                "",
            ]
        )
    upload_pack_path.write_text("\n".join(pack_lines).strip() + "\n", encoding="utf-8")

    return str(transcript_path), str(notes_path), str(upload_pack_path)
