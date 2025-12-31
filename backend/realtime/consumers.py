from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
try:
    import soundfile as sf  # type: ignore
except Exception:
    sf = None  # type: ignore
from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from django.conf import settings
from django.utils import timezone

from services.assemblyai import AssemblyTranscriptEvent, stream_assemblyai_transcripts
from services.elevenlabs import stream_elevenlabs_tts
from services.gemini import stream_gemini_response
from sessions.models import Session, Utterance, VisualMetric
from sessions.tasks import process_utterance_audio

from .messages import ServerError, ServerStatus, ServerTranscript
from .vad import is_voice

import logging
logger = logging.getLogger(__name__)


@dataclass
class _AudioConfig:
    sample_rate_hz: int = 16000
    channels: int = 1
    vad_threshold_rms: float = 800.0
    end_silence_ms: int = 1000


class LiveSessionConsumer(AsyncWebsocketConsumer):
    session_id: uuid.UUID
    persona_context: str
    audio_cfg: _AudioConfig

    pcm_buffer: bytearray
    segment_buffer: bytearray
    last_voice_ts: float | None
    silence_watch_task: asyncio.Task[None] | None
    speaking_task: asyncio.Task[None] | None
    assembly_task: asyncio.Task[None] | None
    assembly_send_q: "asyncio.Queue[bytes]" | None
    current_partial_transcript: str

    async def connect(self) -> None:
        logger.info(f"WebSocket CONNECT attempt for session_id: {self.scope.get('url_route', {}).get('kwargs', {}).get('session_id')}")
        
        self.persona_context = ""
        self.audio_cfg = _AudioConfig()
        self.pcm_buffer = bytearray()
        self.segment_buffer = bytearray()
        self.last_voice_ts = None
        self.silence_watch_task = None
        self.speaking_task = None
        self.assembly_task = None
        self.assembly_send_q = None
        self.current_partial_transcript = ""

        session_id_str = self.scope.get("url_route", {}).get("kwargs", {}).get("session_id")
        if not session_id_str:
            logger.warning("WebSocket REJECTED: No session_id provided")
            await self.close(code=4001)
            return
        try:
            self.session_id = uuid.UUID(session_id_str)
        except ValueError:
            logger.warning(f"WebSocket REJECTED: Invalid session_id format: {session_id_str}")
            await self.close(code=4002)
            return

        exists = await sync_to_async(Session.objects.filter(id=self.session_id).exists)()
        if not exists:
            logger.warning(f"WebSocket REJECTED: Session not found: {self.session_id}")
            await self.close(code=4004)
            return

        await self.accept()
        logger.info(f"WebSocket CONNECTED: Session {self.session_id}")
        await self._send_status("idle")

        self.silence_watch_task = asyncio.create_task(self._silence_watch_loop())

        if os.getenv("ASSEMBLYAI_API_KEY"):
            self.assembly_send_q = asyncio.Queue(maxsize=256)
            self.assembly_task = asyncio.create_task(self._assembly_loop())

    async def disconnect(self, close_code: int) -> None:
        logger.info(f"WebSocket DISCONNECTED: Session {self.session_id}, code: {close_code}")
        if self.silence_watch_task:
            self.silence_watch_task.cancel()
        if self.speaking_task:
            self.speaking_task.cancel()
        if self.assembly_task:
            self.assembly_task.cancel()
        if self.assembly_send_q:
            with contextlib.suppress(Exception):
                await self.assembly_send_q.put(b"__CLOSE__")

    async def receive(self, text_data: str | None = None, bytes_data: bytes | None = None) -> None:
        if bytes_data is not None:
            await self._on_audio_bytes(bytes_data)
            return
        if not text_data:
            return
        try:
            msg = json.loads(text_data)
        except json.JSONDecodeError:
            await self._send_error("Invalid JSON")
            return

        msg_type = msg.get("type")
        if msg_type == "hello":
            self.persona_context = str(msg.get("persona_context") or "")
            return

        if msg_type == "audio_chunk":
            b64 = msg.get("chunk_bytes_b64")
            if not isinstance(b64, str):
                return
            try:
                chunk = base64.b64decode(b64)
            except Exception:
                return
            sr = int(msg.get("sample_rate_hz") or 16000)
            ch = int(msg.get("channels") or 1)
            self.audio_cfg.sample_rate_hz = sr
            self.audio_cfg.channels = ch
            await self._on_audio_bytes(chunk)
            return

        if msg_type == "barge_in":
            if self.speaking_task:
                self.speaking_task.cancel()
                self.speaking_task = None
            await self._send_status("listening")
            return

        if msg_type == "visual_metric":
            await self._on_visual_metric(msg)
            return

    async def _on_audio_bytes(self, chunk: bytes) -> None:
        if not chunk:
            return

        if self.speaking_task:
            self.speaking_task.cancel()
            self.speaking_task = None

        now = timezone.now().timestamp()
        if is_voice(chunk, threshold_rms=self.audio_cfg.vad_threshold_rms):
            self.last_voice_ts = now
            await self._send_status("listening")

        self.pcm_buffer.extend(chunk)
        self.segment_buffer.extend(chunk)
        if self.assembly_send_q is not None:
            with contextlib.suppress(asyncio.QueueFull):
                self.assembly_send_q.put_nowait(chunk)

    async def _silence_watch_loop(self) -> None:
        while True:
            await asyncio.sleep(0.1)
            if self.last_voice_ts is None:
                continue
            now = timezone.now().timestamp()
            silence_ms = int((now - self.last_voice_ts) * 1000.0)
            if self.assembly_send_q is not None:
                continue
            if silence_ms >= self.audio_cfg.end_silence_ms and len(self.pcm_buffer) > 0:
                pcm = bytes(self.pcm_buffer)
                self.pcm_buffer.clear()
                self.last_voice_ts = None
                await self._finalize_utterance_fallback(pcm)

    async def _finalize_utterance_fallback(self, pcm_s16le: bytes) -> None:
        await self._send_status("idle")

        utterance = await sync_to_async(self._create_utterance)(transcript="[STT disabled]", confidence=None)
        wav_path = await sync_to_async(self._write_wav)(utterance_id=utterance.id, pcm_s16le=pcm_s16le)
        try:
            process_utterance_audio.delay(str(utterance.id), str(wav_path))
        except Exception:
            pass

        await self._send_transcript(text=utterance.transcript, final=True)
        self.speaking_task = asyncio.create_task(self._response_chain(transcript=utterance.transcript))

    def _create_utterance(self, transcript: str, confidence: float | None) -> Utterance:
        session = Session.objects.get(id=self.session_id)
        now = timezone.now()
        return Utterance.objects.create(
            session=session,
            transcript=transcript,
            confidence=confidence,
            start_time=now,
            end_time=now,
        )

    def _write_wav(self, utterance_id: Any, pcm_s16le: bytes) -> Path:
        out_dir = Path(settings.MEDIA_ROOT) / "utterances"
        out_dir.mkdir(parents=True, exist_ok=True)
        wav_path = out_dir / f"{utterance_id}.wav"
        if sf is not None:
            x = np.frombuffer(pcm_s16le, dtype=np.int16).astype(np.float32) / 32768.0
            sf.write(str(wav_path), x, self.audio_cfg.sample_rate_hz, subtype="PCM_16")
        else:
            import wave
            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(self.audio_cfg.channels)
                wf.setsampwidth(2)  # 16-bit
                wf.setframerate(self.audio_cfg.sample_rate_hz)
                wf.writeframes(pcm_s16le)
        return wav_path

    async def _assembly_loop(self) -> None:
        if self.assembly_send_q is None:
            return

        try:
            async for evt in stream_assemblyai_transcripts(
                pcm_stream=self.assembly_send_q,
                sample_rate_hz=self.audio_cfg.sample_rate_hz,
            ):
                await self._handle_assembly_event(evt)
        except asyncio.CancelledError:
            raise
        except Exception:
            await self._send_error("AssemblyAI streaming error")

    async def _handle_assembly_event(self, evt: AssemblyTranscriptEvent) -> None:
        if evt.text:
            await self._send_transcript(text=evt.text, final=evt.final)
        if evt.final and evt.text.strip():
            pcm = bytes(self.segment_buffer)
            self.segment_buffer.clear()
            await self._finalize_utterance_with_transcript(pcm_s16le=pcm, transcript=evt.text, confidence=evt.confidence)

    async def _finalize_utterance_with_transcript(
        self,
        pcm_s16le: bytes,
        transcript: str,
        confidence: float | None,
    ) -> None:
        await self._send_status("idle")
        utterance = await sync_to_async(self._create_utterance)(transcript=transcript, confidence=confidence)
        wav_path = await sync_to_async(self._write_wav)(utterance_id=utterance.id, pcm_s16le=pcm_s16le)
        try:
            process_utterance_audio.delay(str(utterance.id), str(wav_path))
        except Exception:
            pass

        if self.speaking_task:
            self.speaking_task.cancel()
            self.speaking_task = None
        self.speaking_task = asyncio.create_task(self._response_chain(transcript=transcript))

    async def _response_chain(self, transcript: str) -> None:
        await self._send_status("speaking")

        async def gemini_chunks() -> Any:
            async for t in stream_gemini_response(prompt=transcript, persona_context=self.persona_context or ""):
                await self.send(text_data=json.dumps({"type": "ai_text", "text": t}))
                yield t

        async for audio_bytes in stream_elevenlabs_tts(gemini_chunks()):
            await self.send(
                text_data=json.dumps(
                    {
                        "type": "ai_audio",
                        "format": "mp3",
                        "audio_bytes_b64": base64.b64encode(audio_bytes).decode("ascii"),
                    }
                )
            )

        await self._send_status("listening")

    async def _on_visual_metric(self, msg: dict[str, Any]) -> None:
        try:
            ts = int(msg.get("timestamp_ms"))
            eye = float(msg.get("eye_contact_score"))
            blink = float(msg.get("blink_rate"))
            smile = float(msg.get("smile_score"))
        except Exception:
            return

        await sync_to_async(self._save_visual_metric)(timestamp_ms=ts, eye=eye, blink=blink, smile=smile)

    def _save_visual_metric(self, timestamp_ms: int, eye: float, blink: float, smile: float) -> None:
        session = Session.objects.get(id=self.session_id)
        VisualMetric.objects.create(
            session=session,
            timestamp_ms=timestamp_ms,
            eye_contact_score=eye,
            blink_rate=blink,
            smile_score=smile,
        )

    async def _send_transcript(self, text: str, final: bool) -> None:
        msg: ServerTranscript = {"type": "transcript", "text": text, "final": final}
        await self.send(text_data=json.dumps(msg))

    async def _send_status(self, state: str) -> None:
        msg: ServerStatus = {"type": "status", "state": state}
        await self.send(text_data=json.dumps(msg))

    async def _send_error(self, message: str) -> None:
        msg: ServerError = {"type": "error", "message": message}
        await self.send(text_data=json.dumps(msg))
