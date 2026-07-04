"""Generate Auto-Jamie notes from transcript triggers."""
from typing import Dict, List

NOTE_PHRASES = [
    "show this",
    "pull up",
    "look at",
    "according to",
    "real or cap",
    "put this on screen",
]


def generate_auto_jamie_notes(transcript: Dict) -> List[str]:
    notes: List[str] = []
    segments = transcript.get("segments", [])
    for index, segment in enumerate(segments):
        text = str(segment.get("text", "")).strip()
        lower = text.lower()
        found_phrase = False
        for phrase in NOTE_PHRASES:
            if phrase in lower:
                previous_text = str(segments[index - 1].get("text", "")).strip() if index > 0 else ""
                next_text = str(segments[index + 1].get("text", "")).strip() if index + 1 < len(segments) else ""
                notes.append(
                    f"[{float(segment['start']):.1f}s] {phrase.upper()} | cue: {text} | context: {previous_text} {next_text}".strip()
                )
                found_phrase = True
        if found_phrase:
            continue
    if not notes:
        notes.append("No explicit Auto-Jamie trigger phrases were found in the transcript.")
    return notes
