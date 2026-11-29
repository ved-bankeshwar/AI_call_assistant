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

import os
import sys
from pathlib import Path

import decide
import listen
import sample_workbook
import search
import speak
import store

ROOT = Path(__file__).resolve().parent
WORKBOOK = ROOT / "homestay.xlsx"
ENV_FILE = ROOT / ".env"

HANDOFF = (
    "I can answer questions about the stay. I can't make the booking. "
    "The owner will call you back about that."
)
UNSURE = "I don't have that written down. The owner will call you back."
SMALL_TALK = "You're welcome. What would you like to know about the stay?"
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


def one_turn(guest_text, rows, connection, conversation_id):
    """Save the line. A booking goes to the owner. Jev decides if the guest is leaving.

    Returns the reply and whether the conversation has ended.
    """
    language = guess_language(guest_text)
    turn_index = store.save_turn(connection, conversation_id, "user", guest_text, language, None)

    if decide.is_booking(guest_text):
        store.save_escalation(connection, conversation_id, turn_index)
        store.save_turn(connection, conversation_id, "agent", HANDOFF, language, "escalation")
        print("(booking, escalation)")
        return HANDOFF, False

    if decide.wants_stop(guest_text):
        store.save_turn(connection, conversation_id, "agent", GOODBYE, "english", "template")
        store.end_conversation(connection, conversation_id)
        print("(stop)")
        return GOODBYE, True

    found = search.nearest_rows(rows, guest_text)
    reviewed = False
    if not found["confident"]:
        if decide.is_small_talk(guest_text):
            reply = speak.chat(guest_text, _history(guest_text, connection, conversation_id)) or SMALL_TALK
            store.save_turn(connection, conversation_id, "agent", reply, language, "gemini")
            print(f"({found['score']:.2f}, small talk)")
            return reply, False
        row = found["rows"][0] if found["rows"] else None
        preview = search.fill_template(row) if row else ""
        in_review = search.SIMILARITY_REVIEW <= found["score"] < search.SIMILARITY_FLOOR
        if not in_review or not decide.answers_guest(guest_text, preview):
            store.save_turn(connection, conversation_id, "agent", UNSURE, language, "unsure")
            why = "below floor" if not in_review else "review no"
            print(f"({found['score']:.2f}, {why})")
            return UNSURE, False
        reviewed = True

    picked = found["rows"]
    if picked and picked[0].get("sheet") == "dates" and search.named_nights(guest_text):
        # The vector says this is about nights. The date parser picks which ones,
        # including a row that sat just under the floor.
        dates = [row for row in rows if row.get("sheet") == "dates"]
        picked = search.keep_named_nights(dates, guest_text)
    if not picked:
        store.save_turn(connection, conversation_id, "agent", MISSING_NIGHTS, language, "unsure")
        print(f"({found['score']:.2f}, nights not in the file)")
        return MISSING_NIGHTS, False

    sentence = search.speak_rows(picked)
    if decide.wording_ok(guest_text, sentence):
        reply, source = sentence, "template"
    else:
        rewritten = speak.rewrite(guest_text, sentence, picked, _history(guest_text, connection, conversation_id))
        if rewritten and search.keeps_nights(rewritten, picked):
            reply, source = rewritten, "gemini"
        else:
            reply, source = sentence, "template"
    store.save_turn(connection, conversation_id, "agent", reply, language, source)
    note = f"{source}, review" if reviewed else source
    print(f"({picked[0].get('sheet')}, {found['score']:.2f}, {note})")
    return reply, False


def _history(guest_text, connection, conversation_id):
    """Saved lines, including the current one. The current line alone when nothing was saved."""
    saved = store.transcript(connection, conversation_id)
    if saved:
        return saved
    return f"Guest: {guest_text}"


def ensure_workbook():
    """Write the sample when the file is missing or still the old sheet without templates."""
    if WORKBOOK.is_file() and any(row.get("template") for row in search.load_rows(WORKBOOK)):
        return
    sample_workbook.build(WORKBOOK)
    print(f"wrote {WORKBOOK.name}")


def speak_turn(guest_text, rows, connection, conversation_id):
    """Print one guest line and the reply. Returns whether the call has ended."""
    print(f"you> {guest_text}")
    reply, stopped = one_turn(guest_text, rows, connection, conversation_id)
    print(f"agent> {reply}")
    return stopped


def run_wav(wav_path, rows):
    """One file. Silence does not open a conversation."""
    guest_text = listen.transcribe_file(wav_path).strip()
    if not guest_text:
        print("silent, no turn")
        return
    connection = store.open_database()
    conversation_id = store.start_conversation(connection)
    print(f"conversation {conversation_id}")
    try:
        speak_turn(guest_text, rows, connection, conversation_id)
    finally:
        if connection is not None:
            connection.close()


def run_mic(rows):
    """One sentence at a time from the microphone, until the guest says goodbye."""
    connection = None
    conversation_id = None
    print("Listening. Speak when you see the prompt, then pause. Say goodbye to end.")
    try:
        while True:
            print("listening...")
            guest_text = listen.transcribe_mic().strip()
            if not guest_text:
                print("silent, no turn")
                continue
            if conversation_id is None:
                connection = store.open_database()
                conversation_id = store.start_conversation(connection)
                print(f"conversation {conversation_id}")
            if speak_turn(guest_text, rows, connection, conversation_id):
                break
    except KeyboardInterrupt:
        if conversation_id is not None:
            store.end_conversation(connection, conversation_id)
            print(f"\nended {conversation_id}")
    finally:
        if connection is not None:
            connection.close()


def ready_rows():
    load_env()
    sys.stdout.reconfigure(encoding="utf-8")
    ensure_workbook()
    if search.vectors_missing(WORKBOOK):
        raise SystemExit("Questions have no vectors yet. Run: python app.py --embed")
    return search.load_rows(WORKBOOK)


def main():
    load_env()
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.reconfigure(encoding="utf-8")
    ensure_workbook()
    if search.vectors_missing(WORKBOOK):
        raise SystemExit("Questions have no vectors yet. Run: python app.py --embed")
    rows = search.load_rows(WORKBOOK)
    connection = store.open_database()
    conversation_id = store.start_conversation(connection)
    print(f"conversation {conversation_id}")
    print("Ask about the homestay. Say goodbye to end.")
    try:
        while True:
            guest_text = input("you> ").strip()
            if not guest_text:
                continue
            reply, stopped = one_turn(guest_text, rows, connection, conversation_id)
            print(f"agent> {reply}")
            if stopped:
                break
    except KeyboardInterrupt:
        store.end_conversation(connection, conversation_id)
        print(f"\nended {conversation_id}")
    finally:
        if connection is not None:
            connection.close()


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--wav":
        run_wav(sys.argv[2], ready_rows())
    elif len(sys.argv) > 1 and sys.argv[1] == "--mic":
        run_mic(ready_rows())
    elif len(sys.argv) > 1 and sys.argv[1] == "--embed":
        load_env()
        ensure_workbook()
        count = search.store_vectors(WORKBOOK)
        print(f"wrote {count} vectors into {WORKBOOK.name}")
    elif len(sys.argv) > 2 and sys.argv[1] == "--show":
        load_env()
        store.show_conversation(sys.argv[2])
    else:
        main()
