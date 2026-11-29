"""Kokoro in its own container, or in its own terminal.

    docker compose up kokoro
    kokoro.bat

The app sends one line of text. This process returns a wav, then "kokoro done".
"stop" cuts the clip that is being built. Close the container to unload the model.
"""

import io
import socket
import sys
import threading

import numpy as np
import soundfile as sf
import tts_common
from kokoro import KPipeline

HOST = "0.0.0.0"
PORT = 8765
SAMPLE_RATE = 24000
VOICE = "af_heart"

_stop = threading.Event()
_speak_lock = threading.Lock()


def main():
    print("Loading Kokoro.", flush=True)
    pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        server.bind((HOST, PORT))
    except OSError:
        raise SystemExit(f"Kokoro is already listening on port {PORT}.")
    server.listen(5)
    print(f"Kokoro ready on port {PORT}.", flush=True)
    try:
        while True:
            connection, _address = server.accept()
            threading.Thread(target=_handle, args=(connection, pipeline), daemon=True).start()
    except KeyboardInterrupt:
        print("\nKokoro stopped.", flush=True)
    finally:
        server.close()


def _handle(connection, pipeline):
    with connection:
        line = _read_line(connection)
        if line is None:
            return
        text = line.strip()
        if text == "stop":
            _stop.set()
            _send(connection, "kokoro stopped")
            return
        if not text or text == "quit":
            return
        with _speak_lock:
            _stop.clear()
            try:
                wav = _render(pipeline, text)
            except Exception as error:
                _send(connection, f"kokoro error {error}")
                return
            if _stop.is_set() or not wav:
                _send(connection, "kokoro stopped")
                return
            _send(connection, f"kokoro wav {len(wav)}")
            connection.sendall(wav)
            _send(connection, "kokoro done")


def _render(pipeline, text):
    pieces = []
    for result in pipeline(text, voice=VOICE, speed=1.0):
        if _stop.is_set():
            return b""
        audio = result.audio if hasattr(result, "audio") else result[2]
        if hasattr(audio, "detach"):
            audio = audio.detach().cpu().numpy()
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        if audio.size:
            pieces.append(audio)
    if not pieces:
        return b""
    buffer = io.BytesIO()
    sf.write(buffer, np.concatenate(pieces), SAMPLE_RATE, format="WAV")
    return buffer.getvalue()


def _read_line(connection):
    data = b""
    while b"\n" not in data:
        chunk = connection.recv(1)
        if not chunk:
            return None
        data += chunk
    return data.decode("utf-8")


def _send(connection, line):
    connection.sendall((line + "\n").encode("utf-8"))


if __name__ == "__main__":
    main()
