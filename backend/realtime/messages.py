from __future__ import annotations

from typing import Literal, NotRequired, TypedDict


class ClientHello(TypedDict):
    type: Literal["hello"]
    persona_context: str


class ClientAudioChunk(TypedDict):
    type: Literal["audio_chunk"]
    sample_rate_hz: int
    channels: int
    format: Literal["pcm_s16le"]
    chunk_bytes_b64: str


class ClientBargeIn(TypedDict):
    type: Literal["barge_in"]


class ClientVisualVector(TypedDict):
    type: Literal["visual_metric"]
    timestamp_ms: int
    eye_contact_score: float
    blink_rate: float
    smile_score: float


class ServerTranscript(TypedDict):
    type: Literal["transcript"]
    text: str
    final: bool


class ServerAiTextChunk(TypedDict):
    type: Literal["ai_text"]
    text: str
    final: NotRequired[bool]


class ServerAiAudioChunk(TypedDict):
    type: Literal["ai_audio"]
    audio_bytes_b64: str
    format: Literal["mp3"]


class ServerStatus(TypedDict):
    type: Literal["status"]
    state: Literal["listening", "speaking", "idle"]


class ServerError(TypedDict):
    type: Literal["error"]
    message: str
