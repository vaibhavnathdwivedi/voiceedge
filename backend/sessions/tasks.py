from __future__ import annotations

from pathlib import Path

from celery import shared_task

from services.analytics import extract_acoustic_frames_from_wav

from .models import AcousticMetric, Utterance


@shared_task
def process_utterance_audio(utterance_id: str, wav_path: str) -> None:
    utterance = Utterance.objects.get(id=utterance_id)
    frames, summary = extract_acoustic_frames_from_wav(Path(wav_path))

    meta = dict(utterance.metadata or {})
    meta.update(summary)
    utterance.metadata = meta
    utterance.save(update_fields=["metadata"])

    AcousticMetric.objects.filter(utterance=utterance).delete()
    AcousticMetric.objects.bulk_create(
        [
            AcousticMetric(
                utterance=utterance,
                timestamp_ms=f.timestamp_ms,
                pitch_hz=f.pitch_hz,
                jitter=f.jitter_local,
                shimmer=f.shimmer_local,
                energy_db=f.energy_db,
                spectral_centroid_hz=f.spectral_centroid_hz,
            )
            for f in frames
        ]
    )
