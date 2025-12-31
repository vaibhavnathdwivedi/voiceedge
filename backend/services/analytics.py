from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

import librosa
import numpy as np
import parselmouth
from django.db.models import Avg

from sessions.models import AcousticMetric, Session, Utterance, VisualMetric


def _safe_div(num: float, den: float, default: float = 0.0) -> float:
    if den == 0.0 or math.isnan(den) or math.isinf(den):
        return default
    return num / den


def normalize(value: float, min_val: float, max_val: float) -> float:
    if math.isnan(value) or math.isinf(value):
        return 0.0
    if max_val <= min_val:
        return 0.0
    x = (value - min_val) / (max_val - min_val)
    return float(max(0.0, min(1.0, x)))


def vocal_stability_index(jitter_local: float, shimmer_local: float) -> float:
    j = normalize(jitter_local, 0.0, 0.02)
    s = normalize(shimmer_local, 0.0, 0.2)
    return float(max(0.0, min(1.0, 1.0 - (j + s) / 2.0)))


def authority_ratio(spectral_centroid: float, pitch_variance: float) -> float:
    return float(_safe_div(spectral_centroid, max(pitch_variance, 1e-6), default=0.0))


def stamina_arc(rms: np.ndarray, sr: int, hop_length: int) -> float:
    if rms.size == 0:
        return 0.0
    times = librosa.frames_to_time(np.arange(rms.size), sr=sr, hop_length=hop_length)
    duration_s = float(times[-1]) if times.size else 0.0
    if duration_s <= 10.0:
        return 0.0

    first_window = 120.0
    last_window = 120.0

    first_mask = times <= min(first_window, duration_s)
    last_mask = times >= max(0.0, duration_s - last_window)

    first_mean = float(np.mean(rms[first_mask])) if np.any(first_mask) else float(np.mean(rms))
    last_mean = float(np.mean(rms[last_mask])) if np.any(last_mask) else float(np.mean(rms))

    return float(_safe_div(last_mean, max(first_mean, 1e-9), default=0.0))


@dataclass(frozen=True)
class ExtractedAcousticFrame:
    timestamp_ms: int
    pitch_hz: float | None
    energy_db: float | None
    jitter_local: float | None
    shimmer_local: float | None
    spectral_centroid_hz: float | None


def extract_acoustic_frames_from_wav(
    wav_path: Path,
    frame_ms: int = 50,
) -> tuple[list[ExtractedAcousticFrame], dict[str, float]]:
    y, sr = librosa.load(str(wav_path), sr=16000, mono=True)
    hop_length = int(sr * (frame_ms / 1000.0))
    hop_length = max(1, hop_length)

    rms = librosa.feature.rms(y=y, hop_length=hop_length)[0]
    rms_db = librosa.amplitude_to_db(rms, ref=np.max)

    f0 = librosa.yin(y, fmin=60, fmax=400, sr=sr, hop_length=hop_length)
    f0 = np.where(np.isfinite(f0), f0, np.nan)

    spectral_centroid = librosa.feature.spectral_centroid(y=y, sr=sr, hop_length=hop_length)[0]

    pitch_variance = float(np.nanstd(f0)) if f0.size else 0.0
    centroid_mean = float(np.nanmean(spectral_centroid)) if spectral_centroid.size else 0.0

    snd = parselmouth.Sound(str(wav_path))
    point_process = parselmouth.praat.call(snd, "To PointProcess (periodic, cc)", 60, 400)
    jitter_local = float(parselmouth.praat.call(point_process, "Get jitter (local)", 0, 0, 0.0001, 0.02, 1.3))
    shimmer_local = float(
        parselmouth.praat.call(
            [snd, point_process],
            "Get shimmer (local)",
            0,
            0,
            0.0001,
            0.02,
            1.3,
            1.6,
        )
    )

    frames: list[ExtractedAcousticFrame] = []
    for i in range(rms_db.size):
        ts_ms = int((i * hop_length / sr) * 1000.0)
        pitch = float(f0[i]) if i < f0.size and not math.isnan(float(f0[i])) else None
        energy = float(rms_db[i]) if i < rms_db.size else None
        sc = float(spectral_centroid[i]) if i < spectral_centroid.size else None
        frames.append(
            ExtractedAcousticFrame(
                timestamp_ms=ts_ms,
                pitch_hz=pitch,
                energy_db=energy,
                jitter_local=jitter_local,
                shimmer_local=shimmer_local,
                spectral_centroid_hz=sc,
            )
        )

    summary = {
        "pitch_variance": pitch_variance,
        "spectral_centroid_mean": centroid_mean,
        "jitter_local": jitter_local,
        "shimmer_local": shimmer_local,
        "stamina_arc": stamina_arc(rms=rms, sr=sr, hop_length=hop_length),
    }
    return frames, summary


def semantic_prosody_dissonance(sentiment: str | None, energy_db: float | None, threshold_db: float = -35.0) -> bool:
    if sentiment is None or energy_db is None:
        return False
    if sentiment.lower() != "positive":
        return False
    return energy_db < threshold_db


def compute_session_radar(session_id: Any) -> dict[str, float]:
    session = Session.objects.get(id=session_id)

    utterances = Utterance.objects.filter(session=session)
    transcript_text = " ".join(u.transcript for u in utterances)
    words = [w for w in transcript_text.replace("\n", " ").split(" ") if w.strip()]
    vocab_score = float(min(1.0, len(set(w.lower() for w in words)) / max(len(words), 1)))

    avg_energy = AcousticMetric.objects.filter(utterance__session=session).aggregate(avg=Avg("energy_db")).get("avg")
    energy_score = normalize(float(avg_energy) if avg_energy is not None else -60.0, -60.0, -10.0)

    avg_eye = VisualMetric.objects.filter(session=session).aggregate(avg=Avg("eye_contact_score")).get("avg")
    presence_score = float(max(0.0, min(1.0, float(avg_eye) if avg_eye is not None else 0.0)))

    any_metric = (
        AcousticMetric.objects.filter(utterance__session=session)
        .exclude(jitter__isnull=True)
        .exclude(shimmer__isnull=True)
        .first()
    )
    stability = vocal_stability_index(any_metric.jitter or 0.0, any_metric.shimmer or 0.0) if any_metric else 0.0

    authority = 0.0
    if any_metric and any_metric.pitch_hz is not None:
        authority = normalize(any_metric.pitch_hz, 60.0, 220.0)

    clarity = float(min(1.0, 0.4 + 0.6 * energy_score))

    return {
        "clarity": clarity,
        "authority": authority,
        "stability": stability,
        "vocabulary": vocab_score,
        "presence": presence_score,
    }


def get_energy_vs_sentiment_series(session_id: Any) -> list[dict[str, Any]]:
    session = Session.objects.get(id=session_id)
    points: list[dict[str, Any]] = []

    utterances = Utterance.objects.filter(session=session).order_by("start_time")
    for u in utterances:
        metrics = AcousticMetric.objects.filter(utterance=u).order_by("timestamp_ms")
        for m in metrics:
            points.append(
                {
                    "utterance_id": str(u.id),
                    "timestamp_ms": m.timestamp_ms,
                    "energy_db": m.energy_db,
                    "sentiment": u.sentiment,
                    "dissonance": semantic_prosody_dissonance(u.sentiment, m.energy_db),
                }
            )
    return points


def aggregate_float(values: Iterable[float | None]) -> float:
    xs = [float(v) for v in values if v is not None and not math.isnan(float(v)) and not math.isinf(float(v))]
    return float(np.mean(xs)) if xs else 0.0
