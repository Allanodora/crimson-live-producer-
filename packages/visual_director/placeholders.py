from __future__ import annotations

from typing import Any


CARD_STYLES: dict[str, dict[str, str]] = {
    "player_card": {
        "id": "player-card",
        "label": "Player Card",
        "emoji": "🧍",
        "accent": "#38BDF8",
        "background": "linear-gradient(135deg, rgba(8,47,73,0.96) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "team_card": {
        "id": "team-card",
        "label": "Team Card",
        "emoji": "🛡️",
        "accent": "#F97316",
        "background": "linear-gradient(135deg, rgba(124,45,18,0.96) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "country_card": {
        "id": "country-card",
        "label": "Country Card",
        "emoji": "🌍",
        "accent": "#22C55E",
        "background": "linear-gradient(135deg, rgba(20,83,45,0.96) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "competition_card": {
        "id": "competition-card",
        "label": "Competition Card",
        "emoji": "🏆",
        "accent": "#A78BFA",
        "background": "linear-gradient(135deg, rgba(76,29,149,0.96) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "quote_card": {
        "id": "quote-card",
        "label": "Quote Card",
        "emoji": "🗣️",
        "accent": "#EAB308",
        "background": "linear-gradient(135deg, rgba(113,63,18,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "stats_card": {
        "id": "stat-card",
        "label": "Stats Card",
        "emoji": "📊",
        "accent": "#22C55E",
        "background": "linear-gradient(135deg, rgba(20,83,45,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "comparison_card": {
        "id": "comparison-card",
        "label": "Comparison Card",
        "emoji": "⚖️",
        "accent": "#FB7185",
        "background": "linear-gradient(135deg, rgba(136,19,55,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "article_card": {
        "id": "article-card",
        "label": "Article Card",
        "emoji": "📰",
        "accent": "#A78BFA",
        "background": "linear-gradient(135deg, rgba(76,29,149,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "timeline_card": {
        "id": "timeline-card",
        "label": "Timeline Card",
        "emoji": "🕒",
        "accent": "#60A5FA",
        "background": "linear-gradient(135deg, rgba(30,64,175,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "fixture_card": {
        "id": "fixture-card",
        "label": "Fixture Card",
        "emoji": "📅",
        "accent": "#F59E0B",
        "background": "linear-gradient(135deg, rgba(120,53,15,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "formation_card": {
        "id": "formation-card",
        "label": "Formation Card",
        "emoji": "🧩",
        "accent": "#06B6D4",
        "background": "linear-gradient(135deg, rgba(22,78,99,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "standings_card": {
        "id": "standings-card",
        "label": "Standings Card",
        "emoji": "📈",
        "accent": "#34D399",
        "background": "linear-gradient(135deg, rgba(6,78,59,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "scoreboard_card": {
        "id": "scoreboard-card",
        "label": "Scoreboard Card",
        "emoji": "⏱️",
        "accent": "#60A5FA",
        "background": "linear-gradient(135deg, rgba(30,64,175,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "goal_card": {
        "id": "goal-card",
        "label": "Goal Card",
        "emoji": "🥅",
        "accent": "#22C55E",
        "background": "linear-gradient(135deg, rgba(20,83,45,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "incident_card": {
        "id": "incident-card",
        "label": "Incident Card",
        "emoji": "🚨",
        "accent": "#FB7185",
        "background": "linear-gradient(135deg, rgba(136,19,55,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "substitution_card": {
        "id": "substitution-card",
        "label": "Substitution Card",
        "emoji": "🔁",
        "accent": "#F59E0B",
        "background": "linear-gradient(135deg, rgba(120,53,15,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "lineup_card": {
        "id": "lineup-card",
        "label": "Lineup Card",
        "emoji": "🧩",
        "accent": "#06B6D4",
        "background": "linear-gradient(135deg, rgba(22,78,99,0.94) 0%, rgba(15,23,42,0.94) 100%)",
    },
    "topic_card": {
        "id": "topic-card",
        "label": "Topic Card",
        "emoji": "⚽",
        "accent": "#F97316",
        "background": "linear-gradient(135deg, rgba(15,23,42,0.94) 0%, rgba(30,41,59,0.92) 100%)",
    },
}


def _topic_fields(subject: str, record: dict[str, Any], assets: dict[str, Any], template_name: str) -> dict[str, Any]:
    sentence = str(record.get("title") or subject).strip()
    subtitle = assets.get("subtitle") or record.get("why_people_care") or template_name.replace("_", " ").title()
    return {
        "angle": sentence,
        "sentence": sentence,
        "subtitle": subtitle,
        "asset_title": assets.get("title", subject),
    }


def _stat_fields(subject: str, assets: dict[str, Any]) -> dict[str, Any]:
    live_data = assets.get("metadata", {}).get("live_data", {})
    player = live_data.get("player", {})
    team = live_data.get("team", {})
    match = live_data.get("match", {})
    if player:
        return {
            "slots": [
                {"label": "Apps", "value": player.get("appearances", "n/a")},
                {"label": "Goals", "value": player.get("goals", "n/a")},
                {"label": "Assists", "value": player.get("assists", "n/a")},
            ],
            "subject_line": f"{player.get('club', '')} • {player.get('position', '')}".strip(" •"),
        }
    if team:
        return {
            "slots": [
                {"label": "Form", "value": team.get("recent_form", "n/a")},
                {"label": "Next", "value": team.get("next_fixture", "n/a")},
                {"label": "Pos", "value": team.get("standings_position", "n/a")},
            ],
            "subject_line": team.get("league", subject),
        }
    if match:
        return {
            "slots": [
                {"label": "Score", "value": match.get("score", "n/a")},
                {"label": "Minute", "value": match.get("minute", "n/a")},
                {"label": "xG", "value": match.get("xg", "n/a")},
            ],
            "subject_line": f"Shots {match.get('shots', 'n/a')} • Corners {match.get('corners', 'n/a')}",
        }
    return {
        "slots": [
            {"label": "Form", "value": assets.get("metadata", {}).get("form", "Tracking form")},
            {"label": "Record", "value": assets.get("metadata", {}).get("record", "Recent record unavailable")},
            {"label": "Ranking", "value": assets.get("metadata", {}).get("ranking", "Ranking under review")},
        ],
        "subject_line": subject,
    }


def _quote_fields(subject: str, assets: dict[str, Any]) -> dict[str, Any]:
    live_data = assets.get("metadata", {}).get("live_data", {})
    quote = live_data.get("quote", {})
    if quote:
        speaker = quote.get("speaker", subject)
        source = quote.get("source", "")
        date = quote.get("date", "")
        attribution = " • ".join(part for part in [speaker, source, date] if part)
        return {
            "quote_text": quote.get("quote", "Quote unavailable."),
            "attribution": attribution or speaker,
        }
    return {
        "quote_text": assets.get("metadata", {}).get("quote", "No verified quote is loaded locally yet."),
        "attribution": subject,
    }


def _article_fields(subject: str, assets: dict[str, Any]) -> dict[str, Any]:
    live_data = assets.get("metadata", {}).get("live_data", {})
    article = live_data.get("article", {})
    if article:
        source_line = " • ".join(part for part in [article.get("source", ""), article.get("publish_time", "")] if part)
        return {
            "source": source_line or article.get("source", "Source"),
            "summary": article.get("headline", subject),
            "headline": article.get("headline", subject),
        }
    return {
        "source": assets.get("metadata", {}).get("source", "Editorial desk"),
        "summary": assets.get("caption", f"Source lane prepared for {subject}."),
    }


def _comparison_fields(subject: str, assets: dict[str, Any]) -> dict[str, Any]:
    comparison_assets = assets.get("comparison_assets", [])
    live_data = assets.get("metadata", {}).get("live_data", {})
    match = live_data.get("match", {})
    if len(comparison_assets) >= 2:
        left, right = comparison_assets[:2]
        if match:
            return {
                "columns": [
                    {"title": left.get("title", subject), "points": [f"Score {match.get('score', 'n/a')}", f"Possession {match.get('possession', 'n/a')}"]},
                    {"title": right.get("title", subject), "points": [f"Shots {match.get('shots', 'n/a')}", f"Cards {match.get('cards', 'n/a')}"]},
                ]
            }
        return {
            "columns": [
                {"title": left.get("title", subject), "points": [left.get("subtitle", "Current context"), left.get("caption", "Visual lane ready")]},
                {"title": right.get("title", subject), "points": [right.get("subtitle", "Current context"), right.get("caption", "Visual lane ready")]},
            ]
        }
    parts = [part.strip() for part in subject.split(" vs ", 1)]
    left = parts[0] if parts else subject
    right = parts[1] if len(parts) > 1 else "Other side"
    return {
        "columns": [
            {"title": left, "points": ["Current angle", "Recent form in focus"]},
            {"title": right, "points": ["Current angle", "Recent form in focus"]},
        ]
    }


def _timeline_fields(subject: str, memory_state: dict[str, Any]) -> dict[str, Any]:
    topics = memory_state.get("previous_topics", [])[-3:]
    return {
        "columns": [
            {"title": "Current", "points": [subject, memory_state.get("current_topic", subject)]},
            {"title": "Recent", "points": topics or ["No earlier topic yet"]},
        ]
    }


def _match_topic_fields(subject: str, record: dict[str, Any], assets: dict[str, Any]) -> dict[str, Any]:
    live_match = assets.get("metadata", {}).get("live_match", {})
    return {
        "angle": record.get("title", subject),
        "sentence": f"{live_match.get('home_team', '')} vs {live_match.get('away_team', '')}".strip(" vs ") or subject,
        "subtitle": " • ".join(
            part for part in [live_match.get("score", ""), live_match.get("minute", ""), live_match.get("status", "")] if part
        ) or assets.get("subtitle", ""),
        "asset_title": assets.get("title", subject),
    }


def _lineup_fields(subject: str, assets: dict[str, Any]) -> dict[str, Any]:
    live_data = assets.get("metadata", {}).get("live_data", {})
    match = live_data.get("match", {})
    lineups = match.get("lineups", []) or []
    substitutions = (assets.get("metadata", {}).get("live_match", {}) or {}).get("substitutions", []) or []
    if lineups:
        columns = []
        for lineup in lineups[:2]:
            team = lineup.get("team", {}) or {}
            coach = lineup.get("coach", {}) or {}
            starters = [item.get("player", {}).get("name", "") for item in lineup.get("startXI", []) if item.get("player", {}).get("name")]
            subs = [item.get("player", {}).get("name", "") for item in lineup.get("substitutes", []) if item.get("player", {}).get("name")]
            columns.append(
                {
                    "title": team.get("name", subject),
                    "points": [
                        f"Formation {lineup.get('formation', 'n/a')}",
                        f"Coach {coach.get('name', 'n/a')}",
                        f"XI {', '.join(starters[:5])}" if starters else "XI unavailable",
                        f"Subs {', '.join(subs[:4])}" if subs else "Subs unavailable",
                    ],
                }
            )
        return {
            "columns": columns,
            "subject_line": subject,
            "key_subs": [item.get("summary", "") for item in substitutions[-3:] if item.get("summary")],
        }
    return {
        "columns": [
            {"title": subject, "points": ["Formation unavailable", "Coach unavailable", "Starting XI unavailable", "Subs unavailable"]},
        ],
        "subject_line": subject,
        "key_subs": [item.get("summary", "") for item in substitutions[-3:] if item.get("summary")],
    }


def select_placeholder_card(
    record: dict[str, Any],
    intent: dict[str, Any],
    visual_plan: dict[str, Any],
    assets: dict[str, Any],
    memory_state: dict[str, Any],
) -> dict[str, Any]:
    template_name = visual_plan.get("template_name", "topic_card")
    subject = visual_plan.get("subject") or assets.get("title") or record.get("title") or "Local topic"
    base = dict(CARD_STYLES.get(template_name, CARD_STYLES["topic_card"]))
    category = visual_plan.get("visual_category", "topic_card")

    if template_name in {"player_card", "team_card", "country_card", "competition_card", "topic_card"}:
        fields = _topic_fields(subject, record, assets, template_name)
        headline = assets.get("title") or subject
        subheadline = fields["subtitle"]
    elif template_name == "scoreboard_card":
        fields = _stat_fields(subject, assets)
        headline = "Live Match"
        subheadline = fields.get("subject_line", subject)
    elif template_name == "goal_card":
        fields = _match_topic_fields(subject, record, assets)
        headline = "Goal"
        subheadline = fields["subtitle"]
    elif template_name == "incident_card":
        fields = _match_topic_fields(subject, record, assets)
        headline = "Key Incident"
        subheadline = fields["subtitle"]
    elif template_name == "substitution_card":
        fields = _match_topic_fields(subject, record, assets)
        headline = "Substitution"
        subheadline = fields["subtitle"]
    elif template_name == "stats_card":
        fields = _stat_fields(subject, assets)
        headline = subject
        subheadline = subject
    elif template_name == "quote_card":
        fields = _quote_fields(subject, assets)
        headline = subject
        subheadline = subject
    elif template_name == "article_card":
        fields = _article_fields(subject, assets)
        headline = fields.get("headline", subject)
        subheadline = subject
    elif template_name == "comparison_card":
        fields = _comparison_fields(subject, assets)
        headline = subject
        subheadline = subject
    elif template_name == "timeline_card":
        fields = _timeline_fields(subject, memory_state)
        headline = "Storyline"
        subheadline = subject
    elif template_name == "fixture_card":
        fields = {"angle": f"Next fixture context for {subject}", "sentence": record.get("title", subject)}
        headline = "Next Fixture"
        subheadline = subject
    elif template_name in {"formation_card", "lineup_card"}:
        fields = _lineup_fields(subject, assets)
        headline = "Lineups"
        subheadline = subject
    elif template_name == "standings_card":
        fields = _stat_fields(subject, assets)
        headline = "Standings"
        subheadline = subject
    else:
        fields = _topic_fields(subject, record, assets, template_name)
        headline = subject
        subheadline = fields["subtitle"]

    base["headline"] = headline
    base["subheadline"] = subheadline
    base["subject"] = subject
    base["layout_mode"] = visual_plan.get("layout_mode", "top_left_card")
    base["visual_category"] = category
    base["template_name"] = template_name
    base["display_text"] = visual_plan.get("display_text", "")
    base["fields"] = fields
    base["slots"] = fields.get("slots", [])
    base["lines"] = []
    base["assets"] = assets
    source_meta = assets.get("metadata", {}).get("data_source", {})
    base["data_source"] = source_meta
    base["source_label"] = source_meta.get("label", "UNKNOWN")
    base["source_timestamp"] = assets.get("metadata", {}).get("data_timestamp", "")
    base["intent_visual_type"] = intent.get("visual_type", "")
    return base
