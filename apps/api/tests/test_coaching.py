from uuid import uuid4

from api.coaching import proactive_coaching
from db.models.transcript_segment import TranscriptSegment


def _segment(text: str, speaker: str, position: int) -> TranscriptSegment:
    return TranscriptSegment(
        meeting_id=uuid4(),
        speaker_id=speaker,
        text=text,
        start_s=float(position),
        end_s=float(position + 1),
        position=position,
    )


def test_proactive_coaching_waits_for_enough_segments() -> None:
    assert proactive_coaching([_segment("Bonjour", "a", 0), _segment("Salut", "b", 1)]) is None


def test_proactive_coaching_detects_a_dominant_speaker() -> None:
    segments = [
        _segment("Jecontinue", "a", 0),
        _segment("Encore moi", "a", 1),
        _segment("Toujours moi", "a", 2),
        _segment("Et moi", "a", 3),
        _segment("Réponse brève", "b", 4),
    ]

    assert proactive_coaching(segments) == "La prise de parole est très concentrée. Invite un autre participant à réagir."


def test_proactive_coaching_detects_an_action_point() -> None:
    segments = [
        _segment("Nous devons définir une action", "a", 0),
        _segment("Je note", "b", 1),
        _segment("D’accord", "c", 2),
    ]

    assert proactive_coaching(segments) == "Un point d’action semble apparaître. Confirme le responsable et l’échéance."


def test_proactive_coaching_detects_a_long_monologue() -> None:
    segments = [
        _segment("x" * 600, "a", 0),
        _segment("Suite", "a", 1),
        _segment("Encore", "a", 2),
    ]

    assert proactive_coaching(segments) == "Un long monologue est en cours. Propose une pause ou une question au groupe."
