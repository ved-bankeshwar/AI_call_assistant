"""Synthesize speech with Kokoro-82M and write a wav file.

Install: setup.bat   (or: pip install "kokoro>=0.9.4" soundfile)
"""

import argparse
import sys

import tts_common


def main():
    parser = argparse.ArgumentParser(description="Run Kokoro TTS")
    parser.add_argument("text", nargs="?", help="Text to speak. Defaults to sample_text.txt")
    parser.add_argument("-o", "--output", help="Output wav path")
    parser.add_argument("--text-file", help="Read the sentence from this file")
    parser.add_argument("--voice", default="af_heart", help="Kokoro voice id (default: af_heart)")
    parser.add_argument("--speed", type=float, default=1.0)
    args = parser.parse_args()

    try:
        import numpy as np
        import soundfile as sf
        from kokoro import KPipeline
    except ImportError as exc:
        raise SystemExit(
            "Kokoro is not installed in this Python.\n"
            "Run tts_scripts\\setup.bat, then tts_scripts\\run_all.bat\n"
            f"Import error: {exc}"
        ) from exc

    text = tts_common.load_text(args.text, args.text_file)
    out = tts_common.prepare_output(args.output, "kokoro.wav")
    device = tts_common.torch_device()
    print(f"Kokoro | voice {args.voice} | {device}")
    print("Loading model (first run downloads hexgrad/Kokoro-82M)...")

    with tts_common.Timer() as timer:
        pipeline = KPipeline(lang_code="a", repo_id="hexgrad/Kokoro-82M")
        pieces = []
        for result in pipeline(text, voice=args.voice, speed=args.speed):
            audio = result.audio if hasattr(result, "audio") else result[2]
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            audio = np.asarray(audio, dtype=np.float32).reshape(-1)
            if audio.size:
                pieces.append(audio)
        if not pieces:
            raise SystemExit("Kokoro returned no audio.")
        sf.write(str(out), np.concatenate(pieces), 24000)

    tts_common.finish("kokoro", out, timer.seconds, args.voice, device)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
