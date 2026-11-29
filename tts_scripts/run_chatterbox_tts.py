"""Synthesize speech with Chatterbox and write a wav file.

Install: setup.bat   (this model lives in .venvs\\chatterbox)
Uses the built-in English voice. Pass --audio-prompt to clone a reference clip instead.
"""

import argparse
import sys

import tts_common


def main():
    parser = argparse.ArgumentParser(description="Run Chatterbox TTS")
    parser.add_argument("text", nargs="?", help="Text to speak. Defaults to sample_text.txt")
    parser.add_argument("-o", "--output", help="Output wav path")
    parser.add_argument("--text-file", help="Read the sentence from this file")
    parser.add_argument("--audio-prompt", help="Optional reference wav for voice cloning")
    parser.add_argument("--exaggeration", type=float, default=0.5)
    parser.add_argument("--cfg-weight", type=float, default=0.5)
    args = parser.parse_args()

    try:
        import numpy as np
        import soundfile as sf
        import torch
        from chatterbox.tts import ChatterboxTTS
    except ImportError as exc:
        raise SystemExit(
            "Chatterbox is not installed in this Python.\n"
            "Run tts_scripts\\setup.bat (it creates .venvs\\chatterbox).\n"
            f"Import error: {exc}"
        ) from exc

    text = tts_common.load_text(args.text, args.text_file)
    out = tts_common.prepare_output(args.output, "chatterbox.wav")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    print(f"Chatterbox | {device}")
    local = tts_common.CACHE / "chatterbox"
    weights = {
        "ve.safetensors": 1_000_000,
        "t3_cfg.safetensors": 2_000_000_000,
        "s3gen.safetensors": 1_000_000_000,
        "tokenizer.json": 1_000,
        "conds.pt": 1_000,
    }
    local_ready = all(
        (local / name).is_file() and (local / name).stat().st_size > minimum
        for name, minimum in weights.items()
    )

    with tts_common.Timer() as timer:
        if local_ready:
            print(f"Using local weights at {local}")
            model = ChatterboxTTS.from_local(local, device)
        else:
            print("Loading model (first run downloads the Chatterbox checkpoint)...")
            model = ChatterboxTTS.from_pretrained(device=device)
        kwargs = {
            "exaggeration": args.exaggeration,
            "cfg_weight": args.cfg_weight,
        }
        if args.audio_prompt:
            kwargs["audio_prompt_path"] = args.audio_prompt
        wav = model.generate(text, **kwargs)
        if hasattr(wav, "detach"):
            wav = wav.detach().cpu().float().numpy()
        wav = np.squeeze(np.asarray(wav))
        sf.write(str(out), wav, int(model.sr))

    voice = args.audio_prompt or "builtin"
    tts_common.finish("chatterbox", out, timer.seconds, voice, device)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
