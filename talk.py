"""Speak a reply that is already decided.

    VOICE = "kokoro"   fast English voice, used on the call
    VOICE = "arnav"    Qwen clone of tts_scripts/ref/arnav.wav

    python talk.py --both "Pets are allowed in the garden room."
writes both wavs and does not play them.
"""

import os
import socket
import subprocess
import sys
from pathlib import Path

VOICE = "kokoro"

ROOT = Path(__file__).resolve().parent
TTS = ROOT / "tts_scripts"
TTS_PYTHON = TTS / ".venvs" / "tts" / "Scripts" / "python.exe"
REF_AUDIO = TTS / "ref" / "arnav.wav"
OUTPUTS = TTS / "outputs"

_playing = False
KOKORO_HOST = os.environ.get("KOKORO_HOST", "127.0.0.1")
KOKORO_PORT = int(os.environ.get("KOKORO_PORT", "8765"))


def speak_kokoro(text, output=None):
    """Speak with the Kokoro process that is already running.

    output is only for the one-off wav used by --both. The call does not
    write a file.
    """
    if output is not None:
        return _write_kokoro(text, output)
    _say(text)
    return None


def speak_arnav(text, output=None):
    """Write an Arnav Qwen clone wav and play it."""
    path = _write_arnav(text, output)
    _play(path)
    return path


def play(text):
    """Play the reply with the voice selected by VOICE."""
    if VOICE == "arnav":
        return speak_arnav(text)
    return speak_kokoro(text)


def stop():
    """Cut playback. Phase 4 calls this when the guest starts talking."""
    global _playing
    _playing = False
    try:
        _ask("stop")
    except Exception:
        pass
    try:
        import sounddevice as sd
        sd.stop()
    except Exception:
        return


def save_both(text):
    """Write the same sentence with both voices. Does not play."""
    kokoro = _write_kokoro(text, OUTPUTS / "phase3_kokoro.wav")
    arnav = _write_arnav(text, OUTPUTS / "phase3_arnav.wav")
    return kokoro, arnav


def _write_kokoro(text, output):
    path = Path(output) if output else OUTPUTS / "call_kokoro.wav"
    path.parent.mkdir(parents=True, exist_ok=True)
    _run(["run_kokoro_tts.py", text, "-o", str(path)])
    return path


def _write_arnav(text, output):
    path = Path(output) if output else OUTPUTS / "call_arnav.wav"
    path.parent.mkdir(parents=True, exist_ok=True)
    _run([
        "run_qwen_tts.py", text, "-o", str(path),
        "--ref-audio", str(REF_AUDIO),
        "--ref-text", (TTS / "ref" / "arnav.txt").read_text(encoding="utf-8").strip(),
    ])
    return path


def wav_for(text):
    """Wav bytes for a reply. The browser plays them. This does not."""
    audio = _fetch(" ".join(text.split()))
    if isinstance(audio, str):
        raise RuntimeError(audio or "Kokoro returned no audio.")
    return audio


def _say(text):
    reply = _ask(" ".join(text.split()))
    if isinstance(reply, str) and reply.startswith("kokoro error"):
        raise RuntimeError(reply)


def _ask(text):
    """Send one line to the Kokoro container and play the wav it returns."""
    audio = _fetch(text)
    if isinstance(audio, bytes):
        if text != "stop" and audio:
            _play_bytes(audio)
        return "kokoro done"
    return audio


def _fetch(text):
    """One Kokoro reply. Bytes when it is a wav, otherwise the status line."""
    try:
        connection = socket.create_connection((KOKORO_HOST, KOKORO_PORT), timeout=5)
    except OSError:
        raise RuntimeError(
            "Kokoro is not running. Start it with: docker compose up kokoro"
        )
    with connection:
        connection.settimeout(180)
        connection.sendall((text + "\n").encode("utf-8"))
        header = _read_line(connection)
        if header.startswith("kokoro wav "):
            audio = _read_exact(connection, int(header.split()[-1]))
            _read_line(connection)
            return audio
        return header


def _read_line(connection):
    data = b""
    while b"\n" not in data:
        chunk = connection.recv(1)
        if not chunk:
            raise RuntimeError("Kokoro stopped.")
        data += chunk
    return data.decode("utf-8").strip()


def _read_exact(connection, size):
    data = b""
    while len(data) < size:
        chunk = connection.recv(size - len(data))
        if not chunk:
            raise RuntimeError("Kokoro stopped.")
        data += chunk
    return data


def _play_bytes(audio):
    import io

    import sounddevice as sd
    import soundfile as sf

    data, rate = sf.read(io.BytesIO(audio), dtype="float32")
    sd.play(data, rate)
    sd.wait()


def _tts_env():
    env = os.environ.copy()
    env["PYTHONWARNINGS"] = "ignore::UserWarning,ignore::FutureWarning"
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _run(args):
    if not TTS_PYTHON.is_file():
        raise RuntimeError("Kokoro and Arnav live in tts_scripts/.venvs. Run tts_scripts/setup.bat.")
    completed = subprocess.run(
        [str(TTS_PYTHON), *args],
        cwd=TTS,
        check=False,
        env=_tts_env(),
    )
    if completed.returncode != 0:
        raise RuntimeError(f"{args[0]} failed ({completed.returncode})")


def _play(path):
    global _playing
    import sounddevice as sd
    import soundfile as sf

    audio, rate = sf.read(str(path), dtype="float32")
    _playing = True
    sd.play(audio, rate)
    sd.wait()
    _playing = False


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--both":
        sentence = " ".join(sys.argv[2:])
        kokoro, arnav = save_both(sentence)
        print(kokoro)
        print(arnav)
    else:
        raise SystemExit('Usage: python talk.py --both "the sentence"')
