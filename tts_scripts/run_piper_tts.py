"""Synthesize speech with Piper and write a wav file.

Install: setup.bat   (or: pip install piper-tts)
The voice file is downloaded on first run.
"""

import argparse
import subprocess
import sys
import wave

import tts_common

VOICE_DIR = tts_common.CACHE / "piper-voices"


def _download(voice: str) -> None:
    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    help_text = subprocess.check_output(
        [sys.executable, "-m", "piper.download_voices", "--help"],
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    cmd = [sys.executable, "-m", "piper.download_voices", voice]
    if "--data-dir" in help_text:
        cmd += ["--data-dir", str(VOICE_DIR)]
    elif "--download-dir" in help_text:
        cmd += ["--download-dir", str(VOICE_DIR)]
        subprocess.check_call(cmd)
        return
    else:
        subprocess.check_call(cmd, cwd=VOICE_DIR)
        return
    subprocess.check_call(cmd)


def ensure_voice(voice: str):
    found = list(VOICE_DIR.rglob(f"{voice}.onnx")) if VOICE_DIR.exists() else []
    if not found:
        print(f"Downloading Piper voice {voice}...")
        _download(voice)
        found = list(VOICE_DIR.rglob(f"{voice}.onnx"))
    if not found:
        raise SystemExit(f"Could not find {voice}.onnx under {VOICE_DIR}")
    return found[0]


def synthesize(voice_path, text, out_path) -> None:
    from piper import PiperVoice

    voice = PiperVoice.load(str(voice_path))
    with wave.open(str(out_path), "wb") as wav_file:
        if hasattr(voice, "synthesize_wav"):
            voice.synthesize_wav(text, wav_file)
        else:
            voice.synthesize(text, wav_file)


def main():
    parser = argparse.ArgumentParser(description="Run Piper TTS")
    parser.add_argument("text", nargs="?", help="Text to speak. Defaults to sample_text.txt")
    parser.add_argument("-o", "--output", help="Output wav path")
    parser.add_argument("--text-file", help="Read the sentence from this file")
    parser.add_argument(
        "--voice",
        default="en_US-lessac-high",
        help="Piper voice name (default: en_US-lessac-high)",
    )
    args = parser.parse_args()

    try:
        import piper  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "Piper is not installed in this Python.\n"
            "Run tts_scripts\\setup.bat, then tts_scripts\\run_all.bat\n"
            f"Import error: {exc}"
        ) from exc

    text = tts_common.load_text(args.text, args.text_file)
    out = tts_common.prepare_output(args.output, "piper.wav")
    print(f"Piper | voice {args.voice}")

    with tts_common.Timer() as timer:
        try:
            onnx = ensure_voice(args.voice)
        except subprocess.CalledProcessError:
            if args.voice != "en_US-lessac-medium":
                print(f"{args.voice} failed to download. Falling back to en_US-lessac-medium.")
                args.voice = "en_US-lessac-medium"
                onnx = ensure_voice(args.voice)
            else:
                raise
        synthesize(onnx, text, out)

    tts_common.finish("piper", out, timer.seconds, args.voice, "cpu")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
