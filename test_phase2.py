"""Phase 2. A silent wav does not call Wispr. A spoken wav does, then phase 1 answers.

    python test_phase2.py

Needs the Wispr Flow app logged in on this machine. The spoken line is
generated with the Windows voice, then sent to Wispr.
"""

import asyncio
import struct
import subprocess
import wave
from pathlib import Path

import app
import listen
import search

ROOT = Path(__file__).resolve().parent
SPOKEN = ROOT / "_breakfast.wav"


def write_silence(path):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(16000)
        handle.writeframes(struct.pack("<h", 0) * 16000)


def write_speech(path):
    if path.is_file() and path.stat().st_size > 1000:
        return
    script = (
        "Add-Type -AssemblyName System.Speech; "
        "$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$synth.SetOutputToWaveFile('{path}'); "
        "$synth.Speak('Is breakfast included?'); "
        "$synth.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", script], check=True)


def main():
    silence = ROOT / "_silence.wav"
    write_silence(silence)
    assert listen.transcribe_file(silence) == ""
    silence.unlink()
    print("silent ok")

    write_speech(SPOKEN)
    text = listen.transcribe_file(SPOKEN)
    assert "breakfast" in text.lower(), text
    print(f"wispr> {text}")

    app.load_env()
    rows = search.load_rows(app.WORKBOOK)
    reply, stopped, _audio = asyncio.run(app.one_turn(text, rows, None, "local"))
    assert "breakfast" in reply.lower(), reply
    assert stopped is False
    print(f"agent> {reply}")
    print("ok")


if __name__ == "__main__":
    main()
