from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
from dataclasses import dataclass
from typing import AsyncGenerator

import websockets


@dataclass(frozen=True)
class AssemblyTranscriptEvent:
    text: str
    final: bool
    confidence: float | None
    sentiment: str | None


async def stream_assemblyai_transcripts(
    pcm_stream: "asyncio.Queue[bytes]",
    sample_rate_hz: int = 16000,
) -> AsyncGenerator[AssemblyTranscriptEvent, None]:
    api_key = os.getenv("ASSEMBLYAI_API_KEY", "")
    if not api_key:
        return

    url = f"wss://api.assemblyai.com/v2/realtime/ws?sample_rate={sample_rate_hz}"
    headers = [("Authorization", api_key)]

    async with websockets.connect(url, extra_headers=headers) as ws:
        await ws.send(json.dumps({"end_utterance_silence_threshold": 1000}))

        async def sender() -> None:
            while True:
                chunk = await pcm_stream.get()
                if chunk == b"__CLOSE__":
                    break
                payload = {"audio_data": base64.b64encode(chunk).decode("ascii")}
                await ws.send(json.dumps(payload))
            await ws.send(json.dumps({"terminate_session": True}))

        send_task = asyncio.create_task(sender())
        try:
            async for message in ws:
                data = json.loads(message)
                msg_type = data.get("message_type")
                if msg_type in {"FinalTranscript", "PartialTranscript"}:
                    text = str(data.get("text") or "")
                    final = msg_type == "FinalTranscript"
                    conf = data.get("confidence")
                    yield AssemblyTranscriptEvent(
                        text=text,
                        final=final,
                        confidence=float(conf) if conf is not None else None,
                        sentiment=None,
                    )
        finally:
            send_task.cancel()
            with contextlib.suppress(Exception):
                await pcm_stream.put(b"__CLOSE__")
