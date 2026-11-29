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
# WebRTC looks at 30 ms of audio at a time.
FRAME = 480
# How long to wait for a person to start. Room noise does not count.
START_SECONDS = 20
# Pause after speech before the clip goes to Wispr.
QUIET_SECONDS = 1.5
LISTEN_SECONDS = 40
# 1 is the middle setting. 0 hears more noise. 3 misses quiet speech.
VAD_MODE = 1
# Six voiced frames inside the last ten. A gap between words does not reset this.
START_WINDOW = 10
START_VOICED = 6


def transcribe_file(wav_path):
    """Send one wav to Wispr and return the English text. Silence returns nothing."""
    path = Path(wav_path)
    if _is_silent(path):
        return ""
    return _dictate(path.read_bytes())


def transcribe_mic():
    """Record one sentence from the microphone, then send it to Wispr.

    Silence, with nobody speaking, returns nothing.
    """
    wav_bytes = _record_sentence()
    if wav_bytes is None:
        return ""
    return _dictate(wav_bytes)


def listen_over(finished, on_speech):
    """Listen while a reply is playing.

    finished is set when playback ends. on_speech stops that playback.
    Returns the guest's words, or nothing if they stayed quiet.
    """
    wav_bytes = _record_sentence(cancel=finished, on_start=on_speech)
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


def _record_sentence(cancel=None, on_start=None):
    """Wait until a person is speaking, then stop after they pause.

    WebRTC's voice detector decides this. A short gap inside a sentence
    does not cancel it. Room noise does not print "hearing you".
    """
    import sounddevice as sd

    frame_seconds = FRAME / SAMPLE_RATE
    quiet_needed = int(QUIET_SECONDS / frame_seconds)
    start_limit = int(START_SECONDS / frame_seconds)
    detector = _SpeechDetector()
    started = False
    quiet_run = 0
    recent = []
    preroll = []
    recorded = []
    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="int16", blocksize=FRAME) as stream:
        for elapsed in range(int(LISTEN_SECONDS / frame_seconds)):
            chunk, _overflowed = stream.read(FRAME)
            frame = chunk.reshape(-1).tobytes()
            voiced = detector.is_speech(frame)
            recent.append(voiced)
            if len(recent) > START_WINDOW:
                recent.pop(0)
            if voiced:
                quiet_run = 0
            elif started:
                quiet_run += 1
            if not started:
                preroll.append(frame)
                if len(preroll) > 10:
                    preroll.pop(0)
                if cancel is not None and cancel.is_set():
                    return None
                if sum(recent) >= START_VOICED:
                    started = True
                    print("hearing you")
                    if on_start is not None:
                        on_start()
                    recorded.extend(preroll)
                elif elapsed >= start_limit:
                    return None
            else:
                recorded.append(frame)
                if quiet_run >= quiet_needed:
                    break
    if not started:
        return None
    return _wav_bytes(b"".join(recorded))


class _SpeechDetector:
    """WebRTC VAD. The same detector used in browser calls. It does not transcribe."""

    def __init__(self):
        import webrtcvad
        self.detector = webrtcvad.Vad(VAD_MODE)

    def is_speech(self, frame):
        return self.detector.is_speech(frame, SAMPLE_RATE)


def _wav_bytes(frames):
    buffer = BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        handle.writeframes(frames)
    return buffer.getvalue()
