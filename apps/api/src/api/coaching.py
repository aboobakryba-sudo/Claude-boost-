import re
from collections import Counter

from db.models.transcript_segment import TranscriptSegment


_ACTION = re.compile(r"\b(?:action|todo|à faire)\b", re.IGNORECASE)


def proactive_coaching(segments: list[TranscriptSegment]) -> str | None:
    recent = segments[-8:]
    if len(recent) < 3:
        return None
    longest = max(recent, key=lambda segment: len(segment.text))
    if len(longest.text) >= 600:
        return "Un long monologue est en cours. Propose une pause ou une question au groupe."
    speakers = Counter(segment.speaker_id or "unknown" for segment in recent)
    if len(speakers) > 1:
        _, dominant_count = speakers.most_common(1)[0]
        if dominant_count / len(recent) >= 0.8:
            return "La prise de parole est très concentrée. Invite un autre participant à réagir."
    if any(_ACTION.search(segment.text) for segment in recent):
        return "Un point d’action semble apparaître. Confirme le responsable et l’échéance."
    return None
