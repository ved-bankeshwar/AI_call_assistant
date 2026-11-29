# Homestay enquiry line

A guest speaks. The software answers questions about one homestay. It does not book a room, hold a room, or take payment. The owner keeps every fact in `homestay.xlsx`, including which nights are free. The guest only uses voice. A phone call comes later. This laptop build still takes typed lines. The turn below is the one the voice path uses.

The old `llm/` and `tts_scripts/` folders are earlier experiments. This app does not use them.

The code stays easy to read. One file owns one step of the turn, with short functions and plain variable names. It does not need to be clever or heavily optimized. The hot path still has to feel quick: the vectors are already in the Excel file, and a template is spoken as soon as Jev says the sentence is fine. Before the search, Jev decides whether the line is a booking and whether the guest is leaving. If either call fails, the line stays a question and the call continues.

The platform ships in Docker. Postgres is one container. The turn, MiniLM, Kokoro, and the Arnav voice are the other. The Excel file is mounted in, so the owner still edits it on the host. Wispr stays on the desktop, because it owns the microphone.

## One turn

```
guest voice
  -> text
  -> save the guest line
  -> booking? save an escalation, say the owner will call back
  -> Jev: is the guest leaving? say goodbye and end the call
  -> embed the guest sentence
  -> nearest Excel rows by similarity
  -> dates question: keep only the nights they named
  -> fill that row's answer template from the cells
  -> Jev: does this sentence sound like a natural reply?
  -> yes: speak the template
  -> no: Gemini rewrites the wording from those same cells
  -> save the reply
  -> speak it
```

Wispr or Sarvam turns the voice into text. Jev sees the current line. Gemini sees the saved conversation, which already includes that line. The reply is spoken at the end. The transcript stores the words, not the audio.

The language stored on the turn is a script check, not a real language detector. Devanagari alone is tagged Hindi. Devanagari mixed with Latin letters is tagged Hinglish. A line in Latin letters is tagged English, including Hinglish written with Hindi words in the English alphabet, such as "kya pets allowed hain". Phase 1 does not try to tell that apart from English. Hindi and Hinglish replies wait for Sarvam.

The guest line is saved first, before the search. If a later step fails, the question is still in the transcript.

A booking is a Jev question, asked before the search. "Book it" and "hold the room" are bookings. "Can I get lunch and dinner if I pay for it?", "what is the price", and "is the room booked on 6 December" are questions. A booking never reaches a template and never reaches Gemini, so nothing can sound like a confirmed stay. The conversation continues. The guest can ask another question. If Jev is down, the line stays a question.

Ending the call is a Jev question, not a list of words. After the booking check, and before the search, Jev is asked whether the guest is saying goodbye. If Jev is down, the call continues. The guest can still leave with Ctrl+C.

## Finding the row

Each fact is one row: pets, the pool, Abbey Falls, the Garden room price, one room on one night. Beside the owner's columns, the row has two more: `questions` and `vector`.

`questions` is the ways a guest might ask. "Can we bring a dog?", "Are pets allowed?", and "कुत्ता ले के आ सकते हैं?" all sit on the pets row. `vector` is computed from those questions by a small local embedding model.

The vectors are built while nobody is on the line, and written into the Excel file. When the owner edits the file, the vectors are rebuilt before the next call. During a call the only new vector is the guest's sentence. It is compared with the stored ones. That is a few dozen dot products.

The search always returns the nearest rows, with a score, so the next step is not handed an empty sheet. The score has a floor.

- At or above 0.45, the row is the answer. Its template is filled.
- From 0.35 up to 0.45, Jev is shown that filled row and asked if it answers the guest. Yes, and the row is spoken. No, or a failed call, and the owner calls back. "Will I get lunch if I pay for it?" sits here, on the right food row. "Book me a flight to Bangalore" also sits here, on the airport pickup row, and Jev should refuse it.
- Below 0.35, Jev is asked if the line is only small talk. Thanks, a greeting, or "how are you" gets one short sentence from Gemini. Anything else, including "what is the capital of France?", gets the owner-callback line. A failed call uses that same line.

No second model picks the topic. Jev decides a booking before the search. When the nearest rows are on `dates`, `named_nights` reads nights out of the sentence and drops the other nights. It only understands a day number next to an English month name: "5 December", "December 5", "5th of December 2026", "2026-12-05", and "5 to 7 December". A range is the stay, so the end date is checkout and is left out. "5 to 7 December" keeps the 5th and the 6th. One named date keeps that night.

It does not understand "Friday to Sunday", "this weekend", "tomorrow", "the fifth of December", "December 5 to 7", "5/12", or Hindi. "December 5 to 7" is read as the 5th only, because the month sits on the first date. A dates question it cannot read keeps the nearest `dates` rows as they are. Those nights are spoken as one sentence per room, with the day and month kept. If a rewrite drops a night, that sentence is spoken instead.

## Templates, then Jev, then Gemini

Each row has an answer template with blanks filled from its own cells. The pets row can be: "Pets are allowed only in the {room}. {detail}." Filled, that is a sentence with no model in it. The pool row's template includes the owner's pitch, because that row has highlight `yes`.

Jev does not write the sentence. After a template is filled it answers one question: does this sentence sound like something you would say out loud, and does it answer what the guest just asked?

- If yes, that sentence is spoken.
- If the blanks made it clumsy, or the row only half-matches, Jev says no. Gemini rewrites the wording from those same cells. Gemini does not fetch a new fact and does not confirm a booking.

If Jev or Gemini is missing or fails, the filled template is spoken as it is, or the owner-callback line is used when nothing cleared the floor.

## Last phase — overlap the independent steps

The turn above is the order the code runs today. The last phase does not change any answer. It starts, at the same time, the steps that do not need each other's result.

Once the guest's words are known:

- Saving the line, one Jev call that asks both "is this a booking?" and "is the guest leaving?", and embedding the sentence with MiniLM all start together.
- The search waits for that Jev call and for the vector. A booking or a goodbye throws the vector away. A question uses it.
- The wording check waits until the template is filled. Gemini waits until Jev says the wording is not ok. The usual reply is the template, so Gemini is not started in advance.
- Wispr still returns text only after the clip is closed. That text is shown as soon as it arrives, while the save, the Jev call, and the embedding are still running.

The pause after the guest stops talking should then be about the slowest of those overlapping steps, plus the wording check, rather than the sum of all of them.

## What the guest can ask

The Excel file has one sheet per kind of question. Every answer row on these sheets carries `questions`, `vector`, and an answer template.

| Sheet | Guest is asking about |
| --- | --- |
| place | Are you this homestay? Check-in and check-out. |
| rooms | Room type, beds, what is in the room, view, couple-friendly, extra mattress, price per night. |
| dates | Which room is free on which night. One row is one room on one date, with status `open` or `booked`. |
| offers | Holiday prices and discounts. |
| amenities | Pool, pets, parking, hot water, and similar. Highlight `yes` is the thing to advertise, in the owner's own sentence. |
| food | Included or not, what is served, buffet, asking for a meal, ordering food. |
| nearby | Places to visit and how far each one is. |
| pickup | Bus stand, railway station, airport. |
| packages | Trips the homestay itself sells. |

Availability lives only on `dates`. The sample file has Garden open on 5 and 6 December 2026, Valley open on the 5th and booked on the 6th. The agent reads those cells. It never changes them. When the owner takes a booking themselves, they set that room's nights to `booked`. The next guest hears the new status.

## What a booking does

An escalation row stores the conversation, the turn number, the reason `booking`, and the time. It does not store a name against a room or a date. The guest's words stay in the transcript, because that is the record of the call. The spoken line is fixed: the agent can answer questions, and the owner will call back about the booking.

## What is saved

Postgres, when `DATABASE_URL` is set.

- `conversations` — one row from the moment the guest starts until they stop.
- `turns` — every guest line and every reply, in order (`turn_index`), with the time, the language, and where the reply came from: `template`, `gemini`, `escalation`, or `unsure`. A goodbye is stored as `template`.
- `escalations` — bookings waiting for a person. `status` stays `open` until someone closes it.

`interrupted` is on each turn for later, when the guest talks over the agent and playback stops. Nothing sets it yet.

## Keys

Put them in `.env` in this folder. `.env.example` lists the names.

- `AICREDITS_API_KEY` — whether the guest is leaving, and the wording check after a template is filled. Jev is `typesafe/jev-1.14` at `https://api.aicredits.in/v1/systemone`.
- `GEMINI_API_KEY` — rewrites a template only when Jev says the wording is off. Default model `gemini-3.5-flash-lite`, override with `GEMINI_MODEL`.
- `DATABASE_URL` — optional. Without it the conversation still runs and nothing is saved.

## Run

```
python app.py
```

Type a message. Say goodbye to end. `python app.py --wav breakfast.wav` runs one recording through Wispr, then the same turn. `python app.py --mic` listens on the microphone. A silent recording does not open a conversation. `python test_phase1.py` tests the date parser, the floor, and one template fill, without calling a server. `python test_phase2.py` checks silence and one spoken English wav. `python sample_workbook.py` writes a stand-in `homestay.xlsx` for when the owner has not supplied one yet.

`python app.py --embed` writes the MiniLM vector for every `questions` cell. Run it once when the workbook is new, and again after the owner edits a question. The turn itself is the one above: Jev decides a booking and goodbye, MiniLM picks the row, a date parser keeps the named nights, and Gemini runs only when Jev says the filled template is not ok.

## Not in this build

Saying the reply out loud, the guest interrupting playback, a phone call, and any tool that writes into the Excel file. Speech-in is Wispr or Sarvam. Speech-out follows the language of the reply. Those sit in front of and behind this same turn.
