import asyncio
import base64
import json
from contextlib import suppress
from uuid import UUID

from env.mistral import env as mistral_env
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from websockets.asyncio.client import connect

from api._meetings import (
    add_chat_record,
    add_transcript_segment,
    generate_live_suggestion,
    get_meeting_record,
    list_transcript_segments,
    set_meeting_transcript,
)
from api.auth import CurrentUser
from api.local_transcription import FasterWhisperTranscriber, LocalTranscriptionError
from api.runtime_settings import RuntimeSettings, get_runtime_settings

router = APIRouter()

REALTIME_URL = "wss://api.mistral.ai/v1/audio/transcriptions/realtime?model=voxtral-mini-transcribe-realtime-3"


async def _send_json(websocket: WebSocket, lock: asyncio.Lock, payload: dict[str, object]) -> None:
    async with lock:
        await websocket.send_json(payload)


async def _send_proactive_hint(
    websocket: WebSocket,
    meeting_id: UUID,
    owner_id: str,
    profile: str,
    previous: str | None,
    send_lock: asyncio.Lock,
) -> str | None:
    segments = await list_transcript_segments(meeting_id, owner_id)
    suggestion = await generate_live_suggestion(segments, profile)
    if suggestion is None or suggestion.text == previous:
        return previous
    saved = await add_chat_record(meeting_id, owner_id, "coach", suggestion.text)
    if saved is None:
        return previous
    await _send_json(
        websocket,
        send_lock,
        {
            "type": "coach",
            "kind": suggestion.kind,
            "text": suggestion.text,
            "message": suggestion.text,
            "source": suggestion.source,
            "fallback": suggestion.fallback,
            "assessment": suggestion.assessment,
            "latency_ms": suggestion.latency_ms,
            "cost_amount": suggestion.cost_amount,
            "cost_currency": suggestion.cost_currency,
            "cost_note": suggestion.cost_note,
            "upstream_provider": suggestion.upstream_provider,
        },
    )
    return suggestion.text


async def _transcribe_with_faster_whisper(
    websocket: WebSocket,
    meeting_id: UUID,
    owner_id: str,
    profile: str,
    settings: RuntimeSettings,
    send_lock: asyncio.Lock,
) -> None:
    transcriber = FasterWhisperTranscriber(settings)
    buffer = bytearray()
    live_transcript = ""
    position = 0
    offset_s = 0.0

    async def flush(final: bool) -> None:
        nonlocal live_transcript, position, offset_s
        if not buffer or (not final and len(buffer) < 64000):
            if final:
                await _send_json(
                    websocket,
                    send_lock,
                    {
                        "type": "done",
                        "text": live_transcript,
                        "provider": "faster-whisper",
                        "latency_ms": None,
                        "cost_amount": 0.0,
                        "cost_currency": "USD",
                        "cost_note": "transcription locale, aucun appel API",
                    },
                )
            return
        pcm = bytes(buffer)
        buffer.clear()
        chunk_offset = offset_s
        offset_s += len(pcm) / 2 / 16000
        try:
            result = await asyncio.to_thread(transcriber.transcribe, pcm, chunk_offset)
        except LocalTranscriptionError as error:
            await _send_json(
                websocket,
                send_lock,
                {"type": "error", "message": str(error)},
            )
            return
        for segment in result.segments:
            position += 1
            live_transcript = f"{live_transcript} {segment.text}".strip()
            added = await add_transcript_segment(
                meeting_id,
                owner_id,
                speaker_id=None,
                text=segment.text,
                start_s=segment.start_s,
                end_s=segment.end_s,
                position=position,
            )
            if not added:
                await websocket.close(code=4404)
                return
            updated = await set_meeting_transcript(meeting_id, owner_id, live_transcript)
            if updated is None:
                await websocket.close(code=4404)
                return
            await _send_json(
                websocket,
                send_lock,
                {
                    "type": "transcript",
                    "text": live_transcript,
                    "speaker_id": None,
                    "provider": "faster-whisper",
                    "latency_ms": result.latency_ms,
                    "cost_amount": 0.0,
                    "cost_currency": "USD",
                    "cost_note": "transcription locale, aucun appel API",
                },
            )
            if position % 3 == 0:
                await _send_proactive_hint(
                    websocket, meeting_id, owner_id, profile, None, send_lock
                )
        if final:
            await _send_json(
                websocket,
                send_lock,
                {
                    "type": "done",
                    "text": live_transcript,
                    "provider": "faster-whisper",
                    "latency_ms": result.latency_ms,
                    "cost_amount": 0.0,
                    "cost_currency": "USD",
                    "cost_note": "transcription locale, aucun appel API",
                },
            )

    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                return
            chunk = message.get("bytes")
            if chunk:
                buffer.extend(chunk)
                await flush(False)
                continue
            raw = message.get("text")
            if not raw:
                continue
            try:
                event = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if event.get("type") == "end":
                await flush(True)
                return
    except WebSocketDisconnect:
        return
    except Exception:
        with suppress(Exception):
            await _send_json(
                websocket,
                send_lock,
                {"type": "error", "message": "La transcription locale a échoué"},
            )
    finally:
        with suppress(Exception):
            await websocket.close()


@router.websocket("")
async def transcribe_meeting(websocket: WebSocket, meeting_id: UUID, user: CurrentUser) -> None:
    meeting = await get_meeting_record(meeting_id, user.id)
    if meeting is None:
        await websocket.close(code=4404)
        return
    if not meeting.recording_consent:
        await websocket.close(code=4403)
        return
    await websocket.accept()
    settings = await get_runtime_settings()
    send_lock = asyncio.Lock()
    if settings.transcription_provider == "faster-whisper":
        await _transcribe_with_faster_whisper(
            websocket,
            meeting_id,
            user.id,
            meeting.coaching_profile,
            settings,
            send_lock,
        )
        return
    api_key = mistral_env.mistral_api_key
    if not api_key:
        await websocket.send_json({"type": "error", "message": "Transcription unavailable"})
        await websocket.close(code=4503)
        return

    live_transcript = ""
    position = 0
    hint_queue: asyncio.Queue[int | None] = asyncio.Queue()

    async def hint_worker() -> None:
        previous: str | None = None
        while True:
            item = await hint_queue.get()
            if item is None:
                return
            try:
                previous = await _send_proactive_hint(
                    websocket,
                    meeting_id,
                    user.id,
                    meeting.coaching_profile,
                    previous,
                    send_lock,
                )
            except Exception:
                continue

    try:
        async with connect(REALTIME_URL, additional_headers={"Authorization": f"Bearer {api_key}"}) as upstream:
            await upstream.recv()
            await upstream.send(
                json.dumps(
                    {
                        "type": "session.update",
                        "session": {
                            "audio_format": {"encoding": "pcm_s16le", "sample_rate": 16000},
                            "target_streaming_delay_ms": 480,
                            "language": "fr",
                            "diarize": True,
                        },
                    }
                )
            )
            await upstream.recv()

            async def forward_audio() -> None:
                ended = False
                try:
                    while True:
                        message = await websocket.receive()
                        if message["type"] == "websocket.disconnect":
                            ended = True
                            break
                        chunk = message.get("bytes")
                        if chunk:
                            await upstream.send(
                                json.dumps(
                                    {
                                        "type": "input_audio.append",
                                        "audio": base64.b64encode(chunk).decode("ascii"),
                                    }
                                )
                            )
                        raw = message.get("text")
                        if raw:
                            try:
                                event = json.loads(raw)
                            except json.JSONDecodeError:
                                continue
                            if event.get("type") == "end" and not ended:
                                await upstream.send(json.dumps({"type": "input_audio.end"}))
                                ended = True
                except WebSocketDisconnect:
                    ended = True
                finally:
                    if not ended:
                        with suppress(Exception):
                            await upstream.send(json.dumps({"type": "input_audio.end"}))

            sender = asyncio.create_task(forward_audio())
            hints = asyncio.create_task(hint_worker())
            try:
                async for raw in upstream:
                    event = json.loads(raw)
                    kind = event.get("type")
                    if kind == "transcription.segment":
                        text = event.get("text", "")
                        if not text:
                            continue
                        live_transcript += text
                        position += 1
                        speaker_id = event.get("speaker_id")
                        added = await add_transcript_segment(
                            meeting_id,
                            user.id,
                            speaker_id=speaker_id,
                            text=text,
                            start_s=float(event.get("start", 0)),
                            end_s=float(event.get("end", 0)),
                            position=position,
                        )
                        if not added:
                            await websocket.close(code=4404)
                            return
                        updated = await set_meeting_transcript(meeting_id, user.id, live_transcript)
                        if updated is None:
                            await websocket.close(code=4404)
                            return
                        await _send_json(
                            websocket,
                            send_lock,
                            {
                                "type": "transcript",
                                "text": live_transcript,
                                "speaker_id": speaker_id,
                                "provider": "voxtral",
                                "cost_note": "tarif Voxtral non communiqué",
                            },
                        )
                        if position % 3 == 0:
                            await hint_queue.put(position)
                    elif kind == "transcription.done":
                        final_transcript = event.get("text") or live_transcript
                        updated = await set_meeting_transcript(meeting_id, user.id, final_transcript)
                        if updated is None:
                            await websocket.close(code=4404)
                            return
                        await hint_queue.put(None)
                        await hints
                        hints = None
                        await _send_json(
                            websocket,
                            send_lock,
                            {
                                "type": "done",
                                "text": final_transcript,
                                "provider": "voxtral",
                                "cost_note": "tarif Voxtral non communiqué",
                            },
                        )
                        break
                    elif kind == "error":
                        await _send_json(
                            websocket,
                            send_lock,
                            {"type": "error", "message": "Transcription failed"},
                        )
                        break
            finally:
                sender.cancel()
                with suppress(asyncio.CancelledError):
                    await sender
                if hints is not None:
                    hints.cancel()
                    with suppress(asyncio.CancelledError):
                        await hints
    except Exception:
        with suppress(Exception):
            await websocket.send_json({"type": "error", "message": "Transcription failed"})
    finally:
        with suppress(Exception):
            await websocket.close()
