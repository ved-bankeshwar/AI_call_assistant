"""Voice page for the enquiry line.

    python server.py

Open http://127.0.0.1:8000. Tap the light and speak.
The browser sends a wav over the websocket. This file runs the same turn as app.py
and sends Kokoro's wav back. Each connection is one conversation.
"""

import asyncio
import tempfile
from pathlib import Path

from aiohttp import web

import app
import listen
import store
import talk

PORT = 8000

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Cedar and Pine</title>
<style>
  * { box-sizing: border-box; }
  html, body { height: 100%; margin: 0; background: #100e0c; overflow: hidden; }
  #ball {
    position: absolute;
    width: 180px;
    height: 180px;
    left: 50%;
    top: 50%;
    transform: translate(-50%, -50%);
    border-radius: 50%;
    cursor: pointer;
  }
  .halo {
    position: absolute;
    inset: -80%;
    border-radius: 50%;
    background: radial-gradient(circle, rgba(255, 214, 160, 0.72) 0%, rgba(255, 150, 70, 0.28) 46%, transparent 72%);
    filter: blur(12px);
    transform-origin: center;
  }
  .core {
    position: absolute;
    inset: 0;
    border-radius: 50%;
    overflow: hidden;
    background: radial-gradient(circle at 34% 30%, #fff6e4, #f0c27a 28%, #e07a3d 62%, #6e2c22 100%);
    box-shadow: inset -28px -32px 50px rgba(70, 16, 8, 0.5), 0 24px 70px rgba(0, 0, 0, 0.4);
  }
  .blob {
    position: absolute;
    border-radius: 50%;
    filter: blur(14px);
    mix-blend-mode: screen;
  }
  .a { width: 78%; height: 78%; background: #ffe6b0; left: 8%; top: 10%; animation: swim 3.6s ease-in-out infinite; }
  .b { width: 64%; height: 64%; background: #ff7a3c; left: 28%; top: 30%; animation: swim 4.8s ease-in-out infinite reverse; }
  .c { width: 28%; height: 28%; background: #fff; filter: blur(8px); left: 30%; top: 18%; }
  body.speak .a, body.speak .b { animation-duration: 0.9s; }
  body.think .a, body.think .b { animation-duration: 1.4s; }
  @keyframes swim {
    0% { transform: translate(0, 0) scale(1); }
    50% { transform: translate(22%, 18%) scale(1.25); }
    100% { transform: translate(0, 0) scale(1); }
  }
  #caption, #hint {
    position: fixed;
    left: 0;
    right: 0;
    text-align: center;
    color: #f4efe6;
    font-family: Georgia, "Times New Roman", serif;
  }
  #hint { top: 28px; font: 14px "Segoe UI", sans-serif; letter-spacing: 0.08em; color: #b7aa9a; }
  #caption { bottom: 42px; font-size: 20px; padding: 0 28px; }
</style>
</head>
<body>
<div id="hint">Tap the light</div>
<div id="ball" title="Tap to talk">
  <div class="halo"></div>
  <div class="core">
    <div class="blob a"></div>
    <div class="blob b"></div>
    <div class="blob c"></div>
  </div>
</div>
<div id="caption"></div>
<script>
const ball = document.getElementById("ball");
const hint = document.getElementById("hint");
const caption = document.getElementById("caption");
const RATE = 16000;
const socket = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
socket.binaryType = "arraybuffer";

const halo = document.querySelector(".halo");
let mode = "idle";
let ended = false;
let started = false;
let level = 0;
let ctx = null;
let processor = null;
let speaker = null;
let speakerMeter = null;
let chunks = [];
let preroll = [];
let heard = false;
let quiet = 0;
let hot = 0;
let barge = 0;

function frame(now) {
  let voice = level;
  if (mode === "speak" && speakerMeter) {
    const bins = new Uint8Array(speakerMeter.fftSize);
    speakerMeter.getByteTimeDomainData(bins);
    let sum = 0;
    for (let i = 0; i < bins.length; i++) {
      const v = (bins[i] - 128) / 128;
      sum += v * v;
    }
    voice = Math.sqrt(sum / bins.length);
  }
  const breathe = (Math.sin(now / 620) + 1) / 2;
  const lift = 0.72 + breathe * 0.7 + Math.min(voice, 0.5) * 1.4;
  halo.style.transform = "scale(" + lift + ")";
  requestAnimationFrame(frame);
}

requestAnimationFrame(frame);

function setMode(next) {
  mode = next;
  document.body.className = next === "idle" ? "" : next;
}

function rms(samples) {
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  return Math.sqrt(sum / samples.length);
}

function encodeWav(samples) {
  const bytes = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(bytes);
  function word(offset, text) {
    for (let i = 0; i < text.length; i++) view.setUint8(offset + i, text.charCodeAt(i));
  }
  word(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  word(8, "WAVE");
  word(12, "fmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true);
  view.setUint16(22, 1, true);
  view.setUint32(24, RATE, true);
  view.setUint32(28, RATE * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  word(36, "data");
  view.setUint32(40, samples.length * 2, true);
  let offset = 44;
  for (let i = 0; i < samples.length; i++) {
    const clamped = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }
  return bytes;
}

function downsample(input, inRate) {
  if (inRate === RATE) return input;
  const ratio = inRate / RATE;
  const length = Math.floor(input.length / ratio);
  const out = new Float32Array(length);
  for (let i = 0; i < length; i++) out[i] = input[Math.floor(i * ratio)];
  return out;
}

function takeSamples() {
  const kept = preroll.concat(chunks);
  let count = 0;
  for (let i = 0; i < kept.length; i++) count += kept[i].length;
  const joined = new Float32Array(count);
  let at = 0;
  for (let i = 0; i < kept.length; i++) {
    joined.set(kept[i], at);
    at += kept[i].length;
  }
  chunks = [];
  preroll = [];
  heard = false;
  quiet = 0;
  hot = 0;
  return downsample(joined, ctx.sampleRate);
}

function sendUtterance() {
  const samples = takeSamples();
  if (samples.length < RATE * 0.35) return;
  setMode("think");
  hint.textContent = "One moment";
  socket.send(encodeWav(samples));
}

function stopSpeaker() {
  if (!speaker) return;
  try { speaker.stop(); } catch (error) {}
  speaker = null;
  speakerMeter = null;
}

function beginListen() {
  if (ended) return;
  setMode("listen");
  hint.textContent = "Listening";
  chunks = [];
  heard = false;
  quiet = 0;
  hot = 0;
}

async function playWav(bytes) {
  const audio = await ctx.decodeAudioData(bytes.slice(0));
  stopSpeaker();
  const node = ctx.createBufferSource();
  const meter = ctx.createAnalyser();
  meter.fftSize = 1024;
  node.buffer = audio;
  node.connect(meter);
  meter.connect(ctx.destination);
  speaker = node;
  speakerMeter = meter;
  setMode("speak");
  hint.textContent = "";
  node.onended = () => {
    if (speaker !== node) return;
    speaker = null;
    speakerMeter = null;
    if (ended) setMode("idle");
    else beginListen();
  };
  node.start();
}

socket.onmessage = (event) => {
  if (typeof event.data !== "string") {
    playWav(event.data);
    return;
  }
  const message = JSON.parse(event.data);
  if (message.ready) return;
  if (message.empty) {
    beginListen();
    return;
  }
  if (message.error) {
    caption.textContent = message.error;
    beginListen();
    return;
  }
  if (message.you && message.reply === undefined) {
    caption.textContent = message.you;
    return;
  }
  caption.textContent = message.reply || "";
  if (message.stopped) {
    ended = true;
    hint.textContent = "Call ended";
    if (!message.audio) setMode("idle");
  } else if (!message.audio) {
    beginListen();
  }
};

socket.onclose = () => {
  if (!ended) hint.textContent = "Disconnected";
};

ball.addEventListener("click", async () => {
  if (started || ended || socket.readyState !== WebSocket.OPEN) return;
  hint.textContent = "Listening";
  try {
  ctx = new AudioContext();
  await ctx.resume();
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true }
  });
  started = true;
  const source = ctx.createMediaStreamSource(stream);
  const mute = ctx.createGain();
  mute.gain.value = 0;
  processor = ctx.createScriptProcessor(4096, 1, 1);
  source.connect(processor);
  processor.connect(mute);
  mute.connect(ctx.destination);
  beginListen();
  processor.onaudioprocess = (event) => {
    const input = event.inputBuffer.getChannelData(0);
    const energy = rms(input);
    level = energy;
    if (mode === "speak") {
      barge = energy > 0.09 ? barge + 1 : 0;
      if (barge > 4) {
        stopSpeaker();
        beginListen();
      }
      return;
    }
    if (mode !== "listen") return;
    const copy = new Float32Array(input);
    preroll.push(copy);
    if (preroll.length > 6) preroll.shift();
    if (energy > 0.02) {
      hot += 1;
      quiet = 0;
      if (!heard && hot >= 2) {
        heard = true;
        chunks = preroll.slice();
      } else if (heard) {
        chunks.push(copy);
      }
    } else if (heard) {
      quiet += input.length / ctx.sampleRate;
      chunks.push(copy);
      if (quiet > 1.15 || chunks.length > 80) sendUtterance();
    } else {
      hot = 0;
    }
  };
  } catch (error) {
    hint.textContent = "Tap the light";
    caption.textContent = "Allow the microphone, then tap the light again.";
  }
});
</script>
</body>
</html>
"""


def _transcribe(wav):
    handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    handle.write(wav)
    handle.close()
    path = Path(handle.name)
    try:
        return listen.transcribe_file(path)
    finally:
        path.unlink(missing_ok=True)


def _voice(reply):
    try:
        return talk.wav_for(reply)
    except Exception as error:
        print(f"voice skipped: {error}")
        return b""


def _finish(connection, conversation_id):
    store.end_conversation(connection, conversation_id)
    if connection is not None:
        connection.close()


async def index(_request):
    return web.Response(text=PAGE, content_type="text/html")


async def socket(request):
    """One browser, one conversation. A wav comes in. A reply wav goes out."""
    ws = web.WebSocketResponse(max_msg_size=8 * 1024 * 1024)
    await ws.prepare(request)
    connection = None
    conversation_id = None
    try:
        connection = await app.run_db(store.open_database)
        conversation_id = await app.run_db(store.start_conversation, connection)
        print(f"conversation {conversation_id}")
        await ws.send_json({"ready": True})
        async for message in ws:
            if message.type != web.WSMsgType.BINARY:
                break
            try:
                heard = await asyncio.to_thread(_transcribe, message.data)
                if not heard:
                    await ws.send_json({"empty": True})
                    continue
                print(f"you> {heard}")
                await ws.send_json({"you": heard})
                reply, stopped, audio = await app.one_turn(
                    heard, request.app["rows"], connection, conversation_id, voice=_voice
                )
            except Exception as error:
                print(f"turn failed: {type(error).__name__}")
                detail = str(error) if isinstance(error, RuntimeError) else "That could not be answered. Try again."
                await ws.send_json({"error": detail})
                continue
            await ws.send_json({
                "reply": reply,
                "stopped": stopped,
                "audio": bool(audio),
            })
            if audio:
                await ws.send_bytes(audio)
            if stopped:
                break
    finally:
        if conversation_id is not None:
            await app.run_db(_finish, connection, conversation_id)
    return ws


def main():
    rows = app.ready_rows()
    site = web.Application()
    site["rows"] = rows
    site.add_routes([web.get("/", index), web.get("/ws", socket)])
    print(f"Open http://127.0.0.1:{PORT}")
    web.run_app(site, host="0.0.0.0", port=PORT)


if __name__ == "__main__":
    main()
