"""Homestay enquiry line.

    python app.py
    python app.py --wav breakfast.wav
    python app.py --mic
    python app.py --embed
    python sample_workbook.py
    python test_phase1.py
    python test_phase2.py

The guest types a question. Booking, a hold, or a payment is handed to the owner.
Jev decides when the guest is ending the call.
Facts, questions, templates, and vectors come from homestay.xlsx. Keys come from .env.
"""

import asyncio
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import decide
import listen
import sample_workbook
import talk
import search
import speak
import store

_DB = ThreadPoolExecutor(max_workers=1, thread_name_prefix="db")

ROOT = Path(__file__).resolve().parent
WORKBOOK = ROOT / "homestay.xlsx"
ENV_FILE = ROOT / ".env"

HANDOFF = (
    "I can answer questions about the stay. I can't make the booking. "
    "The owner will call you back about that."
)
UNSURE = "I don't have that written down. The owner will call you back."
SMALL_TALK = "You're welcome. What would you like to know about the stay?"
SORRY = "Sorry, go ahead."
MISSING_NIGHTS = "I don't have those nights written down. The owner will call you back."
GOODBYE = "Okay, I'll stop here."


def load_env():
    if not ENV_FILE.is_file():
        return
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        text = line.strip()
        if not text or text.startswith("#") or "=" not in text:
            continue
        key, value = text.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def guess_language(text):
    """Tag the script, for the transcript.

    Devanagari alone is Hindi. Devanagari mixed with Latin letters is Hinglish.
    A line in Latin letters is tagged English. That includes Hinglish written
    with Hindi words in the English alphabet, such as "kya pets allowed hain".
    Phase 1 does not try to tell that apart from English.
    """
    devanagari = any("\u0900" <= char <= "\u097f" for char in text)
    latin = any("a" <= char.lower() <= "z" for char in text)
    if devanagari and latin:
        return "hinglish"
    if devanagari:
        return "hindi"
    return "english"


async def run_db(fn, *args):
    """Database work stays on one thread. The connection is not safe to share."""
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(_DB, partial(fn, *args))


async def one_turn(guest_text, rows, connection, conversation_id, voice=None):
    """Save the line, ask Jev, and embed the line at the same time.

    voice, when given, runs beside the reply save. It receives the reply.
    Returns the reply, whether the call ended, and whatever voice returned.
    """
    language = guess_language(guest_text)
    turn_index, (booking, leaving), vector = await asyncio.gather(
        run_db(store.save_turn, connection, conversation_id, "user", guest_text, language, None),
        decide.opening(guest_text),
        asyncio.to_thread(search.embed_sentence, guest_text),
    )

    if booking:
        print("(booking, escalation)")
        audio = await _speak_saved(
            voice,
            HANDOFF,
            _save_booking(connection, conversation_id, turn_index, language),
        )
        return HANDOFF, False, audio

    if leaving:
        print("(stop)")
        audio = await _speak_saved(
            voice,
            GOODBYE,
            _save_goodbye(connection, conversation_id),
        )
        return GOODBYE, True, audio

    found = search.nearest_rows(rows, guest_text, vector=vector)
    reviewed = False
    if not found["confident"]:
        row = found["rows"][0] if found["rows"] else None
        preview = search.fill_template(row) if row else ""
        in_review = search.SIMILARITY_REVIEW <= found["score"] < search.SIMILARITY_FLOOR
        checks = [
            decide.is_small_talk(guest_text),
            _history(guest_text, connection, conversation_id),
        ]
        if in_review:
            checks.append(decide.answers_guest(guest_text, preview))
        done = await asyncio.gather(*checks)
        small_talk, history = done[0], done[1]
        if small_talk:
            reply = await asyncio.to_thread(speak.chat, guest_text, history) or SMALL_TALK
            print(f"({found['score']:.2f}, small talk)")
            audio = await _speak_saved(voice, reply, _save_agent(connection, conversation_id, reply, language, "gemini"))
            return reply, False, audio
        if not in_review or not done[2]:
            why = "below floor" if not in_review else "review no"
            print(f"({found['score']:.2f}, {why})")
            audio = await _speak_saved(voice, UNSURE, _save_agent(connection, conversation_id, UNSURE, language, "unsure"))
            return UNSURE, False, audio
        reviewed = True

    picked = found["rows"]
    if picked and picked[0].get("sheet") == "dates" and search.named_nights(guest_text):
        # The vector says this is about nights. The date parser picks which ones,
        # including a row that sat just under the floor.
        dates = [row for row in rows if row.get("sheet") == "dates"]
        picked = search.keep_named_nights(dates, guest_text)
    if not picked:
        print(f"({found['score']:.2f}, nights not in the file)")
        audio = await _speak_saved(
            voice,
            MISSING_NIGHTS,
            _save_agent(connection, conversation_id, MISSING_NIGHTS, language, "unsure"),
        )
        return MISSING_NIGHTS, False, audio

    sentence = search.speak_rows(picked)
    wording, history = await asyncio.gather(
        decide.wording_ok(guest_text, sentence),
        _history(guest_text, connection, conversation_id),
    )
    if wording:
        reply, source = sentence, "template"
    else:
        rewritten = await asyncio.to_thread(speak.rewrite, guest_text, sentence, picked, history)
        if rewritten and search.keeps_nights(rewritten, picked):
            reply, source = rewritten, "gemini"
        else:
            reply, source = sentence, "template"
    note = f"{source}, review" if reviewed else source
    print(f"({picked[0].get('sheet')}, {found['score']:.2f}, {note})")
    audio = await _speak_saved(voice, reply, _save_agent(connection, conversation_id, reply, language, source))
    return reply, False, audio


async def _save_booking(connection, conversation_id, turn_index, language):
    await run_db(store.save_escalation, connection, conversation_id, turn_index)
    await run_db(store.save_turn, connection, conversation_id, "agent", HANDOFF, language, "escalation")


async def _save_goodbye(connection, conversation_id):
    await run_db(store.save_turn, connection, conversation_id, "agent", GOODBYE, "english", "template")
    await run_db(store.end_conversation, connection, conversation_id)


async def _save_agent(connection, conversation_id, reply, language, source):
    await run_db(store.save_turn, connection, conversation_id, "agent", reply, language, source)


async def _speak_saved(voice, reply, saving):
    """Play or render the reply while the database write finishes."""
    if voice is None:
        await saving
        return None
    audio, _saved = await asyncio.gather(asyncio.to_thread(voice, reply), saving)
    return audio


async def _history(guest_text, connection, conversation_id):
    """Saved lines, including the current one. The current line alone when nothing was saved."""
    saved = await run_db(store.transcript, connection, conversation_id)
    if saved:
        return saved
    return f"Guest: {guest_text}"


def _speak_and_listen(reply):
    """Play the reply. If the guest talks, stop the voice and return their words."""
    finished = threading.Event()

    def run_voice():
        try:
            talk.play(reply)
        except Exception as error:
            print(f"voice skipped: {error}")
        finally:
            finished.set()

    threading.Thread(target=run_voice, daemon=True).start()
    return listen.listen_over(finished, talk.stop).strip()


def _speak(reply):
    print(f"agent> {reply}")
    try:
        talk.play(reply)
    except Exception as error:
        print(f"voice skipped: {error}")


def ensure_workbook():
    """Write the sample when the file is missing or still the old sheet without templates."""
    if WORKBOOK.is_file() and any(row.get("template") for row in search.load_rows(WORKBOOK)):
        return
    sample_workbook.build(WORKBOOK)
    print(f"wrote {WORKBOOK.name}")


async def speak_turn(guest_text, rows, connection, conversation_id):
    """Print one guest line and the reply. Returns whether the call has ended."""
    print(f"you> {guest_text}")
    _reply, stopped, _audio = await one_turn(guest_text, rows, connection, conversation_id, voice=_speak)
    return stopped


async def run_wav(wav_path, rows):
    """One file. Silence does not open a conversation."""
    guest_text = (await asyncio.to_thread(listen.transcribe_file, wav_path)).strip()
    if not guest_text:
        print("silent, no turn")
        return
    connection = await run_db(store.open_database)
    conversation_id = await run_db(store.start_conversation, connection)
    print(f"conversation {conversation_id}")
    try:
        await speak_turn(guest_text, rows, connection, conversation_id)
    finally:
        if connection is not None:
            await run_db(connection.close)


async def run_mic(rows):
    """The microphone stays open, including while a reply is playing."""
    connection = None
    conversation_id = None
    pending = None
    print("Listening. You can talk over the reply. Say goodbye to end.")
    try:
        while True:
            if pending is None:
                print("listening...")
                guest_text = (await asyncio.to_thread(listen.transcribe_mic)).strip()
                if not guest_text:
                    print("silent, no turn")
                    continue
            else:
                guest_text = pending
                pending = None
            if conversation_id is None:
                connection = await run_db(store.open_database)
                conversation_id = await run_db(store.start_conversation, connection)
                print(f"conversation {conversation_id}")
            print(f"you> {guest_text}")
            reply, stopped, _audio = await one_turn(guest_text, rows, connection, conversation_id)
            print(f"agent> {reply}")
            overlap = await asyncio.to_thread(_speak_and_listen, reply)
            if overlap:
                kind = decide.label_utterance(overlap)
                print(f"(barge-in, {kind})")
                if kind == "interference":
                    print(f"agent> {SORRY}")
                    try:
                        talk.play(SORRY)
                    except Exception as error:
                        print(f"voice skipped: {error}")
                else:
                    pending = overlap
                    continue
            if stopped:
                break
    except KeyboardInterrupt:
        if conversation_id is not None:
            await run_db(store.end_conversation, connection, conversation_id)
            print(f"\nended {conversation_id}")
    finally:
        if connection is not None:
            await run_db(connection.close)


def ready_rows():
    load_env()
    sys.stdout.reconfigure(encoding="utf-8")
    ensure_workbook()
    if search.vectors_missing(WORKBOOK):
        raise SystemExit("Questions have no vectors yet. Run: python app.py --embed")
    return search.load_rows(WORKBOOK)


async def main():
    load_env()
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    ensure_workbook()
    if search.vectors_missing(WORKBOOK):
        raise SystemExit("Questions have no vectors yet. Run: python app.py --embed")
    rows = search.load_rows(WORKBOOK)
    connection = await run_db(store.open_database)
    conversation_id = await run_db(store.start_conversation, connection)
    print(f"conversation {conversation_id}")
    print("Ask about the homestay. Say goodbye to end.")
    try:
        while True:
            guest_text = (await asyncio.to_thread(input, "you> ")).strip()
            if not guest_text:
                continue
            _reply, stopped, _audio = await one_turn(
                guest_text, rows, connection, conversation_id, voice=_speak
            )
            if stopped:
                break
    except KeyboardInterrupt:
        await run_db(store.end_conversation, connection, conversation_id)
        print(f"\nended {conversation_id}")
    finally:
        if connection is not None:
            await run_db(connection.close)


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--wav":
        asyncio.run(run_wav(sys.argv[2], ready_rows()))
    elif len(sys.argv) > 1 and sys.argv[1] == "--mic":
        asyncio.run(run_mic(ready_rows()))
    elif len(sys.argv) > 1 and sys.argv[1] == "--embed":
        load_env()
        ensure_workbook()
        count = search.store_vectors(WORKBOOK)
        print(f"wrote {count} vectors into {WORKBOOK.name}")
    elif len(sys.argv) > 2 and sys.argv[1] == "--show":
        load_env()
        store.show_conversation(sys.argv[2])
    else:
        asyncio.run(main())
