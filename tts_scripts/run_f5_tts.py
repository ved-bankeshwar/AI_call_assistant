"""Clone a reference voice with F5-TTS and write a wav file.

Install: setup.bat   (or: pip install f5-tts soundfile)
F5-TTS needs a reference clip. With no arguments this uses the official
English demo clip and its transcript.
"""

import argparse
import inspect
import shutil
import sys
import urllib.request
from pathlib import Path

import tts_common

REF_TEXT = "Some call me nature, others call me mother nature."
REF_URL = (
    "https://github.com/SWivid/F5-TTS/raw/main/src/f5_tts/infer/examples/basic/basic_ref_en.wav"
)
REF_PATH = tts_common.ROOT / "ref" / "basic_ref_en.wav"
LOCAL_CKPT = tts_common.CACHE / "f5" / "model_1250000.safetensors"


def bundled_reference():
    try:
        from importlib.resources import as_file, files
    except ImportError:
        return None
    try:
        source = files("f5_tts").joinpath("infer/examples/basic/basic_ref_en.wav")
    except (ModuleNotFoundError, TypeError):
        return None
    try:
        with as_file(source) as path:
            if Path(path).is_file():
                return Path(path)
    except (FileNotFoundError, OSError):
        return None
    return None


def ensure_reference() -> Path:
    if REF_PATH.is_file() and REF_PATH.stat().st_size > 1000:
        return REF_PATH
    REF_PATH.parent.mkdir(parents=True, exist_ok=True)
    bundled = bundled_reference()
    if bundled is not None:
        shutil.copyfile(bundled, REF_PATH)
        return REF_PATH
    print(f"Downloading F5 reference clip to {REF_PATH}...")
    urllib.request.urlretrieve(REF_URL, REF_PATH)
    return REF_PATH


def build_model(device):
    from f5_tts.api import F5TTS

    sig = inspect.signature(F5TTS)
    kwargs = {}
    if "model" in sig.parameters:
        kwargs["model"] = "F5TTS_v1_Base"
    if "ckpt_file" in sig.parameters and LOCAL_CKPT.is_file() and LOCAL_CKPT.stat().st_size > 1_200_000_000:
        kwargs["ckpt_file"] = str(LOCAL_CKPT)
        print(f"Using local checkpoint {LOCAL_CKPT}")
    if "device" in sig.parameters:
        kwargs["device"] = device
    print(f"Loading F5-TTS {kwargs or '(package defaults)'}...")
    return F5TTS(**kwargs)


def infer(model, ref_audio, ref_text, gen_text, out_path, nfe_step):
    names = inspect.signature(model.infer).parameters
    kwargs = {}
    if "ref_file" in names:
        kwargs["ref_file"] = str(ref_audio)
    elif "ref_audio" in names:
        kwargs["ref_audio"] = str(ref_audio)
    else:
        raise SystemExit(f"Unrecognized F5 infer() arguments: {list(names)}")
    if "ref_text" in names:
        kwargs["ref_text"] = ref_text
    if "gen_text" in names:
        kwargs["gen_text"] = gen_text
    elif "text" in names:
        kwargs["text"] = gen_text
    if "nfe_step" in names:
        kwargs["nfe_step"] = nfe_step
    if "file_wave" in names:
        kwargs["file_wave"] = str(out_path)
    result = model.infer(**kwargs)
    if out_path.is_file():
        return
    import numpy as np
    import soundfile as sf

    wav, sr = result[0], result[1]
    sf.write(str(out_path), np.squeeze(np.asarray(wav)), sr)


def use_soundfile_for_torchaudio():
    """F5 reads the reference clip with torchaudio, which needs FFmpeg DLLs."""
    import numpy as np
    import soundfile as sf
    import torch
    import torchaudio

    def load(uri, *args, **kwargs):
        audio, sample_rate = sf.read(str(uri), always_2d=True, dtype="float32")
        return torch.from_numpy(np.ascontiguousarray(audio.T)), sample_rate

    torchaudio.load = load


def main():
    parser = argparse.ArgumentParser(description="Run F5-TTS")
    parser.add_argument("text", nargs="?", help="Text to speak. Defaults to sample_text.txt")
    parser.add_argument("-o", "--output", help="Output wav path")
    parser.add_argument("--text-file", help="Read the sentence from this file")
    parser.add_argument("--ref-audio", help="Reference wav to clone")
    parser.add_argument("--ref-text", help="Transcript of --ref-audio")
    parser.add_argument("--nfe-step", type=int, default=32, help="Denoising steps (default: 32)")
    args = parser.parse_args()

    try:
        import f5_tts  # noqa: F401
    except ImportError as exc:
        raise SystemExit(
            "F5-TTS is not installed in this Python.\n"
            "Run tts_scripts\\setup.bat\n"
            f"Import error: {exc}"
        ) from exc

    use_soundfile_for_torchaudio()
    text = tts_common.load_text(args.text, args.text_file)
    out = tts_common.prepare_output(args.output, "f5.wav")
    device = tts_common.torch_device()
    if args.ref_audio:
        ref_audio = args.ref_audio
        ref_text = args.ref_text
        if not ref_text:
            raise SystemExit("Pass --ref-text with the transcript of --ref-audio.")
    else:
        ref_audio = str(ensure_reference())
        ref_text = REF_TEXT

    print(f"F5-TTS | {device} | nfe_step {args.nfe_step}")
    print(f"Reference: {ref_audio}")

    with tts_common.Timer() as timer:
        model = build_model(device)
        infer(model, ref_audio, ref_text, text, out, args.nfe_step)

    tts_common.finish("f5", out, timer.seconds, Path(ref_audio).name, device)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
