"""Synthesize speech with Qwen3-TTS CustomVoice and write a wav file.

Install: setup.bat   (or: pip install qwen-tts soundfile)
Uses the 0.6B model so it can run on CPU. Pass --model to try the 1.7B checkpoint.
"""

import argparse
import sys
from pathlib import Path

import tts_common

DEFAULT_MODEL = "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice"
CLONE_MODEL = "Qwen/Qwen3-TTS-12Hz-0.6B-Base"
LOCAL_MODEL = tts_common.CACHE / "qwen-model"


def resolve_model(requested: str) -> str:
    """Use the curl-downloaded copy when the Hugging Face download hung."""
    weights = LOCAL_MODEL / "model.safetensors"
    tokenizer = LOCAL_MODEL / "speech_tokenizer" / "model.safetensors"
    if (
        requested == DEFAULT_MODEL
        and weights.is_file()
        and weights.stat().st_size > 1_500_000_000
        and tokenizer.is_file()
        and tokenizer.stat().st_size > 600_000_000
    ):
        print(f"Using local weights at {LOCAL_MODEL}")
        return str(LOCAL_MODEL)
    return requested


def load_model(model_id, device):
    import torch
    from qwen_tts import Qwen3TTSModel

    dtype = torch.bfloat16 if device == "cuda" else torch.float32
    device_map = "cuda:0" if device == "cuda" else "cpu"
    print(f"Loading {model_id} on {device_map} ({dtype})...")
    kwargs = {"device_map": device_map, "dtype": dtype}
    try:
        return Qwen3TTSModel.from_pretrained(model_id, **kwargs)
    except TypeError:
        kwargs = {"device_map": device_map, "torch_dtype": dtype}
        return Qwen3TTSModel.from_pretrained(model_id, **kwargs)


def main():
    parser = argparse.ArgumentParser(description="Run Qwen3-TTS")
    parser.add_argument("text", nargs="?", help="Text to speak. Defaults to sample_text.txt")
    parser.add_argument("-o", "--output", help="Output wav path")
    parser.add_argument("--text-file", help="Read the sentence from this file")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--speaker", default="aiden", help="CustomVoice speaker (default: aiden)")
    parser.add_argument("--language", default="English")
    parser.add_argument("--ref-audio", help="Wav or audio file to clone. Switches to the Base model.")
    parser.add_argument("--ref-text", help="Transcript of --ref-audio. Required for a close clone.")
    args = parser.parse_args()

    try:
        import numpy as np
        import soundfile as sf
    except ImportError as exc:
        raise SystemExit(f"Missing dependency: {exc}\nRun tts_scripts\\setup.bat") from exc

    text = tts_common.load_text(args.text, args.text_file)
    cloning = bool(args.ref_audio)
    if cloning and not args.ref_text:
        raise SystemExit("Pass --ref-text with the words spoken in --ref-audio.")
    out = tts_common.prepare_output(args.output, "qwen_arnav.wav" if cloning else "qwen.wav")
    device = tts_common.torch_device()
    model_id = CLONE_MODEL if cloning else resolve_model(args.model)
    voice_label = Path(args.ref_audio).name if cloning else args.speaker
    print(f"Qwen3-TTS | {voice_label} | {device}")

    with tts_common.Timer() as timer:
        model = load_model(model_id, device)
        if cloning:
            wavs, sr = model.generate_voice_clone(
                text=text,
                language=args.language,
                ref_audio=args.ref_audio,
                ref_text=args.ref_text,
            )
        else:
            if hasattr(model, "get_supported_speakers"):
                speakers = list(model.get_supported_speakers())
                match = next((name for name in speakers if name.lower() == args.speaker.lower()), None)
                if match is None:
                    raise SystemExit(
                        f"Speaker {args.speaker!r} is not in this model. Choose one of: {', '.join(speakers)}"
                    )
                args.speaker = match
                voice_label = match
            wavs, sr = model.generate_custom_voice(
                text=text,
                language=args.language,
                speaker=args.speaker,
            )
        wav = np.squeeze(np.asarray(wavs[0] if isinstance(wavs, (list, tuple)) else wavs))
        sf.write(str(out), wav, sr)

    tts_common.finish("qwen_arnav" if cloning else "qwen", out, timer.seconds, voice_label, device)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
