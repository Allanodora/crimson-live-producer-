from shorts_generator.highlights import get_highlights
from shorts_generator.notes import generate_auto_jamie_notes


def test_generate_auto_jamie_notes_detects_phrases():
    transcript = {
        "duration": 20.0,
        "segments": [
            {"start": 0.0, "end": 5.0, "text": "Intro"},
            {"start": 5.0, "end": 10.0, "text": "Look at this chart and show this on screen right now."},
            {"start": 10.0, "end": 15.0, "text": "More context."},
        ],
    }
    notes = generate_auto_jamie_notes(transcript)
    assert any("LOOK AT" in note for note in notes)


def test_get_highlights_returns_ranked_candidates():
    transcript = {
        "duration": 70.0,
        "segments": [
            {"start": 0.0, "end": 10.0, "text": "Here is the setup for the story."},
            {"start": 10.0, "end": 20.0, "text": "According to the data, this changed everything."},
            {"start": 20.0, "end": 30.0, "text": "Nobody talks about this mistake, but it matters."},
            {"start": 30.0, "end": 40.0, "text": "Look at what happened next because it is crazy."},
            {"start": 40.0, "end": 55.0, "text": "This is the payoff and the part that should go viral."},
            {"start": 55.0, "end": 70.0, "text": "Closing remarks."},
        ],
    }
    result = get_highlights(transcript, num_clips=3, min_clip_seconds=20, max_clip_seconds=40)
    assert result["highlights"]
    assert result["highlights"][0]["score"] >= result["highlights"][-1]["score"]
