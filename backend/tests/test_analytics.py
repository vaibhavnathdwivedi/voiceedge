from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

from services.analytics import extract_acoustic_frames_from_wav


def test_extract_acoustic_frames(tmp_path: Path) -> None:
    sr = 16000
    duration_s = 1.0
    t = np.linspace(0.0, duration_s, int(sr * duration_s), endpoint=False)
    y = 0.1 * np.sin(2 * np.pi * 220.0 * t)
    wav_path = tmp_path / "test.wav"
    sf.write(str(wav_path), y, sr)

    frames, summary = extract_acoustic_frames_from_wav(wav_path)

    assert frames, "Expected at least one acoustic frame"
    assert "stamina_arc" in summary
