import json
from uuid import uuid4

from api._meetings import parse_assessment_markdown
from api.coaching import (
    COACHING_PROFILES,
    ensure_assessment_sections,
    generate_suggestion,
    local_report_payload,
    proactive_coaching,
)
from db.models.meeting import Meeting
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

    suggestion = proactive_coaching(segments)
    assert suggestion is not None
    assert suggestion.startswith("La prise de parole est très concentrée.")


def test_proactive_coaching_detects_an_action_point() -> None:
    segments = [
        _segment("Nous devons définir une action", "a", 0),
        _segment("Je note", "b", 1),
        _segment("D’accord", "c", 2),
    ]

    suggestion = proactive_coaching(segments)
    assert suggestion is not None
    assert suggestion.startswith("Un point d’action semble apparaître.")


def test_proactive_coaching_detects_a_long_monologue() -> None:
    segments = [
        _segment("x" * 600, "a", 0),
        _segment("Suite", "a", 1),
        _segment("Encore", "a", 2),
    ]

    suggestion = proactive_coaching(segments)
    assert suggestion is not None
    assert suggestion.startswith("Un long monologue est en cours.")


def test_contradiction_and_objection_are_distinct_signals() -> None:
    contradiction = generate_suggestion(
        [
            _segment("Nous sommes d’accord sur le planning", "a", 0),
            _segment("Je note", "b", 1),
            _segment("Je ne suis pas d’accord sur le planning", "c", 2),
        ],
        "negotiation",
    )
    assert contradiction is not None
    assert contradiction.kind == "contradiction"
    assert "intérêt commun" in contradiction.text

    objection = generate_suggestion(
        [
            _segment("Je note", "a", 0),
            _segment("Je réfléchis", "b", 1),
            _segment("Mais ce risque est trop élevé", "c", 2),
        ]
    )
    assert objection is not None
    assert objection.kind == "objection"


def test_response_suggestion_uses_the_selected_profile() -> None:
    suggestion = generate_suggestion(
        [
            _segment("Je note", "a", 0),
            _segment("Je réfléchis", "b", 1),
            _segment("Pouvez-vous clarifier le planning ?", "c", 2),
        ],
        "qhse",
    )

    assert suggestion is not None
    assert suggestion.kind == "response"
    assert "QHSE" in suggestion.text


def test_all_requested_profiles_are_available() -> None:
    assert set(COACHING_PROFILES) == {
        "general",
        "qhse",
        "rail",
        "management",
        "negotiation",
        "interview",
        "training",
    }


def test_local_report_uses_transcript_and_action_segments() -> None:
    meeting = Meeting(
        owner_id="user-a",
        title="Réunion",
        coaching_profile="rail",
        transcript="Nous devons définir une action pour la sécurité.",
    )
    payload = json.loads(local_report_payload(meeting, [_segment("Définir une action", "a", 0)]))

    assert payload["summary"].startswith("Compte rendu local (règles), profil rail.")
    assert payload["action_items"] == ["Définir une action"]


def test_qhse_and_rail_outputs_have_four_distinct_sections() -> None:
    for profile in ("qhse", "rail"):
        content = ensure_assessment_sections("Prévoir une vérification.", profile)

        for heading in ("Faits établis", "Exigences réglementaires", "Hypothèses", "Recommandations"):
            assert f"### {heading}" in content
        assessment = parse_assessment_markdown(content, profile)
        assert assessment is not None
        assert assessment.requirements
        assert "invent" not in assessment.requirements[0].casefold()


def test_general_profile_does_not_get_regulatory_sections() -> None:
    assert ensure_assessment_sections("Réponse simple.", "general") == "Réponse simple."
    assert parse_assessment_markdown("Réponse simple.", "general") is None


def test_local_qhse_report_does_not_invent_a_regulatory_requirement() -> None:
    meeting = Meeting(owner_id="user-a", title="QHSE", coaching_profile="qhse", transcript="Risque à analyser")

    payload = json.loads(local_report_payload(meeting, [_segment("Risque à analyser", "a", 0)]))

    assert "### Faits établis" in payload["summary"]
    assert "Aucune exigence réglementaire n’a été vérifiée" in payload["summary"]
    assert "### Hypothèses" in payload["summary"]
    assert "### Recommandations" in payload["summary"]
