import asyncio
import importlib
import json
import struct
import sys
from types import SimpleNamespace
from uuid import uuid4

import pytest
from api.local_transcription import (
    FasterWhisperTranscriber,
    LocalTranscriptionError,
    LocalTranscriptSegment,
    LocalTranscriptionResult,
)
from api.runtime_settings import RuntimeSettings


def _settings() -> RuntimeSettings:
    return RuntimeSettings(
        demo_mode=False,
        providers=[],
        transcription_provider="faster-whisper",
        faster_whisper_model="base",
        faster_whisper_device="cpu",
        faster_whisper_compute_type="int8",
        faster_whisper_model_dir="",
    )


def test_faster_whisper_transcribes_french_pcm_with_offsets() -> None:
    calls: list[dict[str, object]] = []

    class Model:
        def transcribe(self, samples: list[float], **options: object) -> tuple[list[object], object]:
            calls.append({"samples": samples, "options": options})
            return [
                SimpleNamespace(text=" Bonjour ", start=0.25, end=1.5),
                SimpleNamespace(text="", start=1.5, end=2),
            ], object()

    pcm = struct.pack("<hhh", 0, 16384, -16384)
    result = FasterWhisperTranscriber(_settings(), model=Model()).transcribe(pcm, offset_s=4)

    assert [segment.text for segment in result.segments] == ["Bonjour"]
    assert result.segments[0].start_s == pytest.approx(4.25)
    assert result.segments[0].end_s == pytest.approx(5.5)
    assert result.latency_ms >= 0
    assert calls[0]["options"] == {"language": "fr", "beam_size": 1, "vad_filter": True}
    assert calls[0]["samples"] == [0.0, 0.5, -0.5]


def test_faster_whisper_loads_cpu_int8_model_with_local_cache(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class Model:
        def __init__(self, name: str, **options: object) -> None:
            captured["name"] = name
            captured["options"] = options

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=Model))
    settings = RuntimeSettings(
        demo_mode=False,
        providers=[],
        transcription_provider="faster-whisper",
        faster_whisper_model="small",
        faster_whisper_device="cpu",
        faster_whisper_compute_type="int8",
        faster_whisper_model_dir="/tmp/whisper-models",
    )

    transcriber = FasterWhisperTranscriber(settings)
    transcriber._load_model()

    assert captured == {
        "name": "small",
        "options": {"device": "cpu", "compute_type": "int8", "download_root": "/tmp/whisper-models"},
    }


def test_faster_whisper_rejects_invalid_pcm() -> None:
    with pytest.raises(LocalTranscriptionError, match="PCM"):
        FasterWhisperTranscriber(_settings(), model=object()).transcribe(b"x")


@pytest.mark.asyncio
async def test_local_websocket_flushes_pcm_and_reports_zero_api_cost(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transcription = importlib.import_module(
        "api.routers.api.v1.meetings.[meeting_id].transcription"
    )

    class FakeTranscriber:
        def __init__(self, settings: RuntimeSettings) -> None:
            self.settings = settings

        def transcribe(self, pcm: bytes, offset_s: float) -> LocalTranscriptionResult:
            return LocalTranscriptionResult(
                segments=[LocalTranscriptSegment("Bonjour", offset_s, offset_s + 1)],
                latency_ms=12.0,
            )

    class FakeWebSocket:
        def __init__(self) -> None:
            self.messages = [
                {"type": "websocket.receive", "bytes": struct.pack("<h", 0)},
                {"type": "websocket.receive", "text": json.dumps({"type": "end"})},
            ]
            self.sent: list[dict[str, object]] = []

        async def receive(self) -> dict[str, object]:
            return self.messages.pop(0)

        async def send_json(self, payload: dict[str, object]) -> None:
            self.sent.append(payload)

        async def close(self, code: int = 1000) -> None:
            return None

    async def add_segment(*args: object, **kwargs: object) -> bool:
        return True

    async def set_transcript(*args: object, **kwargs: object) -> object:
        return object()

    monkeypatch.setattr(transcription, "FasterWhisperTranscriber", FakeTranscriber)
    monkeypatch.setattr(transcription, "add_transcript_segment", add_segment)
    monkeypatch.setattr(transcription, "set_meeting_transcript", set_transcript)
    socket = FakeWebSocket()

    await transcription._transcribe_with_faster_whisper(
        socket, uuid4(), "user-a", "general", _settings(), asyncio.Lock()
    )

    assert [event["type"] for event in socket.sent] == ["transcript", "done"]
    assert socket.sent[0]["provider"] == "faster-whisper"
    assert socket.sent[0]["cost_amount"] == 0.0
    assert socket.sent[-1]["text"] == "Bonjour"
