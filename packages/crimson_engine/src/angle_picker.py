from __future__ import annotations

from collections import Counter

from src.pipeline_utils import jaccard_similarity, tokenize


TEMPLATE_DEFINITIONS = {
    "REAL OR CAP?": {
        "best_format": "square_image",
        "angle": "Use this only when the story is still claim-driven and people are deciding whether to buy it.",
        "events": {"transfer_rumor"},
        "caption_style": "skeptical",
    },
    "PAIN METER": {
        "best_format": "vertical_video",
        "angle": "Use this when the result or moment hurts, embarrasses, or drains the fan base.",
        "events": {"match_loss"},
        "caption_style": "fan-pain",
    },
    "INTERNET COURT": {
        "best_format": "square_image",
        "angle": "Use this when the internet is arguing over blame, accusations, or disciplinary fallout.",
        "events": {"controversy"},
        "caption_style": "debate-starter",
    },
    "THIS AGED BADLY": {
        "best_format": "vertical_video",
        "angle": "Use this only when a prior expectation or statement clearly looks wrong now.",
        "events": {"backfire"},
        "caption_style": "funny",
    },
    "WE ARE NOT DOING THIS AGAIN": {
        "best_format": "square_image",
        "angle": "Use this when the audience has seen the same messy pattern before and is exhausted already.",
        "events": {"repeat_cycle"},
        "caption_style": "funny",
    },
    "BREAKING DOWN WHAT HAPPENED": {
        "best_format": "vertical_video",
        "angle": "Use this when the story matters but a meme would feel forced or misleading.",
        "events": {"analysis_update", "injury_update", "managerial_change"},
        "caption_style": "explainer",
    },
    "WHO COOKED HERE?": {
        "best_format": "vertical_video",
        "angle": "Use this for rescue goals, takeover performances, comeback heroes, or someone who decisively changed the game.",
        "events": {"standout_performance"},
        "caption_style": "hype",
    },
}

QUIZ_MARKERS = ["quiz", "trivia", "leading scorers", "can you name", "daily", "round-up", "live reaction", "key stats"]
CONTROVERSY_STRONG_MARKERS = ["accused", "charged", "cleared", "disciplinary", "backlash", "gesture", "ban"]
BACKFIRE_STRONG_MARKERS = ["sacked", "backfired", "aged badly", "failed", "reversal", "despite saying"]
WHO_COOKED_MARKERS = ["rescue", "rescues", "equaliser", "equalizer", "winner", "hero", "dominant", "triumph", "inspired", "comeback"]
PAIN_MARKERS = ["loss", "collapse", "knocked out", "heavy defeat", "suffering", "embarrassing", "pain", "failed"]
REAL_OR_CAP_MARKERS = ["rumour", "rumor", "linked", "interest", "talks", "bid", "claim"]
EXPLAINER_MARKERS = ["ready", "explained", "what happened", "joins", "appointed", "manager", "fitness", "calm", "officially joined"]
GENERIC_PHRASES = {
    "a lot to prove",
    "changed the ending",
    "not letting this disappear",
    "fans are about to find out",
    "this one is more than",
    "reset",
}
GENERIC_ENTITIES = {"fifa", "world cup", "premier league", "football"}
TITLE_VERBS = [" appoint ", " joins ", " join ", " agrees ", " agree ", " announce ", " announces ", " says ", " keep ", " keeps ", " claim ", " claims "]
EXPLAINER_STRUCTURE_KEYS = [
    "this_matters_because",
    "bigger_question",
    "less_about_more_about",
    "for_fans_simple_question",
    "making_a_bet",
]


def choose_template(record: dict, enabled_templates: list[str]) -> str:
    title = record.get("title", "").lower()
    summary = record.get("summary", "").lower()
    text = f"{title} {summary}"
    event_type = record.get("event_type", "")

    if any(marker in text for marker in QUIZ_MARKERS):
        return ""
    if event_type == "backfire" and any(marker in text for marker in BACKFIRE_STRONG_MARKERS):
        return "THIS AGED BADLY" if "THIS AGED BADLY" in enabled_templates else ""
    if event_type == "standout_performance" and any(marker in text for marker in WHO_COOKED_MARKERS):
        return "WHO COOKED HERE?" if "WHO COOKED HERE?" in enabled_templates else ""
    if event_type == "controversy" and any(marker in text for marker in CONTROVERSY_STRONG_MARKERS):
        return "INTERNET COURT" if "INTERNET COURT" in enabled_templates else ""
    if event_type == "match_loss" and any(marker in text for marker in PAIN_MARKERS):
        return "PAIN METER" if "PAIN METER" in enabled_templates else ""
    if event_type == "transfer_rumor" and any(marker in text for marker in REAL_OR_CAP_MARKERS):
        return "REAL OR CAP?" if "REAL OR CAP?" in enabled_templates else ""
    if event_type in {"analysis_update", "injury_update", "managerial_change"}:
        return "BREAKING DOWN WHAT HAPPENED" if "BREAKING DOWN WHAT HAPPENED" in enabled_templates else ""
    if event_type == "repeat_cycle":
        return "WE ARE NOT DOING THIS AGAIN" if "WE ARE NOT DOING THIS AGAIN" in enabled_templates else ""

    for template_name, details in TEMPLATE_DEFINITIONS.items():
        if template_name in enabled_templates and event_type in details["events"]:
            return template_name
    return ""


def primary_subject(record: dict) -> str:
    explicit = (record.get("primary_subject") or "").strip()
    if explicit:
        return explicit
    raw_title = record.get("title", "").strip()
    if " - " in raw_title:
        left, right = raw_title.split(" - ", 1)
        right_lower = right.strip().lower()
        if not right_lower.startswith(("will ", "why ", "how ", "what ", "who ")):
            if 1 <= len(right.split()) <= 3:
                return right.strip(" '\"")
            if 1 <= len(left.split()) <= 4:
                return left.strip(" '\"")

    title = f" {record.get('title', '').strip()} "
    for verb in TITLE_VERBS:
        if verb in title.lower():
            candidate = title.lower().split(verb, 1)[0].strip(" -:?'\"")
            if candidate and len(candidate.split()) <= 5:
                return " ".join(word.capitalize() if word.islower() else word for word in candidate.split())

    first_word = raw_title.split()[0].strip(" '\"?,.!") if raw_title.split() else ""
    if first_word and first_word.lower() not in GENERIC_ENTITIES and first_word.lower() not in {"world", "premier", "football"}:
        return first_word

    entities = record.get("entities", [])
    specific_entities = [entity for entity in entities if entity.lower() not in GENERIC_ENTITIES]
    if specific_entities:
        return specific_entities[0]
    if entities:
        return entities[0]
    plain_title = record.get("title", "").replace("?", "").replace("!", "")
    return " ".join(plain_title.split()[:4]).strip() or "This story"


def secondary_subject(record: dict) -> str:
    explicit = (record.get("secondary_subject") or "").strip()
    if explicit:
        return explicit
    entities = record.get("entities", [])
    specific_entities = [entity for entity in entities if entity.lower() not in GENERIC_ENTITIES]
    if len(specific_entities) > 1:
        return specific_entities[1]
    if len(specific_entities) == 1 and len(entities) > 1:
        for entity in entities:
            if entity != specific_entities[0]:
                return entity
    if len(entities) > 1:
        return entities[1]
    matched = record.get("matched_categories", [])
    if matched:
        return matched[0].replace("_", " ")
    return record.get("source", "the timeline")


def shorten_headline(title: str, limit: int = 54) -> str:
    clean = " ".join(title.split())
    if len(clean) <= limit:
        return clean
    clipped = clean[: limit - 1].rsplit(" ", 1)[0]
    return clipped + "..."


def variant_index(record: dict, size: int) -> int:
    return sum(ord(char) for char in record.get("id", "")) % size


def choose_variant(options: list[str], record: dict) -> str:
    return options[variant_index(record, len(options))]


def preferred_team(record: dict) -> str:
    return record.get("club_or_team") or secondary_subject(record) or primary_subject(record)


def preferred_person(record: dict) -> str:
    raw = record.get("player_or_manager", "")
    if raw:
        return raw.split(",")[0].strip()
    return primary_subject(record)


def build_hook(record: dict) -> str:
    subject = primary_subject(record)
    team = preferred_team(record)
    person = preferred_person(record)
    action = record.get("action", "the latest move")
    text = f"{record.get('title', '')} {record.get('summary', '')}".lower()
    template = record.get("template_used", "")
    event_type = record.get("event_type")

    if template == "REAL OR CAP?":
        return f"{subject} is back in rumor season, and the noise is moving faster than the proof."
    if template == "INTERNET COURT":
        return f"{subject} is at the center of another football argument the timeline refuses to close."
    if template == "PAIN METER":
        return "This is the kind of scoreline that ruins the rest of the evening."
    if template == "WHO COOKED HERE?":
        return f"{person} turned up when the match needed a main character."
    if template == "THIS AGED BADLY":
        return "The original take looked fine right up until football embarrassed it."
    if template == "WE ARE NOT DOING THIS AGAIN":
        return "Everyone knows this plot, and nobody trusts it anymore."
    if event_type == "injury_update":
        return f"{person} says the body is ready. {team} supporters are waiting to see if the football agrees."
    if event_type == "managerial_change":
        return f"{team} have moved on {action}, which means the pressure now shifts from announcement to proof."
    if "officially joined" in text or "joins" in text:
        return f"{subject} is no longer just a talking point. {team} have made it a real decision."
    return f"{subject} just became the center of a story people are still trying to interpret."


def build_debate_question(record: dict) -> str:
    subject = primary_subject(record)
    secondary = secondary_subject(record) or preferred_team(record)
    team = preferred_team(record)
    person = preferred_person(record)
    template = record.get("template_used", "")
    event_type = record.get("event_type", "")

    if template == "REAL OR CAP?":
        return f"Are you buying this {subject} story yet, or is the evidence still too thin?"
    if template == "INTERNET COURT":
        return f"Did this decision settle anything, or is the {subject} argument only getting louder from here?"
    if template == "PAIN METER":
        return f"How long would it take you to recover from a result like that if you supported {subject}?"
    if template == "WHO COOKED HERE?":
        return f"Was {person} the real match-winner here, or did someone else deserve the spotlight?"
    if template == "THIS AGED BADLY":
        return f"What looked safer at the time than it does now for {subject}?"
    if template == "WE ARE NOT DOING THIS AGAIN":
        return f"Why do fanbases keep getting dragged back into this exact {subject} cycle?"
    if event_type == "managerial_change":
        return f"Does this feel like vision from {team}, or a panic move dressed up as planning?"
    if event_type == "injury_update":
        return f"Does this {person} update calm you down, or make you even more nervous about {team}?"
    return f"What does this actually tell you about what {team} think needs fixing?"


def build_punchline(record: dict) -> str:
    subject = primary_subject(record)
    secondary = secondary_subject(record) or preferred_team(record)
    team = preferred_team(record)
    person = preferred_person(record)
    text = f"{record.get('title', '')} {record.get('summary', '')}".lower()
    template = record.get("template_used", "")

    if template == "REAL OR CAP?":
        options = [
            f"The rumor is loud, but the evidence still needs to catch up on {subject}.",
            f"People are talking up {subject}, but the proof is still jogging behind the headline.",
            f"The story around {subject} is moving fast. The certainty is not.",
        ]
        return choose_variant(options, record)
    if template == "INTERNET COURT":
        options = [
            f"The official line is in, but the argument around {subject} is nowhere near over.",
            f"The official line is in. The argument around {subject} clearly is not.",
            f"This one has already moved past the statement stage and straight into timeline arguments.",
        ]
        return choose_variant(options, record)
    if template == "PAIN METER":
        options = [
            "That is the type of result that makes fans stare at the wall for 20 minutes.",
            f"{subject} fans were already halfway to relief before football snatched it back.",
            f"This is the kind of swing that leaves a fanbase replaying the same moment all night.",
        ]
        return choose_variant(options, record)
    if template == "WHO COOKED HERE?":
        options = [
            f"That is exactly the kind of moment that turns {subject} into the story of the match.",
            f"When the match needed a hero, {subject} was the one who grabbed the camera.",
            f"{subject} did not just show up. They bent the whole match around themselves.",
        ]
        return choose_variant(options, record)
    if template == "THIS AGED BADLY":
        options = [
            "The take looked safe at the time. Then football did what football does.",
            f"{subject} did not need a long speech here. The new reality handled the embarrassment on its own.",
            f"What felt comfortable earlier now reads like a screenshot waiting to be reposted.",
        ]
        return choose_variant(options, record)
    if template == "WE ARE NOT DOING THIS AGAIN":
        options = [
            "We have seen this movie before, and somehow everyone is still buying tickets.",
            f"The warning signs around {subject} are familiar enough that nobody should need a sequel.",
            f"This is one of those stories where the fan reaction starts before the next line even arrives.",
        ]
        return choose_variant(options, record)
    if record.get("event_type") == "injury_update":
        options = [
            f"{person} says he is good to go, but {team} fans will not breathe properly until the whistle blows.",
            f"The update sounds calm. The nerves around {team} are doing something else entirely.",
            f"Availability stories like this always sound simple until the first real sprint tests them.",
        ]
        return choose_variant(options, record)
    if record.get("event_type") == "managerial_change":
        options = [
            f"This is not just a manager announcement. {team} are choosing what kind of pressure they want next.",
            f"{team} have made the call. Now the argument shifts from why to whether it actually works.",
            f"The appointment is only the easy part. The real question is what {team} think it fixes.",
        ]
        return choose_variant(options, record)
    if "officially joined" in text or "joins" in text or "signing" in text:
        options = [
            f"This move matters because it tells you where {team} think the problem really is.",
            f"The paperwork is done, which means the conversation now moves from rumor to consequence.",
            f"{team} have turned a talking point into an actual decision, and that changes the pressure around it.",
        ]
        return choose_variant(options, record)
    options = [
        f"This move matters because it tells you where {team} think the problem really is.",
        f"This story is not really about noise. It is about what {team} are trying to solve.",
        f"The headline is simple. The bigger question is what this says about the club's real priorities.",
    ]
    return choose_variant(options, record)


def pick_explainer_structure(record: dict, structure_counts: Counter[str]) -> str:
    offset = variant_index(record, len(EXPLAINER_STRUCTURE_KEYS))
    ordered = EXPLAINER_STRUCTURE_KEYS[offset:] + EXPLAINER_STRUCTURE_KEYS[:offset]
    under_limit = [key for key in ordered if structure_counts[key] < 2]
    if under_limit:
        return under_limit[0]
    return min(ordered, key=lambda key: structure_counts[key])


def build_explainer_caption(record: dict, structure_key: str) -> tuple[str, str]:
    team = preferred_team(record)
    person = preferred_person(record)
    action = record.get("action", "made a move")
    stakes = record.get("stakes", "the pressure changes from here")
    summary = record.get("summary", "")
    event_type = record.get("event_type", "")

    if event_type == "injury_update":
        options = {
            "this_matters_because": (
                f"This matters because {team} do not experience this as a routine fitness update.",
                f"{person} says he is ready, but {stakes}.",
            ),
            "bigger_question": (
                f"The bigger question is not what {person} says. It is what {team} can safely ask of him.",
                f"The quote sounds confident. {stakes.capitalize()}.",
            ),
            "less_about_more_about": (
                f"This is less about optimism and more about whether {team} can trust the body to hold up.",
                f"{summary} The tension sits in the risk, not the quote.",
            ),
            "for_fans_simple_question": (
                f"For {team} fans, this creates a simple question: is {person} ready enough, or just willing enough?",
                f"{action.capitalize()} always sounds better before the first hard sprint. {stakes.capitalize()}.",
            ),
            "making_a_bet": (
                f"{team} are not just managing an update here. They are making a bet on {person}.",
                f"If they need him early, {stakes}.",
            ),
        }
        return options.get(structure_key, options["this_matters_because"])

    if event_type == "managerial_change":
        options = {
            "this_matters_because": (
                f"This matters because {team} are showing what they think needs fixing.",
                f"{action.capitalize()} is the headline, but {stakes}.",
            ),
            "bigger_question": (
                f"The bigger question is whether {team} have actually chosen the right answer here.",
                f"The appointment explains the intention. {stakes.capitalize()}.",
            ),
            "less_about_more_about": (
                f"This is less about the unveiling and more about what {team} are betting on next.",
                f"{summary} The real read is in the pressure behind the move.",
            ),
            "for_fans_simple_question": (
                f"For {team} fans, this creates a simple question: does this solve the right problem?",
                f"{action.capitalize()} sounds decisive. {stakes.capitalize()}.",
            ),
            "making_a_bet": (
                f"{team} are not just making a move here. They are making a bet on what comes next.",
                f"The dugout changed first. {stakes.capitalize()}.",
            ),
        }
        return options.get(structure_key, options["this_matters_because"])

    if structure_key == "this_matters_because":
        short = f"This matters because {team} are showing what they think needs fixing."
        long = f"{person if event_type == 'injury_update' else team} are now tied to this call. {stakes.capitalize()}."
    elif structure_key == "bigger_question":
        short = f"The bigger question is whether {team} have actually chosen the right answer here."
        long = f"The headline is {action}, but the real tension is underneath it. {stakes.capitalize()}."
    elif structure_key == "less_about_more_about":
        short = f"This is less about the announcement and more about what {team} are betting on next."
        long = f"{summary} But the deeper read is simple: {stakes}."
    elif structure_key == "for_fans_simple_question":
        short = f"For {team} fans, this creates a simple question: will this solve anything quickly?"
        long = f"{action.capitalize()} sounds tidy on paper. {stakes.capitalize()}."
    else:
        short = f"{team} are not just making a move here. They are making a bet on what comes next."
        long = f"{action.capitalize()} is one thing. The bigger risk is whether {stakes}."
    return short.strip(), long.strip()


def build_caption_package(record: dict, structure_key: str = "") -> tuple[str, str, str]:
    subject = primary_subject(record)
    secondary = secondary_subject(record)
    hook = build_hook(record)
    punchline = build_punchline(record)
    debate_question = build_debate_question(record)
    template = record["template_used"]

    if template == "BREAKING DOWN WHAT HAPPENED":
        short_caption, explainer_tail = build_explainer_caption(record, structure_key or "this_matters_because")
        long_caption = f"{hook} {short_caption} {explainer_tail}"
    elif template == "REAL OR CAP?":
        short_caption = punchline
        long_caption = f"{hook} {punchline} Until the evidence gets stronger, this belongs in the skeptical pile."
    elif template == "INTERNET COURT":
        short_caption = punchline
        long_caption = f"{hook} {punchline} Officially, one part of the story is settled. Socially, absolutely not."
    elif template == "PAIN METER":
        short_caption = punchline
        long_caption = f"{hook} {punchline} Results like that always leave a fanbase arguing over what should have been put away earlier."
    elif template == "WHO COOKED HERE?":
        short_caption = punchline
        long_caption = f"{hook} {punchline} That is why the biggest moment of the match now belongs to {subject}."
    elif template == "THIS AGED BADLY":
        short_caption = punchline
        long_caption = f"{hook} {punchline} The old confidence looks a lot shakier once the new outcome lands."
    else:
        short_caption = punchline
        long_caption = f"{hook} {punchline} {debate_question}"

    title_option = f"{record['template_used']} | {shorten_headline(record['title'], 46)}"
    return short_caption.strip(), long_caption.strip(), title_option


def connected_to_event(record: dict) -> bool:
    template = record.get("template_used", "")
    definition = TEMPLATE_DEFINITIONS.get(template)
    if not definition:
        return False
    return record.get("event_type", "") in definition["events"]


def phrase_signature(record: dict) -> str:
    template = record.get("template_used", "")
    caption = record.get("caption_short", "").lower()
    if template == "BREAKING DOWN WHAT HAPPENED":
        return record.get("caption_structure_used", "explainer_generic")
    if template == "REAL OR CAP?":
        return "real_or_cap_skeptical"
    if template == "INTERNET COURT":
        return "internet_court_debate"
    if template == "PAIN METER":
        return "pain_meter_suffering"
    if template == "WHO COOKED HERE?":
        return "who_cooked_praise"
    if template == "THIS AGED BADLY":
        return "aged_badly_backfire"
    if template == "WE ARE NOT DOING THIS AGAIN":
        return "repeat_cycle_tired"
    return f"{template.lower()}_generic"


def compute_scores(record: dict, phrase_counts: Counter[str]) -> dict[str, float]:
    title = record.get("title", "")
    summary = record.get("summary", "")
    short_caption = record.get("caption_short", "")
    long_caption = record.get("caption_long", "")
    template = record.get("template_used", "")
    matched_categories = record.get("matched_categories", [])
    entities = record.get("entities", [])
    specific_subjects = [
        record.get("primary_subject", ""),
        record.get("secondary_subject", ""),
        record.get("club_or_team", ""),
        record.get("player_or_manager", "").split(",")[0].strip(),
    ]
    signature = phrase_signature(record)
    text = f"{title} {summary}".lower()

    relevance_score = 0.45
    if matched_categories:
        relevance_score += min(0.2, 0.08 * len(matched_categories))
    if entities:
        relevance_score += min(0.12, 0.04 * len(entities))
    if len(tokenize(summary)) >= 10:
        relevance_score += 0.08
    if len(tokenize(title)) >= 5:
        relevance_score += 0.06

    template_match_score = 0.55 if connected_to_event(record) else 0.2
    if template == "THIS AGED BADLY" and any(marker in text for marker in BACKFIRE_STRONG_MARKERS):
        template_match_score += 0.2
    elif template == "WHO COOKED HERE?" and any(marker in text for marker in WHO_COOKED_MARKERS):
        template_match_score += 0.2
    elif template == "INTERNET COURT" and any(marker in text for marker in CONTROVERSY_STRONG_MARKERS):
        template_match_score += 0.2
    elif template == "PAIN METER" and any(marker in text for marker in PAIN_MARKERS):
        template_match_score += 0.18
    elif template == "BREAKING DOWN WHAT HAPPENED" and any(marker in text for marker in EXPLAINER_MARKERS):
        template_match_score += 0.14
    elif template == "REAL OR CAP?" and any(marker in text for marker in REAL_OR_CAP_MARKERS):
        template_match_score += 0.18

    caption_quality_score = 0.42
    similarity_to_title = jaccard_similarity(short_caption, title)
    similarity_to_summary = jaccard_similarity(short_caption, summary)
    if 8 <= len(tokenize(short_caption)) <= 24:
        caption_quality_score += 0.16
    if similarity_to_title < 0.45:
        caption_quality_score += 0.12
    if similarity_to_summary < 0.5:
        caption_quality_score += 0.12
    if entities and any(entity.lower() in f"{short_caption} {long_caption}".lower() for entity in entities[:2]):
        caption_quality_score += 0.08
    if any(subject and subject.lower() in f"{short_caption} {long_caption}".lower() for subject in specific_subjects):
        caption_quality_score += 0.06
    if phrase_counts[signature] > 1:
        caption_quality_score -= 0.12
    if any(phrase in short_caption.lower() for phrase in GENERIC_PHRASES):
        caption_quality_score -= 0.1
    if len(set(tokenize(short_caption))) < 7:
        caption_quality_score -= 0.08

    novelty_score = 0.58
    if len(matched_categories) >= 2:
        novelty_score += 0.08
    if similarity_to_summary < 0.45:
        novelty_score += 0.08
    if phrase_counts[signature] == 1:
        novelty_score += 0.06
    if record.get("event_type") in {"controversy", "backfire", "standout_performance"}:
        novelty_score += 0.06

    postability_score = 0.52
    if template == "REAL OR CAP?":
        postability_score += 0.14
    if template == "BREAKING DOWN WHAT HAPPENED":
        postability_score += 0.18
    if template == "INTERNET COURT":
        postability_score += 0.14
    if template in {"PAIN METER", "THIS AGED BADLY", "WHO COOKED HERE?"}:
        postability_score += 0.12
    if len(record.get("safety_notes", [])) <= 2:
        postability_score += 0.06
    if any(marker in text for marker in QUIZ_MARKERS):
        postability_score -= 0.2

    return {
        "relevance_score": round(min(0.94, relevance_score), 2),
        "template_match_score": round(min(0.94, template_match_score), 2),
        "caption_quality_score": round(max(0.0, min(0.94, caption_quality_score)), 2),
        "novelty_score": round(min(0.94, novelty_score), 2),
        "postability_score": round(min(0.94, postability_score), 2),
    }


def overall_confidence(scores: dict[str, float]) -> float:
    weighted = (
        scores["relevance_score"] * 0.24
        + scores["template_match_score"] * 0.22
        + scores["caption_quality_score"] * 0.24
        + scores["novelty_score"] * 0.14
        + scores["postability_score"] * 0.16
    )
    return round(weighted, 2)


def apply_angles(records: list[dict], threshold: float, enabled_templates: list[str], quality_gates: dict[str, float]) -> list[dict]:
    updated: list[dict] = []

    for record in records:
        if record.get("pass_fail_reason", "").startswith(("exact_duplicate_of", "near_duplicate_of")):
            updated.append(record)
            continue
        if not record.get("title"):
            record["pass_fail_reason"] = "unclear_title"
            updated.append(record)
            continue
        if not record.get("summary"):
            record["pass_fail_reason"] = "empty_summary"
            updated.append(record)
            continue
        if record.get("event_type") == "unknown":
            record["pass_fail_reason"] = "unknown_event_type"
            updated.append(record)
            continue

        template = choose_template(record, enabled_templates)
        if not template:
            record["pass_fail_reason"] = "no_connected_template"
            updated.append(record)
            continue

        definition = TEMPLATE_DEFINITIONS[template]
        record["template_used"] = template
        record["best_format"] = definition["best_format"]
        record["meme_angle"] = definition["angle"]
        record["caption_style"] = definition["caption_style"]
        record["headline_short"] = shorten_headline(record["title"])
        record["hook"] = build_hook(record)
        record["debate_question"] = build_debate_question(record)
        updated.append(record)

    structure_counts: Counter[str] = Counter()
    for record in updated:
        if not record.get("template_used"):
            continue
        if record["template_used"] == "BREAKING DOWN WHAT HAPPENED":
            structure_key = pick_explainer_structure(record, structure_counts)
            structure_counts[structure_key] += 1
            record["caption_structure_used"] = structure_key
        else:
            record["caption_structure_used"] = record["template_used"].lower().replace(" ", "_").replace("?", "").replace("-", "_")

        record["punchline"] = build_punchline(record)
        record["caption_short"], record["caption_long"], record["title_option"] = build_caption_package(
            record,
            record.get("caption_structure_used", ""),
        )
        record["caption"] = record["caption_short"]

    phrase_counts = Counter(phrase_signature(record) for record in updated if record.get("template_used"))

    for record in updated:
        if not record.get("template_used"):
            continue
        signature = phrase_signature(record)
        record["repeated_phrase_warning"] = f"Repeated pattern: {signature}" if phrase_counts[signature] > 1 else ""
        record["score_breakdown"] = compute_scores(record, phrase_counts)
        record["confidence_score"] = overall_confidence(record["score_breakdown"])

        if not connected_to_event(record):
            record["pass_fail_reason"] = "template_event_mismatch"
        elif record["score_breakdown"]["template_match_score"] < quality_gates["template_match_score"]:
            record["pass_fail_reason"] = "template_match_too_weak"
        elif record["score_breakdown"]["caption_quality_score"] < quality_gates["caption_quality_score"]:
            record["pass_fail_reason"] = "caption_quality_too_weak"
        elif record["score_breakdown"]["postability_score"] < quality_gates["postability_score"]:
            record["pass_fail_reason"] = "postability_too_weak"
        elif record.get("confidence_score", 0.0) < max(threshold, quality_gates["confidence_score"]):
            record["pass_fail_reason"] = "below_confidence_threshold"
        else:
            record["pass_fail_reason"] = "passed_generation_gate"

    return updated
