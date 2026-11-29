"""Wispr listens. English only. The reply is still printed, not spoken.

The desktop app is already logged in. This file uses that login and the same
dictation call the app makes. A silent clip returns nothing, so the caller
does not open a turn.
"""

import base64
import json
import os
import struct
import wave
from io import BytesIO
from pathlib import Path

import requests

DICTATION_URL = "https://api.wisprflow.ai/llm/dictation"
SAMPLE_RATE = 16000
SILENCE_RMS = 80
# Time to notice "listening..." and start. A click does not count as speech.
START_SECONDS = 12
SPEECH_SECONDS = 0.4
# Pause after real speech before the clip is sent. No extra API call.
QUIET_SECONDS = 1.8
LISTEN_SECONDS = 30


def transcribe_file(wav_path):
    """Send one wav to Wispr and return the English text. Silence returns nothing."""
    path = Path(wav_path)
    if _is_silent(path):
        return ""
    return _dictate(path.read_bytes())


def transcribe_mic():
    """Record one sentence from the microphone, then send it to Wispr.

    Silence, with nobody speaking, returns nothing. Phase 4 is the one that
    keeps this microphone open while a reply is playing.
    """
    wav_bytes = _record_sentence()
    if wav_bytes is None:
        return ""
    return _dictate(wav_bytes)


def _dictate(wav_bytes):
    token = _access_token()
    response = requests.post(
        DICTATION_URL,
        headers={"Authorization": token, "Content-Type": "application/json"},
        json={
            "request": {
                "access_token": token,
                "audio": base64.b64encode(wav_bytes).decode("ascii"),
                "language": ["en"],
                "app": "other",
            }
        },
        timeout=60,
    )
    if response.status_code in (401, 403):
        raise RuntimeError("Wispr login expired. Open the Wispr Flow app and try again.")
    response.raise_for_status()
    body = response.json()
    if body.get("error_message"):
        raise RuntimeError(body["error_message"])
    return (body.get("llm_text") or body.get("asr_text") or "").strip()


def _access_token():
    session_path = Path(os.environ["APPDATA"]) / "Wispr Flow" / "session.json"
    if not session_path.is_file():
        raise RuntimeError("Wispr is not logged in. Open the Wispr Flow app and sign in.")
    session = json.loads(session_path.read_text(encoding="utf-8"))
    token = (session.get("workosSession") or {}).get("accessToken", "").strip()
    if not token:
        raise RuntimeError("Wispr is not logged in. Open the Wispr Flow app and sign in.")
    return token


def _is_silent(path):
    try:
        with wave.open(str(path), "rb") as handle:
            if handle.getsampwidth() != 2 or handle.getnframes() == 0:
                return handle.getnframes() == 0
            frames = handle.readframes(handle.getnframes())
    except (wave.Error, EOFError):
        return False
    if len(frames) < 2:
        return True
    count = len(frames) // 2
    samples = struct.unpack("<" + "h" * count, frames[: count * 2])
    return _rms(samples) < SILENCE_RMS


def _rms(samples):
    count = len(samples)
    if count == 0:
        return 0.0
    total = 0
    for sample in samples:
        value = int(sample)
        total += value * value
    return (total / count) ** 0.5


def _record_sentence():
    """Wait for real speech, then stop after a pause.

    The first moment measures the room. A short click does not start the
    sentence. Quiet only ends the clip after speech has actually started.
    """
    import sounddevice as sd

    block = int(SAMPLE_RATE * 0.1)
    speech_needed = int(SPEECH_SECONDS / 0.1)
    quiet_needed = int(QUIET_SECONDS / 0.1)
    start_blocks = int(START_SECONDS / 0.1)
    calibrate_blocks = 4
    started = False
    speech_run = 0
    quiet_run = 0
    elapsed = 0
    floor = None
    pieces = []
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=block) as stream:
        for _ in range(int(LISTEN_SECONDS / 0.1)):
            chunk, _overflowed = stream.read(block)
            samples = chunk.reshape(-1)
            level = _rms(samples)
            pieces.append(samples.tobytes())
            elapsed += 1
            if calibrate_blocks:
                floor = level if floor is None else max(floor, level)
                calibrate_blocks -= 1
                continue
            cutoff = floor + max(SILENCE_RMS, floor)
            if level >= cutoff:
                speech_run += 1
                quiet_run = 0
                if not started and speech_run >= speech_needed:
                    started = True
                    print("hearing you")
            else:
                speech_run = 0
                if started:
                    quiet_run += 1
                    if quiet_run >= quiet_needed:
                        break
                elif elapsed >= start_blocks:
                    break
    if not started:
        return None
    buffer = BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(b"".join(pieces))
    return buffer.getvalue()
