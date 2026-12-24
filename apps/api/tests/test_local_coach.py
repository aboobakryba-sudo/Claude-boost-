from uuid import uuid4

import pytest
from api import _meetings
from api.coaching import local_chat_response
from db.models.meeting import Meeting
from db.models.transcript_segment import TranscriptSegment


@pytest.mark.asyncio
async def test_local_fallback_does_not_require_a_paid_api(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(_meetings, "mistral_credential_configured", lambda: False)
    monkeypatch.setattr(_meetings, "caller_credentials_installed", lambda: False)

    assert await _meetings.run_coach_agent("prompt", fallback=lambda: "réponse locale") == "réponse locale"


def test_local_chat_uses_previous_meeting_and_document_context() -> None:
    meeting = Meeting(owner_id="user-a", title="Courante", transcript="Dernier échange")
    segment = TranscriptSegment(
        meeting_id=uuid4(), speaker_id="a", text="Point courant", start_s=0, end_s=1, position=1
    )

    response = local_chat_response(meeting, "Que faire ?", [segment], "Réunion précédente et document QHSE")

    assert "Point courant" in response
    assert "Contexte supplémentaire" in response
    assert "document QHSE" in response
