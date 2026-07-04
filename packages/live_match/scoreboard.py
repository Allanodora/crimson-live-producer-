from __future__ import annotations

from typing import Any


def _subject_line(state: dict[str, Any]) -> str:
    return " • ".join(
        part
        for part in [
            f"{state.get('home_team', '')} vs {state.get('away_team', '')}".strip(" vs "),
            state.get("competition", ""),
        ]
        if part
    )


def scoreboard_fields(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "slots": [
            {"label": "Score", "value": state.get("score", "0-0")},
            {"label": "Minute", "value": state.get("minute", state.get("status", "pre_match")) or "pre_match"},
            {"label": "Status", "value": state.get("status", "live")},
        ],
        "subject_line": _subject_line(state),
    }


def match_stats_fields(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "slots": [
            {"label": "Possession", "value": state.get("possession", "Not available")},
            {"label": "Shots", "value": state.get("shots", "Not available")},
            {"label": "Corners", "value": state.get("corners", "Not available")},
        ],
        "subject_line": _subject_line(state),
    }


def momentum_fields(state: dict[str, Any]) -> dict[str, Any]:
    enough = any(state.get(key) for key in ("possession", "shots", "corners"))
    return {
        "slots": [
            {"label": "Pressure", "value": state.get("shots", "Not enough live data" if not enough else "Tracking")},
            {"label": "Possession", "value": state.get("possession", "Not enough live data" if not enough else "Tracking")},
            {"label": "Trend", "value": "Recent swing unclear" if not enough else "Momentum watch"},
        ],
        "subject_line": _subject_line(state),
    }


def lineup_fields(state: dict[str, Any]) -> dict[str, Any]:
    columns = []
    for lineup in (state.get("lineups") or [])[:2]:
        team = lineup.get("team", {}) or {}
        coach = lineup.get("coach", {}) or {}
        starters = [item.get("player", {}).get("name", "") for item in lineup.get("startXI", []) if item.get("player", {}).get("name")]
        subs = [item.get("player", {}).get("name", "") for item in lineup.get("substitutes", []) if item.get("player", {}).get("name")]
        columns.append(
            {
                "title": team.get("name", "Lineup"),
                "points": [
                    f"Formation {lineup.get('formation', 'n/a')}",
                    f"Coach {coach.get('name', 'n/a')}",
                    f"XI {', '.join(starters[:5])}" if starters else "XI unavailable",
                    f"Subs {', '.join(subs[:4])}" if subs else "Subs unavailable",
                ],
            }
        )
    if not columns:
        columns = [
            {
                "title": _subject_line(state) or "Lineups",
                "points": [
                    "Matchup visual selected instead of an empty lineup card.",
                    "Use score or key events while lineup data is unavailable.",
                ],
            }
        ]
    key_subs = [item.get("summary", "") for item in (state.get("substitutions") or [])[-3:] if item.get("summary")]
    return {
        "columns": columns,
        "subject_line": _subject_line(state),
        "key_subs": key_subs,
    }


def key_events_fields(state: dict[str, Any]) -> dict[str, Any]:
    events = list(state.get("timeline", []))[-4:]
    columns = [
        {
            "title": "Recent Events",
            "points": [f"{item.get('minute', '')} {item.get('event_type', '').replace('_', ' ').title()}".strip() for item in events] or ["No reliable live events available"],
        },
        {
            "title": "Match State",
            "points": [
                state.get("score", "0-0"),
                state.get("minute", state.get("status", "pre_match")) or "pre_match",
            ],
        },
    ]
    return {"columns": columns}


def changes_fields(state: dict[str, Any], previous: dict[str, Any]) -> dict[str, Any]:
    changes: list[str] = []
    for label, key in [
        ("Score", "score"),
        ("Minute", "minute"),
        ("Status", "status"),
        ("Possession", "possession"),
        ("Shots", "shots"),
        ("Corners", "corners"),
    ]:
        before = previous.get(key, "")
        after = state.get(key, "")
        if before != after and after not in {"", None}:
            changes.append(f"{label}: {before or 'n/a'} -> {after}")
    if not changes:
        changes = ["No reliable live changes detected since the last match snapshot."]
    return {
        "columns": [
            {"title": "What Changed", "points": changes[:4]},
            {"title": "Current State", "points": [state.get("score", "0-0"), state.get("minute", state.get("status", "pre_match")) or "pre_match"]},
        ]
    }


def winger_comparison_fields(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "columns": [
            {
                "title": state.get("home_team", "Home Team"),
                "points": [
                    "Winger comparison not reliably mapped yet.",
                    "Use a named player command for a precise card.",
                ],
            },
            {
                "title": state.get("away_team", "Away Team"),
                "points": [
                    "Winger comparison not reliably mapped yet.",
                    "The system will not guess the wrong player.",
                ],
            },
        ]
    }


def generic_topic_fields(state: dict[str, Any]) -> dict[str, Any]:
    topic = state.get("active_topic", {})
    return {
        "angle": topic.get("latest_known_update") or topic.get("title", "Active topic"),
        "sentence": topic.get("title", "Active topic"),
        "subtitle": " • ".join(
            part
            for part in [
                "Context",
                topic.get("current_status", ""),
            ]
            if part
        ),
        "asset_title": topic.get("title", "Active topic"),
    }


def generic_timeline_fields(state: dict[str, Any]) -> dict[str, Any]:
    topic = state.get("active_topic", {})
    points = []
    for item in list(topic.get("timeline", []))[-4:]:
        title = item.get("title") or item.get("text", "")
        stamp = item.get("timestamp", "")
        label = " • ".join(part for part in [stamp, title] if part)
        if label:
            points.append(label)
    if not points:
        points = [topic.get("latest_known_update", "No reliable source available yet.")]
    return {
        "columns": [
            {"title": "Timeline", "points": points[:4]},
            {"title": "Status", "points": [topic.get("current_status", "tracking"), topic.get("topic_type", "generic")]},
        ]
    }


def generic_sources_fields(state: dict[str, Any]) -> dict[str, Any]:
    topic = state.get("active_topic", {})
    source = topic.get("source_metadata", {})
    fallback = topic.get("fallback_chain", [])
    sources = topic.get("sources", [])
    return {
        "columns": [
            {
                "title": "Sources",
                "points": [
                    " • ".join(part for part in [item.get("source", ""), item.get("timestamp", ""), item.get("title", ""), item.get("url", "")] if part)
                    for item in sources[:4]
                ] or [source.get("label", "UNKNOWN"), source.get("provider", "No provider"), source.get("timestamp", "No timestamp")],
            },
            {"title": "Fallback", "points": [f"{item.get('provider', '')}: {item.get('status', '')}" for item in fallback[:4]] or ["No fallback chain recorded"]},
        ]
    }


def generic_people_fields(state: dict[str, Any]) -> dict[str, Any]:
    topic = state.get("active_topic", {})
    people = topic.get("people", [])
    primary = people[:4] or topic.get("entities", [])[:2] or ["No named people or entities resolved"]
    secondary = topic.get("entities", [])[2:4] or ["No secondary entities resolved"]
    return {
        "columns": [
            {"title": "Primary", "points": primary[:4]},
            {"title": "Secondary", "points": secondary[:4]},
        ]
    }


def matchup_visual_fields(state: dict[str, Any]) -> dict[str, Any]:
    status = state.get("minute", "") or state.get("status", "") or state.get("current_status", "")
    competition = state.get("competition", "") or "Match context"
    provider = (state.get("data_source", {}) or {}).get("label", "") or "SOURCE"
    return {
        "columns": [
            {
                "title": state.get("home_team", "Home Team"),
                "points": [competition, status or "Status pending"],
            },
            {
                "title": state.get("away_team", "Away Team"),
                "points": [provider, state.get("latest_update", "") or state.get("latest_known_update", "") or "Live context"],
            },
        ]
    }


def _has_real_lineups(state: dict[str, Any]) -> bool:
    return bool(state.get("lineups"))


def _has_useful_events(state: dict[str, Any]) -> bool:
    return bool(state.get("timeline"))


def _has_reliable_live_match_card(state: dict[str, Any]) -> bool:
    source = state.get("data_source", {}) or {}
    label = str(source.get("label", "") or "")
    score = str(state.get("score", "") or "")
    minute = str(state.get("minute", "") or "")
    status = str(state.get("status", "") or "")
    if label not in {"LIVE DATA", "CACHE"}:
        return False
    if score and score != "0-0":
        return True
    if minute:
        return True
    return status not in {"", "pre_match"}


def _has_people(state: dict[str, Any]) -> bool:
    topic = state.get("active_topic", {})
    return bool(topic.get("people") or topic.get("entities") or state.get("topic_people"))


def _has_sources(state: dict[str, Any]) -> bool:
    topic = state.get("active_topic", {})
    return bool(topic.get("sources") or state.get("topic_sources"))


def generic_comparison_fields(state: dict[str, Any]) -> dict[str, Any]:
    topic = state.get("active_topic", {})
    primary = list(topic.get("entities", [])[:2])
    if len(primary) < 2:
        primary = [topic.get("title", "Current topic"), "Comparison target unresolved"]
    return {
        "columns": [
            {"title": primary[0], "points": ["Current focus", topic.get("current_status", "tracking")]},
            {"title": primary[1], "points": ["Comparison not fully resolved yet", "Use a named command for precision"]},
        ]
    }


def match_overlay_payload(mode: str, event: dict[str, Any], state: dict[str, Any], previous: dict[str, Any] | None = None) -> dict[str, Any]:
    previous = previous or {}
    event_type = event.get("event_type", "")
    if mode == "start_topic":
        return {
            "visual_category": "topic_card",
            "template_name": "topic_card",
            "display_text": "Active topic set",
            "fields": generic_topic_fields(state),
        }
    if mode == "show_topic":
        return {
            "visual_category": "topic_card",
            "template_name": "topic_card",
            "display_text": "Active topic",
            "fields": generic_topic_fields(state),
        }
    if mode == "show_context":
        return {
            "visual_category": "topic_card",
            "template_name": "topic_card",
            "display_text": "Topic context",
            "fields": generic_topic_fields(state),
        }
    if mode == "show_latest":
        if state.get("active_topic", {}).get("topic_type") != "sports_match" and not _has_sources(state):
            return {
                "visual_category": "topic_card",
                "template_name": "topic_card",
                "display_text": "Topic context",
                "fields": generic_topic_fields(state),
            }
        return {
            "visual_category": "article",
            "template_name": "article_card",
            "display_text": "Latest update",
            "fields": {
                "source": state.get("data_source", {}).get("label", "UNKNOWN"),
                "summary": state.get("latest_update") or state.get("active_topic", {}).get("latest_known_update", "No reliable source available yet."),
                "headline": state.get("topic_sources", [{}])[0].get("title") if state.get("topic_sources") else state.get("topic_title", "Active topic"),
            },
        }
    if mode == "show_sources":
        if state.get("active_topic", {}).get("topic_type") != "sports_match" and not _has_sources(state):
            return {
                "visual_category": "topic_card",
                "template_name": "topic_card",
                "display_text": "Topic context",
                "fields": generic_topic_fields(state),
            }
        return {
            "visual_category": "timeline",
            "template_name": "timeline_card",
            "display_text": "Sources",
            "fields": generic_sources_fields(state),
        }
    if mode == "show_key_points":
        points = state.get("active_topic", {}).get("key_points", []) or ["No reliable source available yet."]
        return {
            "visual_category": "timeline",
            "template_name": "timeline_card",
            "display_text": "Key points",
            "fields": {
                "columns": [
                    {"title": "Key Points", "points": points[:4]},
                    {"title": "Status", "points": [state.get("active_topic", {}).get("current_status", "tracking"), state.get("active_topic", {}).get("topic_type", "generic")]},
                ]
            },
        }
    if mode in {"show_timeline", "show_topic_changes"}:
        timeline_title = "What changed" if mode == "show_topic_changes" else "Timeline"
        previous_topic = previous.get("active_topic", {}) if previous else {}
        if mode == "show_topic_changes" and not previous_topic.get("title"):
            return {
                "visual_category": "timeline",
                "template_name": "timeline_card",
                "display_text": "What changed",
                "fields": {
                    "columns": [
                        {"title": "What Changed", "points": ["No prior snapshot to compare yet."]},
                        {"title": "Status", "points": [state.get("active_topic", {}).get("current_status", "tracking"), state.get("active_topic", {}).get("topic_type", "generic")]},
                    ]
                },
            }
        return {
            "visual_category": "timeline",
            "template_name": "timeline_card",
            "display_text": timeline_title,
            "fields": generic_timeline_fields(state),
        }
    if mode == "show_people":
        if state.get("active_topic", {}).get("topic_type") != "sports_match" and not _has_people(state):
            if _has_sources(state):
                return {
                    "visual_category": "timeline",
                    "template_name": "timeline_card",
                    "display_text": "Sources",
                    "fields": generic_sources_fields(state),
                }
            return {
                "visual_category": "topic_card",
                "template_name": "topic_card",
                "display_text": "Topic context",
                "fields": generic_topic_fields(state),
            }
        return {
            "visual_category": "comparison",
            "template_name": "comparison_card",
            "display_text": "People involved",
            "fields": generic_people_fields(state),
        }
    if mode == "show_comparison":
        return {
            "visual_category": "comparison",
            "template_name": "comparison_card",
            "display_text": "Topic comparison",
            "fields": generic_comparison_fields(state),
        }
    if mode == "start_match":
        return {
            "visual_category": "stat",
            "template_name": "scoreboard_card",
            "display_text": "Active match set",
            "fields": scoreboard_fields(state),
        }
    if mode == "show_match":
        return {
            "visual_category": "stat",
            "template_name": "scoreboard_card",
            "display_text": "Active match",
            "fields": scoreboard_fields(state),
        }
    if mode == "show_stats":
        if not any(state.get(key) for key in ("possession", "shots", "corners")):
            if _has_useful_events(state):
                return {
                    "visual_category": "timeline",
                    "template_name": "timeline_card",
                    "display_text": "Key events",
                    "fields": key_events_fields(state),
                }
            if _has_reliable_live_match_card(state):
                return {
                    "visual_category": "stat",
                    "template_name": "scoreboard_card",
                    "display_text": "Match status",
                    "fields": scoreboard_fields(state),
                }
        return {
            "visual_category": "stat",
            "template_name": "stats_card",
            "display_text": "Match stats",
            "fields": match_stats_fields(state),
        }
    if mode == "show_momentum":
        if not any(state.get(key) for key in ("possession", "shots", "corners")):
            if _has_useful_events(state):
                return {
                    "visual_category": "timeline",
                    "template_name": "timeline_card",
                    "display_text": "Key events",
                    "fields": key_events_fields(state),
                }
            if _has_reliable_live_match_card(state):
                return {
                    "visual_category": "stat",
                    "template_name": "scoreboard_card",
                    "display_text": "Match status",
                    "fields": scoreboard_fields(state),
                }
        return {
            "visual_category": "stat",
            "template_name": "stats_card",
            "display_text": "Momentum",
            "fields": momentum_fields(state),
        }
    if mode == "show_lineup":
        if not _has_real_lineups(state):
            if _has_useful_events(state):
                return {
                    "visual_category": "timeline",
                    "template_name": "timeline_card",
                    "display_text": "Key events",
                    "fields": key_events_fields(state),
                }
            if _has_reliable_live_match_card(state):
                return {
                    "visual_category": "stat",
                    "template_name": "scoreboard_card",
                    "display_text": "Match status",
                    "fields": scoreboard_fields(state),
                }
            return {
                "visual_category": "comparison",
                "template_name": "comparison_card",
                "display_text": "Matchup",
                "fields": matchup_visual_fields(state),
            }
        return {
            "visual_category": "lineup",
            "template_name": "lineup_card",
            "display_text": "Match lineups",
            "fields": lineup_fields(state),
        }
    if mode == "show_key_events":
        return {
            "visual_category": "timeline",
            "template_name": "timeline_card",
            "display_text": "Key events",
            "fields": key_events_fields(state),
        }
    if mode == "show_changes":
        return {
            "visual_category": "timeline",
            "template_name": "timeline_card",
            "display_text": "What changed",
            "fields": changes_fields(state, previous),
        }
    if mode == "compare_wingers":
        return {
            "visual_category": "comparison",
            "template_name": "comparison_card",
            "display_text": "Winger comparison",
            "fields": winger_comparison_fields(state),
        }
    if event_type == "goal":
        return {
            "visual_category": "goal",
            "template_name": "goal_card",
            "display_text": f"Goal: {state.get('score', '0-0')}",
            "fields": {
                "angle": f"Goal update at {state.get('minute', event.get('minute', 'live'))}",
                "sentence": f"{state.get('home_team', '')} vs {state.get('away_team', '')}".strip(" vs "),
                "subtitle": state.get("score", "0-0"),
            },
        }
    if event_type == "substitution":
        latest = (state.get("substitutions") or [{}])[-1]
        return {
            "visual_category": "substitution",
            "template_name": "substitution_card",
            "display_text": "Substitution",
            "fields": {
                "angle": latest.get("summary", "Substitution update"),
                "sentence": state.get("score", "0-0"),
                "subtitle": state.get("minute", event.get("minute", "")),
            },
        }
    if event_type in {"yellow", "red", "var", "injury", "penalty", "save", "chance", "halftime", "fulltime"}:
        return {
            "visual_category": "incident",
            "template_name": "incident_card",
            "display_text": event_type.replace("_", " ").title(),
            "fields": {
                "angle": f"{event_type.replace('_', ' ').title()} at {state.get('minute', event.get('minute', 'live'))}",
                "sentence": f"{state.get('home_team', '')} vs {state.get('away_team', '')}".strip(" vs "),
                "subtitle": state.get("score", "0-0"),
            },
        }
    if event_type == "corner":
        return {
            "visual_category": "stat",
            "template_name": "scoreboard_card",
            "display_text": "Corner update",
            "fields": scoreboard_fields(state),
        }
    return {
        "visual_category": "scoreboard",
        "template_name": "scoreboard_card",
        "display_text": "Live scoreboard",
        "fields": scoreboard_fields(state),
    }
