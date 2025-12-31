from __future__ import annotations

import asyncio
import base64
import json
import os
from typing import AsyncGenerator

import websockets


async def stream_elevenlabs_tts(
    text_chunks: AsyncGenerator[str, None],
) -> AsyncGenerator[bytes, None]:
    api_key = os.getenv("ELEVENLABS_API_KEY", "")
    voice_id = os.getenv("ELEVENLABS_VOICE_ID", "")
    if not api_key or not voice_id:
        async for _ in text_chunks:
            break
        return

    url = f"wss://api.elevenlabs.io/v1/text-to-speech/{voice_id}/stream-input"

    async with websockets.connect(url) as ws:
        await ws.send(
            json.dumps(
                {
                    "xi_api_key": api_key,
                    "model_id": "eleven_turbo_v2_5",
                    "voice_settings": {"stability": 0.4, "similarity_boost": 0.8},
                }
            )
        )

        async def sender() -> None:
            async for txt in text_chunks:
                await ws.send(json.dumps({"text": txt, "try_trigger_generation": True}))
            await ws.send(json.dumps({"text": "", "flush": True}))

        send_task = asyncio.create_task(sender())
        try:
            async for msg in ws:
                data = json.loads(msg)
                if "audio" in data and data["audio"]:
                    yield base64.b64decode(data["audio"])
                if data.get("isFinal") is True:
                    break
        finally:
            send_task.cancel()
