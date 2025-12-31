from __future__ import annotations

import math


def pcm16_rms(pcm_s16le: bytes) -> float:
    if not pcm_s16le:
        return 0.0
    if len(pcm_s16le) % 2 != 0:
        pcm_s16le = pcm_s16le[:-1]
    n = len(pcm_s16le) // 2
    if n == 0:
        return 0.0
    acc = 0.0
    for i in range(0, len(pcm_s16le), 2):
        sample = int.from_bytes(pcm_s16le[i : i + 2], byteorder="little", signed=True)
        acc += float(sample * sample)
    return math.sqrt(acc / n)


def is_voice(pcm_s16le: bytes, threshold_rms: float) -> bool:
    return pcm16_rms(pcm_s16le) >= threshold_rms
