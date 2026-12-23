from fastapi.routing import iter_route_contexts

from api._meetings import parse_coach_summary
from api.main import app


def test_meeting_routes_are_registered() -> None:
    paths = {context.path for context in iter_route_contexts(app.routes)}
    assert "/api/v1/meetings" in paths
    assert "/api/v1/meetings/{meeting_id}" in paths
    assert "/api/v1/meetings/{meeting_id}/transcription" in paths
    assert "/api/v1/meetings/{meeting_id}/audio" in paths


def test_parse_coach_summary_reads_json() -> None:
    summary, actions = parse_coach_summary('{"summary": "## Compte rendu", "action_items": ["Envoyer le compte rendu"]}')
    assert summary == "## Compte rendu"
    assert actions == ["Envoyer le compte rendu"]


def test_parse_coach_summary_reads_fenced_json() -> None:
    summary, actions = parse_coach_summary('```json\n{"summary": "Résumé", "action_items": ["Action"]}\n```')
    assert summary == "Résumé"
    assert actions == ["Action"]


def test_parse_coach_summary_falls_back_to_text() -> None:
    summary, actions = parse_coach_summary("Compte rendu en texte libre")
    assert summary == "Compte rendu en texte libre"
    assert actions == []
