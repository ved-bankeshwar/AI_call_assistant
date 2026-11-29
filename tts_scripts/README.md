# TTS comparison

Five local text-to-speech engines, one shared sentence, and a page to listen to them side by side.

| Script | Engine | What it uses by default |
| --- | --- | --- |
| `run_kokoro_tts.py` | [Kokoro-82M](https://github.com/hexgrad/kokoro) | voice `af_heart` |
| `run_piper_tts.py` | [Piper](https://github.com/OHF-Voice/piper1-gpl) | voice `en_US-lessac-high` |
| `run_qwen_tts.py` | [Qwen3-TTS](https://github.com/QwenLM/Qwen3-TTS) 0.6B CustomVoice | speaker `aiden` |
| `run_chatterbox_tts.py` | [Chatterbox](https://github.com/resemble-ai/chatterbox) | built-in English voice |
| `run_f5_tts.py` | [F5-TTS](https://github.com/SWivid/F5-TTS) v1 Base | clones `ref/basic_ref_en.wav` |

The spoken sentence is in `sample_text.txt`.

## Setup

This machine has no NVIDIA GPU, so setup installs the CPU build of PyTorch. Model files go in `tts_scripts\.cache` (on D:), not the user cache on C:.

```bat
setup.bat
run_all.bat
```

Then open `compare.html` and play the five clips. The wav files are in `outputs\`.

`setup.bat` needs Python 3.10–3.12. Kokoro does not install on 3.13. The first run downloads several gigabytes of weights. Qwen, Chatterbox, and F5 are slow on CPU; Piper and Kokoro finish first.

## Run one model

From `tts_scripts`, after setup:

```bat
.venvs\tts\Scripts\python.exe run_kokoro_tts.py
.venvs\tts\Scripts\python.exe run_piper_tts.py
.venvs\tts\Scripts\python.exe run_qwen_tts.py
.venvs\chatterbox\Scripts\python.exe run_chatterbox_tts.py
.venvs\tts\Scripts\python.exe run_f5_tts.py
```

Pass your own sentence as the first argument. `-o` sets the wav path.

```bat
.venvs\tts\Scripts\python.exe run_kokoro_tts.py "Hello from Kokoro." -o outputs\hello_kokoro.wav
```

Useful flags: `--voice` (Kokoro and Piper), `--speaker` (Qwen), `--audio-prompt` (Chatterbox clone), `--ref-audio` and `--ref-text` (F5 clone), `--nfe-step` (F5 quality vs speed, default 32).

## Licenses

Kokoro and Qwen3-TTS weights are Apache-2.0. Piper's code is GPL-3.0. Chatterbox is MIT. F5-TTS code is MIT and the pretrained weights are CC-BY-NC-4.0, so that clip is not for a commercial product. Confirm each model card before you ship one.
