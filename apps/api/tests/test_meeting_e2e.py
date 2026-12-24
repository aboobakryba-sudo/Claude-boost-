import importlib
import json
from uuid import UUID, uuid4

import pytest
from api._meetings import ChatMessageResponse, MeetingResponse
from api.auth import UserPrincipal, get_current_user
from api.coaching import CoachingSuggestion, generate_suggestion
from api.llm import CoachResult
from api.runtime_settings import RuntimeSettings, environment_settings
from db.models.chat_message import ChatMessage
from db.models.meeting import Meeting
from db.models.transcript_segment import TranscriptSegment
from fastapi.testclient import TestClient
from starlette.requests import HTTPConnection
from starlette.websockets import WebSocketDisconnect

from conftest import build_app


class _Store:
    def __init__(self) -> None:
        self.meetings: dict[UUID, Meeting] = {}
        self.segments: dict[UUID, list[TranscriptSegment]] = {}
        self.messages: dict[UUID, list[ChatMessage]] = {}

    def _meeting(self, meeting_id: UUID, owner_id: str) -> Meeting | None:
        meeting = self.meetings.get(meeting_id)
        return meeting if meeting is not None and meeting.owner_id == owner_id else None

    async def create(
        self,
        title: str,
        owner_id: str,
        *,
        coaching_profile: str = "general",
        consent_given: bool = False,
    ) -> Meeting:
        meeting = Meeting(
            title=title,
            owner_id=owner_id,
            coaching_profile=coaching_profile,
            recording_consent=consent_given,
        )
        self.meetings[meeting.id] = meeting
        self.segments[meeting.id] = []
        self.messages[meeting.id] = []
        return meeting

    async def list_for_owner(self, owner_id: str) -> list[Meeting]:
        return [meeting for meeting in self.meetings.values() if meeting.owner_id == owner_id]

    async def recent_for_owner(self, owner_id: str, *, limit: int = 4) -> list[Meeting]:
        return await self.list_for_owner(owner_id)

    async def get(self, meeting_id: UUID, owner_id: str) -> Meeting | None:
        return self._meeting(meeting_id, owner_id)

    async def response(self, meeting: Meeting, owner_id: str) -> MeetingResponse:
        if meeting.owner_id != owner_id:
            raise PermissionError("Meeting owner mismatch")
        return MeetingResponse(
            id=meeting.id,
            title=meeting.title,
            coaching_profile=meeting.coaching_profile,
            recording_consent=meeting.recording_consent,
            status=meeting.status,
            transcript=meeting.transcript,
            summary=meeting.summary,
            action_items=meeting.action_items,
            audio_available=meeting.audio_data is not None,
            messages=[
                ChatMessageResponse(
                    id=message.id,
                    role=message.role,
                    content=message.content,
                    created_at=message.created_at,
                )
                for message in self.messages[meeting.id]
            ],
            created_at=meeting.created_at,
            ended_at=meeting.ended_at,
        )

    async def save_audio(self, meeting_id: UUID, owner_id: str, data: bytes, content_type: str) -> Meeting | None:
        meeting = self._meeting(meeting_id, owner_id)
        if meeting is None:
            return None
        meeting.audio_data = data
        meeting.audio_content_type = content_type
        return meeting

    async def add_segment(
        self,
        meeting_id: UUID,
        owner_id: str,
        *,
        speaker_id: str | None,
        text: str,
        start_s: float,
        end_s: float,
        position: int,
    ) -> bool:
        if self._meeting(meeting_id, owner_id) is None:
            return False
        self.segments[meeting_id].append(
            TranscriptSegment(
                meeting_id=meeting_id,
                speaker_id=speaker_id,
                text=text,
                start_s=start_s,
                end_s=end_s,
                position=position,
            )
        )
        return True

    async def set_transcript(self, meeting_id: UUID, owner_id: str, transcript: str) -> Meeting | None:
        meeting = self._meeting(meeting_id, owner_id)
        if meeting is not None:
            meeting.transcript = transcript
        return meeting

    async def list_segments(self, meeting_id: UUID, owner_id: str, *, limit: int = 8) -> list[TranscriptSegment]:
        if self._meeting(meeting_id, owner_id) is None:
            return []
        return self.segments[meeting_id][-limit:]

    async def add_chat(self, meeting_id: UUID, owner_id: str, role: str, content: str) -> ChatMessage | None:
        if self._meeting(meeting_id, owner_id) is None:
            return None
        message = ChatMessage(meeting_id=meeting_id, role=role, content=content)
        self.messages[meeting_id].append(message)
        return message

    async def delete(self, meeting_id: UUID, owner_id: str) -> bool:
        if self._meeting(meeting_id, owner_id) is None:
            return False
        del self.meetings[meeting_id]
        del self.segments[meeting_id]
        del self.messages[meeting_id]
        return True

    async def finalize(
        self, meeting_id: UUID, owner_id: str, *, summary: str, action_items: list[str]
    ) -> Meeting | None:
        meeting = self._meeting(meeting_id, owner_id)
        if meeting is not None:
            meeting.status = "ended"
            meeting.summary = summary
            meeting.action_items = action_items
        return meeting


class _Upstream:
    def __init__(self, events: list[dict[str, object]]) -> None:
        self._events = iter(events)
        self.sent: list[dict[str, object]] = []

    async def __aenter__(self) -> "_Upstream":
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def recv(self) -> str:
        return json.dumps({"type": "ready"})

    async def send(self, raw: str) -> None:
        self.sent.append(json.loads(raw))

    def __aiter__(self) -> "_Upstream":
        return self

    async def __anext__(self) -> str:
        try:
            event = next(self._events)
        except StopIteration as error:
            raise StopAsyncIteration from error
        return json.dumps(event)


def _test_user(connection: HTTPConnection) -> UserPrincipal:
    return UserPrincipal(id=connection.headers.get("x-test-user", "user-a"))


async def _no_documents() -> list[object]:
    return []


async def _agent(prompt: str, **kwargs: object) -> str:
    if "rapporteur" in prompt:
        return json.dumps({"summary": "Compte rendu synthétique", "action_items": ["Envoyer le compte rendu"]})
    return "Réponse du coach synthétique"


async def _chat_agent_result(prompt: str, **kwargs: object) -> CoachResult:
    return CoachResult(content="Réponse du coach synthétique", provider="synthetic")


async def _runtime_settings() -> RuntimeSettings:
    return environment_settings()


async def _local_live_suggestion(
    segments: list[TranscriptSegment], profile: str
) -> CoachingSuggestion | None:
    return generate_suggestion(segments, profile)


def test_synthetic_meeting_contract(monkeypatch: pytest.MonkeyPatch) -> None:
    app = build_app()
    store = _Store()
    collection = importlib.import_module("api.routers.api.v1.meetings.route")
    detail = importlib.import_module("api.routers.api.v1.meetings.[meeting_id].route")
    audio = importlib.import_module("api.routers.api.v1.meetings.[meeting_id].audio")
    chat = importlib.import_module("api.routers.api.v1.meetings.[meeting_id].chat")
    end = importlib.import_module("api.routers.api.v1.meetings.[meeting_id].end")
    transcription = importlib.import_module("api.routers.api.v1.meetings.[meeting_id].transcription")

    for module in (collection, detail, audio, chat, end, transcription):
        if hasattr(module, "get_meeting_record"):
            monkeypatch.setattr(module, "get_meeting_record", store.get)
        if hasattr(module, "meeting_to_response"):
            monkeypatch.setattr(module, "meeting_to_response", store.response)
    monkeypatch.setattr(collection, "create_meeting_record", store.create)
    monkeypatch.setattr(collection, "list_meeting_records", store.list_for_owner)
    monkeypatch.setattr(audio, "save_meeting_audio", store.save_audio)
    monkeypatch.setattr(detail, "delete_meeting_record", store.delete)
    monkeypatch.setattr(chat, "add_chat_record", store.add_chat)
    monkeypatch.setattr(chat, "list_recent_meeting_records", store.recent_for_owner)
    monkeypatch.setattr(chat, "list_transcript_segments", store.list_segments)
    monkeypatch.setattr(chat, "search_document_records", lambda *args, **kwargs: _no_documents())
    monkeypatch.setattr(chat, "run_coach_agent_result", _chat_agent_result)
    monkeypatch.setattr(end, "add_chat_record", store.add_chat, raising=False)
    monkeypatch.setattr(end, "finalize_meeting_record", store.finalize)
    monkeypatch.setattr(end, "list_transcript_segments", store.list_segments)
    monkeypatch.setattr(end, "run_coach_agent", _agent)
    monkeypatch.setattr(transcription, "add_chat_record", store.add_chat)
    monkeypatch.setattr(transcription, "add_transcript_segment", store.add_segment)
    monkeypatch.setattr(transcription, "set_meeting_transcript", store.set_transcript)
    monkeypatch.setattr(transcription, "list_transcript_segments", store.list_segments)
    monkeypatch.setattr(transcription, "generate_live_suggestion", _local_live_suggestion)
    monkeypatch.setattr(transcription.mistral_env, "mistral_api_key", "test-key")
    monkeypatch.setattr(transcription, "get_runtime_settings", _runtime_settings)

    upstream = _Upstream(
        [
            {"type": "transcription.segment", "text": "Nous devons définir une action", "speaker_id": "a"},
            {"type": "transcription.segment", "text": "Je note", "speaker_id": "b"},
            {"type": "transcription.segment", "text": "D’accord", "speaker_id": "c"},
            {"type": "transcription.done", "text": "Transcription synthetic terminée"},
        ]
    )
    monkeypatch.setattr(transcription, "connect", lambda *args, **kwargs: upstream)
    app.dependency_overrides[get_current_user] = _test_user

    with TestClient(app) as client:
        created = client.post(
            "/api/v1/meetings",
            json={"title": "Réunion synthétique", "coaching_profile": "management", "consent_given": True},
        )
        assert created.status_code == 201
        meeting_id = created.json()["id"]
        owner = {"x-test-user": "user-a"}
        other = {"x-test-user": "user-b"}

        uploaded = client.post(
            f"/api/v1/meetings/{meeting_id}/audio",
            content=b"synthetic-audio",
            headers={**owner, "content-type": "audio/webm"},
        )
        assert uploaded.status_code == 200
        assert uploaded.json()["audio_available"] is True

        with client.websocket_connect(
            f"/api/v1/meetings/{meeting_id}/transcription", headers=owner
        ) as socket:
            socket.send_bytes(b"synthetic-pcm")
            events = [socket.receive_json() for _ in range(5)]

        assert [event["type"] for event in events] == [
            "transcript",
            "transcript",
            "transcript",
            "coach",
            "done",
        ]
        assert events[3]["kind"] == "action"
        assert events[3]["source"] == "local_rules"
        assert events[3]["fallback"] is True
        assert events[3]["message"].startswith("Un point d’action semble apparaître.")
        assert created.json()["coaching_profile"] == "management"
        assert created.json()["recording_consent"] is True
        assert events[-1]["text"] == "Transcription synthetic terminée"

        answered = client.post(
            f"/api/v1/meetings/{meeting_id}/chat",
            json={"message": "Quel est le prochain pas ?"},
            headers=owner,
        )
        assert answered.status_code == 200
        assert answered.json()["content"] == "Réponse du coach synthétique"

        ended = client.post(f"/api/v1/meetings/{meeting_id}/end", headers=owner)
        assert ended.status_code == 200
        assert ended.json()["summary"] == "Compte rendu synthétique"
        assert ended.json()["action_items"] == ["Envoyer le compte rendu"]
        assert ended.json()["status"] == "ended"

        assert client.get("/api/v1/meetings", headers=other).json() == []
        assert client.get(f"/api/v1/meetings/{meeting_id}", headers=other).status_code == 404
        assert client.get(f"/api/v1/meetings/{meeting_id}/audio", headers=other).status_code == 404
        assert client.post(f"/api/v1/meetings/{meeting_id}/audio", content=b"no", headers=other).status_code == 404
        assert client.post(
            f"/api/v1/meetings/{meeting_id}/chat", json={"message": "non"}, headers=other
        ).status_code == 404
        assert client.post(f"/api/v1/meetings/{meeting_id}/end", headers=other).status_code == 404

        with pytest.raises(WebSocketDisconnect) as disconnected:
            with client.websocket_connect(
                f"/api/v1/meetings/{meeting_id}/transcription", headers=other
            ):
                pass
        assert disconnected.value.code == 4404

        unconsented = client.post("/api/v1/meetings", json={"title": "Sans consentement"})
        unconsented_id = unconsented.json()["id"]
        with pytest.raises(WebSocketDisconnect) as refused:
            with client.websocket_connect(
                f"/api/v1/meetings/{unconsented_id}/transcription", headers=owner
            ):
                pass
        assert refused.value.code == 4403

        assert client.delete(f"/api/v1/meetings/{meeting_id}", headers=other).status_code == 404
        assert client.delete(f"/api/v1/meetings/{meeting_id}", headers=owner).status_code == 204
        assert client.get(f"/api/v1/meetings/{meeting_id}", headers=owner).status_code == 404


def test_meeting_routes_reject_anonymous_http_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    from api import auth

    monkeypatch.setattr(auth, "caller_credentials", lambda: None)
    with TestClient(build_app()) as client:
        meeting_id = uuid4()
        assert client.get("/api/v1/meetings").status_code == 401
        assert client.post("/api/v1/meetings", json={"title": "Refused"}).status_code == 401
        assert client.get(f"/api/v1/meetings/{meeting_id}").status_code == 401
        assert client.get(f"/api/v1/meetings/{meeting_id}/audio").status_code == 401
        assert client.post(f"/api/v1/meetings/{meeting_id}/audio", content=b"refused").status_code == 401
        assert client.post(
            f"/api/v1/meetings/{meeting_id}/chat", json={"message": "refused"}
        ).status_code == 401
        assert client.post(f"/api/v1/meetings/{meeting_id}/end").status_code == 401


def test_websocket_rejects_an_anonymous_caller(monkeypatch: pytest.MonkeyPatch) -> None:
    from api import auth

    monkeypatch.setattr(auth, "caller_credentials", lambda: None)
    with TestClient(build_app()) as client:
        with pytest.raises(WebSocketDisconnect) as disconnected:
            with client.websocket_connect(f"/api/v1/meetings/{uuid4()}/transcription"):
                pass
        assert disconnected.value.code == 4401
