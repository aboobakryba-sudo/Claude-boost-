import asyncio
import base64
import json
from contextlib import suppress
from uuid import UUID

from env.mistral import env as mistral_env
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from websockets.asyncio.client import connect

from api._meetings import add_transcript_segment, get_meeting_record, set_meeting_transcript

router = APIRouter()

REALTIME_URL = "wss://api.mistral.ai/v1/audio/transcriptions/realtime?model=voxtral-mini-transcribe-realtime-3"


@router.websocket("")
async def transcribe_meeting(websocket: WebSocket, meeting_id: UUID) -> None:
    await websocket.accept()
    meeting = await get_meeting_record(meeting_id)
    if meeting is None:
        await websocket.close(code=4404)
        return
    api_key = mistral_env.mistral_api_key
    if not api_key:
        await websocket.close(code=4401)
        return

    live_transcript = ""
    position = 0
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
                try:
                    while True:
                        message = await websocket.receive()
                        if message["type"] == "websocket.disconnect":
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
                except WebSocketDisconnect:
                    pass
                finally:
                    with suppress(Exception):
                        await upstream.send(json.dumps({"type": "input_audio.end"}))

            sender = asyncio.create_task(forward_audio())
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
                        await add_transcript_segment(
                            meeting_id,
                            speaker_id=speaker_id,
                            text=text,
                            start_s=float(event.get("start", 0)),
                            end_s=float(event.get("end", 0)),
                            position=position,
                        )
                        await set_meeting_transcript(meeting_id, live_transcript)
                        await websocket.send_json(
                            {"type": "transcript", "text": live_transcript, "speaker_id": speaker_id}
                        )
                    elif kind == "transcription.done":
                        final_transcript = event.get("text") or live_transcript
                        await set_meeting_transcript(meeting_id, final_transcript)
                        await websocket.send_json({"type": "done", "text": final_transcript})
                        break
                    elif kind == "error":
                        await websocket.send_json({"type": "error", "message": "Transcription failed"})
                        break
            finally:
                sender.cancel()
                with suppress(asyncio.CancelledError):
                    await sender
    except Exception:
        with suppress(Exception):
            await websocket.send_json({"type": "error", "message": "Transcription failed"})
    finally:
        with suppress(Exception):
            await websocket.close()
