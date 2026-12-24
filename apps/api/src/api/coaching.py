import json
import re
from collections import Counter
from dataclasses import dataclass
from typing import Literal

from db.models.meeting import Meeting
from db.models.transcript_segment import TranscriptSegment

CoachingProfile = Literal["general", "qhse", "rail", "management", "negotiation", "interview", "training"]

COACHING_PROFILES: tuple[CoachingProfile, ...] = (
    "general",
    "qhse",
    "rail",
    "management",
    "negotiation",
    "interview",
    "training",
)

_PROFILE_GUIDANCE: dict[CoachingProfile, dict[str, str]] = {
    "general": {
        "response": "Répondez avec une phrase courte, puis vérifiez le point avec l’interlocuteur.",
        "argument": "Appuyez votre argument sur un fait, une règle ou un résultat mesurable.",
        "objection": "Reconnaissez l’objection, puis proposez une condition ou une solution.",
        "speaking": "Faites une pause et donnez la parole à un autre participant.",
        "action": "Confirmez un responsable, une échéance et un critère de réussite.",
    },
    "qhse": {
        "response": "Reliez votre réponse à un risque, une mesure de maîtrise et une preuve QHSE.",
        "argument": "Appuyez-vous sur une analyse de risque, une procédure ou un indicateur de sécurité.",
        "objection": "Transformez l’objection en action de maîtrise du risque avec un responsable.",
        "speaking": "Faites une pause sécurité et vérifiez que chaque risque a un propriétaire.",
        "action": "Définissez une action QHSE avec risque, contrôle, responsable et échéance.",
    },
    "rail": {
        "response": "Précisez la règle ferroviaire, la procédure applicable et le retour d’expérience.",
        "argument": "Appuyez-vous sur une référence technique, une consigne ou un événement de sécurité.",
        "objection": "Examinez l’objection sous l’angle de la sécurité ferroviaire et de la conformité.",
        "speaking": "Faites une pause pour vérifier la compréhension de la consigne par tous.",
        "action": "Associez chaque action ferroviaire à une procédure, un responsable et un contrôle.",
    },
    "management": {
        "response": "Formulez une attente observable et proposez un point de suivi court.",
        "argument": "Reliez votre argument à un objectif d’équipe et à un résultat observable.",
        "objection": "Écoutez l’objection managériale, puis clarifiez les moyens ou les priorités.",
        "speaking": "Répartissez la parole pour éviter qu’un seul point de vue ne domine.",
        "action": "Transformez la décision en action avec responsable, échéance et indicateur.",
    },
    "negotiation": {
        "response": "Proposez une option conditionnelle et demandez ce que l’autre partie attend en retour.",
        "argument": "Appuyez-vous sur un intérêt commun, un fait vérifiable et une option de repli.",
        "objection": "Reformulez l’objection comme un intérêt à satisfaire, sans escalade.",
        "speaking": "Laissez de la place à l’autre partie avant de conclure.",
        "action": "Notez les concessions, les conditions et la prochaine étape de négociation.",
    },
    "interview": {
        "response": "Structurez votre réponse avec situation, action personnelle et résultat.",
        "argument": "Illustrez votre argument par une réalisation concrète et mesurable.",
        "objection": "Répondez à l’objection avec un exemple qui démontre votre capacité d’adaptation.",
        "speaking": "Prenez le temps de structurer votre propos avant de conclure.",
        "action": "Notez la compétence démontrée et la preuve à préparer pour la suite.",
    },
    "training": {
        "response": "Proposez une explication courte suivie d’un exemple ou d’une question de vérification.",
        "argument": "Appuyez votre argument sur un objectif pédagogique et un exemple applicable.",
        "objection": "Utilisez l’objection comme une question à éclaircir avec un exemple.",
        "speaking": "Alternez explication et participation pour faciliter l’apprentissage.",
        "action": "Définissez un exercice court et un critère observable de réussite.",
    },
}

_ACTION = re.compile(r"\b(?:action|todo|à faire)\b", re.IGNORECASE)
_QUESTION = re.compile(r"\?|\b(?:comment|pourquoi|quel|quelle|quels|quelles|peux-tu|pouvez-vous)\b", re.IGNORECASE)
_ARGUMENT = re.compile(r"\b(?:parce que|donc|car|afin de|pour|grâce à)\b", re.IGNORECASE)
_OBJECTION = re.compile(
    r"\b(?:mais|cependant|problème|risque|objection|je crains|à condition que|pas d’accord|pas d'accord)\b",
    re.IGNORECASE,
)
_AFFIRMATIVE = re.compile(r"\b(?:oui|d’accord|d'accord|toujours|possible|accord)\b", re.IGNORECASE)
_NEGATIVE = re.compile(r"\b(?:non|pas d’accord|pas d'accord|jamais|impossible|refus)\b", re.IGNORECASE)
_STOPWORDS = {
    "about",
    "avec",
    "dans",
    "de",
    "des",
    "du",
    "elle",
    "en",
    "est",
    "et",
    "être",
    "il",
    "ils",
    "la",
    "le",
    "les",
    "leur",
    "mais",
    "ne",
    "nos",
    "notre",
    "nous",
    "on",
    "ou",
    "par",
    "pas",
    "pour",
    "que",
    "qui",
    "sur",
    "un",
    "une",
    "vous",
}


@dataclass(frozen=True)
class CoachingSuggestion:
    kind: str
    text: str
    source: str = "local_rules"
    fallback: bool = True
    assessment: dict[str, list[str]] | None = None
    latency_ms: float | None = None
    cost_amount: float | None = None
    cost_currency: str | None = None
    cost_note: str | None = "non estimé"
    upstream_provider: str | None = None


SUGGESTION_KINDS = frozenset({"contradiction", "objection", "speaking", "response", "action", "argument"})
ASSESSMENT_PROFILES = frozenset({"qhse", "rail"})
ASSESSMENT_SECTIONS = (
    ("facts", "Faits établis"),
    ("requirements", "Exigences réglementaires"),
    ("hypotheses", "Hypothèses"),
    ("recommendations", "Recommandations"),
)


def _guidance(profile: str, kind: str) -> str:
    return _PROFILE_GUIDANCE.get(profile, _PROFILE_GUIDANCE["general"]).get(
        kind, _PROFILE_GUIDANCE["general"][kind]
    )


def _excerpt(text: str, limit: int = 160) -> str:
    normalized = " ".join(text.split())
    return normalized if len(normalized) <= limit else normalized[: limit - 1].rstrip() + "…"


def _topics(text: str) -> set[str]:
    return {
        token
        for token in re.findall(r"[a-zà-ÿ0-9]+", text.casefold())
        if len(token) >= 4 and token not in _STOPWORDS
    }


def _potential_contradiction(segments: list[TranscriptSegment]) -> bool:
    for index, left in enumerate(segments):
        for right in segments[index + 1 :]:
            if left.speaker_id == right.speaker_id:
                continue
            left_affirmative = bool(_AFFIRMATIVE.search(left.text))
            right_affirmative = bool(_AFFIRMATIVE.search(right.text))
            left_negative = bool(_NEGATIVE.search(left.text))
            right_negative = bool(_NEGATIVE.search(right.text))
            if not ((left_affirmative and right_negative) or (left_negative and right_affirmative)):
                continue
            if _topics(left.text) & _topics(right.text):
                return True
    return False


def profile_prompt(profile: str) -> str:
    guidance = _PROFILE_GUIDANCE.get(profile, _PROFILE_GUIDANCE["general"])
    return "Profil de coaching : " + profile + ". " + " ".join(guidance.values())


def assessment_prompt(profile: str) -> str:
    if profile not in ASSESSMENT_PROFILES:
        return ""
    return (
        "Pour ce profil, distingue obligatoirement dans la réponse les sections « Faits établis », "
        "« Exigences réglementaires », « Hypothèses » et « Recommandations ». "
        "N’invente aucune exigence réglementaire : cite sa source ou indique qu’elle n’est pas vérifiée. "
        "Les propos du transcript sont des déclarations à confirmer, pas des faits établis."
    )


def live_coaching_prompt(segments: list[TranscriptSegment], profile: str) -> str:
    recent = segments[-8:]
    transcript = "\n".join(
        f"[{segment.speaker_id or 'inconnu'}] {segment.text}" for segment in recent
    ) or "(aucun segment)"
    assessment_shape = ""
    if profile in ASSESSMENT_PROFILES:
        assessment_shape = (
            ', "assessment":{"facts":[],"requirements":[],"hypotheses":[],"recommendations":[]}'
        )
    return (
        "Tu es le coach discret d’une réunion en français. Produis une seule suggestion actionnable.\n"
        "Réponds uniquement avec un JSON valide : "
        '{"kind":"response|argument|contradiction|objection|speaking|action","text":"suggestion"'
        + assessment_shape
        + "}\n"
        "Si moins de trois segments sont disponibles ou si aucune suggestion fiable n’est possible, "
        'réponds {"kind":"none","text":""}\n'
        + profile_prompt(profile)
        + "\nTranscript récent :\n"
        + transcript
        + (
            "\nPour l’objet assessment, distingue les faits établis, les exigences réglementaires sourcées, "
            "les hypothèses et les recommandations. N’invente aucune exigence et ne transforme pas les "
            "déclarations du transcript en faits établis."
            if profile in ASSESSMENT_PROFILES
            else ""
        )
    )


def _json_object(raw: str) -> dict[str, object]:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError("Expected a JSON object")
    return value


def parse_live_suggestion(raw: str, provider: str, *, require_assessment: bool = False) -> CoachingSuggestion | None:
    value = _json_object(raw)
    kind = value.get("kind")
    if kind == "none":
        return None
    if not isinstance(kind, str) or kind not in SUGGESTION_KINDS:
        raise ValueError("Invalid suggestion kind")
    text = value.get("text")
    if not isinstance(text, str) or not text.strip():
        raise ValueError("Suggestion text is empty")
    raw_assessment = value.get("assessment")
    assessment: dict[str, list[str]] | None = None
    if raw_assessment is not None:
        if not isinstance(raw_assessment, dict):
            raise ValueError("Invalid assessment")
        assessment = {}
        for key, _ in ASSESSMENT_SECTIONS:
            items = raw_assessment.get(key)
            if not isinstance(items, list) or any(not isinstance(item, str) for item in items):
                raise ValueError("Invalid assessment section")
            assessment[key] = items
    if require_assessment and assessment is None:
        raise ValueError("Assessment is required for this profile")
    return CoachingSuggestion(
        kind=kind,
        text=text.strip(),
        source=provider,
        fallback=False,
        assessment=assessment,
    )


def local_assessment_payload(
    profile: str, segments: list[TranscriptSegment]
) -> dict[str, list[str]] | None:
    if profile not in ASSESSMENT_PROFILES:
        return None
    latest = segments[-1].text.strip() if segments else ""
    hypothesis = (
        f"La déclaration « {_excerpt(latest)} » doit être confirmée."
        if latest
        else "Aucun élément du transcript n’est encore disponible."
    )
    return {
        "facts": ["Aucun fait établi n’a été vérifié à partir des sources disponibles."],
        "requirements": ["Aucune exigence réglementaire n’a été vérifiée ; consulter la référence applicable."],
        "hypotheses": [hypothesis],
        "recommendations": ["Faites valider les points à confirmer par un responsable QHSE ou ferroviaire."],
    }


def local_assessment_sections(meeting: Meeting, segments: list[TranscriptSegment]) -> str:
    payload = local_assessment_payload(meeting.coaching_profile, segments)
    if payload is None:
        return ""
    return "\n".join(
        part
        for key, heading in ASSESSMENT_SECTIONS
        for part in (f"### {heading}", *payload[key])
    )


def ensure_assessment_sections(content: str, profile: str) -> str:
    if profile not in ASSESSMENT_PROFILES:
        return content
    missing = [
        (key, heading)
        for key, heading in ASSESSMENT_SECTIONS
        if re.search(rf"^#{{1,6}}\s+{re.escape(heading)}\s*$", content, re.IGNORECASE | re.MULTILINE) is None
    ]
    if not missing:
        return content
    defaults = {
        "facts": "Aucun fait établi n’a été vérifié à partir des sources disponibles.",
        "requirements": "Aucune exigence réglementaire n’a été vérifiée ; consulter la référence applicable.",
        "hypotheses": "Les déclarations du transcript restent des hypothèses à confirmer.",
        "recommendations": "Faites valider les points à confirmer par un responsable QHSE ou ferroviaire.",
    }
    suffix = "\n\n".join(f"### {heading}\n{defaults[key]}" for key, heading in missing)
    return content.rstrip() + "\n\n" + suffix


def generate_suggestion(
    segments: list[TranscriptSegment], profile: str = "general"
) -> CoachingSuggestion | None:
    recent = segments[-8:]
    if len(recent) < 3:
        return None
    latest = recent[-1].text
    if _potential_contradiction(recent):
        return CoachingSuggestion(
            "contradiction",
            "Contradiction potentielle détectée entre deux prises de parole. Reformulez les points exacts en désaccord. "
            + _guidance(profile, "argument"),
        )
    if _OBJECTION.search(latest):
        return CoachingSuggestion(
            "objection",
            f"Objection repérée dans « {_excerpt(latest)} ». Reconnaissez le point de désaccord, puis proposez une condition ou une solution. "
            + _guidance(profile, "objection"),
        )
    longest = max(recent, key=lambda segment: len(segment.text))
    if len(longest.text) >= 600:
        return CoachingSuggestion(
            "speaking",
            "Un long monologue est en cours. Proposez une pause ou une question au groupe. "
            + _guidance(profile, "speaking"),
        )
    speakers = Counter(segment.speaker_id or "unknown" for segment in recent)
    if len(speakers) > 1:
        _, dominant_count = speakers.most_common(1)[0]
        if dominant_count / len(recent) >= 0.8:
            return CoachingSuggestion(
                "speaking",
                "La prise de parole est très concentrée. Invitez un autre participant à réagir. "
                + _guidance(profile, "speaking"),
            )
    if _QUESTION.search(latest):
        return CoachingSuggestion(
            "response",
            f"Réponse possible à partir de « {_excerpt(latest)} » : « Je vais vérifier ce point et vous proposer une réponse concrète. » "
            + _guidance(profile, "response"),
        )
    if any(_ACTION.search(segment.text) for segment in recent):
        return CoachingSuggestion(
            "action",
            "Un point d’action semble apparaître. Confirmez le responsable et l’échéance. "
            + _guidance(profile, "action"),
        )
    if _ARGUMENT.search(latest):
        return CoachingSuggestion(
            "argument",
            f"Argument possible à partir de « {_excerpt(latest)} » : appuyez-vous sur un fait, une règle ou un résultat mesurable. "
            + _guidance(profile, "argument"),
        )
    return None


def proactive_coaching(segments: list[TranscriptSegment]) -> str | None:
    suggestion = generate_suggestion(segments)
    return suggestion.text if suggestion is not None else None


def local_chat_response(
    meeting: Meeting,
    question: str,
    segments: list[TranscriptSegment],
    context: str = "",
) -> str:
    suggestion = generate_suggestion(segments, meeting.coaching_profile)
    latest = segments[-1].text if segments else meeting.transcript[-300:]
    parts = [f"Coach local (règles), profil {meeting.coaching_profile}."]
    if latest:
        parts.append(f"Dernier élément du transcript : « {latest} ».")
    if context:
        parts.append(f"Contexte supplémentaire : {context[-800:]}")
    if suggestion is not None:
        parts.append(suggestion.text)
    elif _QUESTION.search(question):
        parts.append("Formulez une réponse courte à partir du dernier échange, puis vérifiez les faits.")
    else:
        parts.append("Le transcript ne permet pas encore de suggestion fiable.")
    assessment = local_assessment_sections(meeting, segments)
    if assessment:
        parts.append(assessment)
    return "\n".join(parts)


def local_report_payload(meeting: Meeting, segments: list[TranscriptSegment]) -> str:
    actions = [segment.text.strip() for segment in segments if _ACTION.search(segment.text)]
    if not actions:
        actions = ["Relire le transcript et confirmer les décisions et responsables."]
    summary = (
        f"Compte rendu local (règles), profil {meeting.coaching_profile}.\n\n"
        + (meeting.transcript[-2000:] or "Aucun transcript disponible.")
    )
    assessment = local_assessment_sections(meeting, segments)
    if assessment:
        summary += "\n\n" + assessment
    return json.dumps({"summary": summary, "action_items": actions}, ensure_ascii=False)
