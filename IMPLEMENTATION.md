# Implementation plan

Build one phase at a time. A phase is done when its test can be run by a person and the result is obvious. Code stays plain: one file per step, short functions, names that say what they hold. The hot path stays quick because the vectors are already in the Excel file and a good template is spoken without a rewrite. Before the search, Jev decides whether the line is a booking and whether the guest is leaving. If either call fails, the line stays a question and the call continues.

Phase 1 is the code in `app.py`, `search.py`, `decide.py`, `speak.py`, and `store.py`. `llm/` and `tts_scripts/` stay where they are. The voice phase calls Kokoro and the Arnav Qwen voice from there. It does not grow those folders.

English only until phase 5. Wispr listens. Sarvam is added when Hindi and Hinglish are turned on. The last phase only overlaps work that is already built. It does not add a new model.

## Models

| Step | Now | Later |
| --- | --- | --- |
| Listen | Wispr Flow, English, using the desktop login. `listen.py` posts the wav to the same dictation call the installed app uses. | Sarvam for Hindi and Hinglish. Wispr stays for English. |
| Find the row | `all-MiniLM-L6-v2`, on this CPU. 384 numbers. Same model for the Excel column and for the guest sentence. | Same model. It already matches Hinglish questions written on the row. |
| Booking, goodbye, interference, wording | Jev, `typesafe/jev-1.14`, through AICredits. | Same. |
| Rewrite a clumsy sentence | Gemini, `gemini-3.5-flash-lite`. | Same. It already answers in the guest's language. |
| Speak | Kokoro, and the Arnav Qwen voice. Both, so we can hear the same sentence from each. | Sarvam for Hindi and Hinglish lines. Kokoro and Arnav stay for English. |

## Phases

### Phase 0 — Excel with vectors

The owner hands over `homestay.xlsx` complete, except the vectors. This phase only adds those, plus the question list and the answer template on every answer row. No call, no Jev, no Gemini.

Every answer row, on every sheet including `dates`, gets three columns:

| Column | What it holds |
| --- | --- |
| `questions` | Ways a guest might ask, separated by ` \| `. Include one Hinglish line even though we ship English first. |
| `template` | One sentence. Blanks are column names in braces, such as `The {room} room is {status} on {date}.` |
| `vector` | 384 numbers, comma-separated, from MiniLM over the `questions` cell. |

A `dates` row is still one room on one night, `open` or `booked`. Its template talks about that night only. The agent never writes this sheet.

**Test.** Open the file. A pets row has questions, a template, and 384 numbers. Change one question, rebuild, and the vector cell changes. No server is called.

### Phase 1 — Text brain

Typed English in, text out. This is the MVP.

```
typed line
  -> save it
  -> Jev: is this a booking? escalation, owner-callback line
  -> Jev: is the guest leaving? goodbye, end the call
  -> embed the line with MiniLM
  -> nearest rows
  -> dates rows: keep only the nights named in the line
  -> fill the template
  -> Jev: wording ok?
  -> yes: that sentence
  -> no: Gemini rewrites those cells
  -> save the reply
```

Similarity uses cosine similarity against the stored vectors. At or above 0.45 the row answers. From 0.35 up to 0.45, Jev is asked whether that row answers the guest, and a no or a failed call uses the owner-callback line. Below 0.35, Jev is asked if the line is only small talk. Thanks, a greeting, or "how are you" gets one short Gemini sentence. Any other low score, including "what is the capital of France?", uses the owner-callback line. `python calibrate_floor.py` measured the band: off-topic lines in that set reach 0.44, and several right paraphrases sit between 0.35 and 0.45.

Jev is asked whether the guest is booking, on every line, before the search. "Book it" and "hold the room" are bookings. Paying for a meal, asking a price, or asking if a night is booked is not. If that call fails, the line stays a question. Jev is then asked whether the guest is leaving. Jev also judges the filled template.

Nothing else names the topic. There is no intent model and no call to Gemini to pick a row. MiniLM is the only model that picks the row. When the nearest rows are on `dates`, `named_nights` reads dates out of the line and keeps those rows. It only understands a day number next to an English month name. "From 5 December to 7 December" keeps 5 and 6 December, the stay nights, and drops the checkout date. "Friday to Sunday", "this weekend", "tomorrow", "the fifth of December", and "December 5 to 7" are not read as a full stay. A dates question with no date it understands keeps the nearest `dates` rows unchanged.

The language on the saved turn is a script check. Devanagari alone is Hindi. Devanagari mixed with Latin letters is Hinglish. Latin letters alone are English, including Hindi words spelled in the English alphabet. Phase 1 does not detect that kind of Hinglish.

**Test.** `python app.py`, then these lines:

- "Are pets allowed?" fills the pets template and does not call Gemini when Jev says the sentence is fine.
- "I want to come from 5 December to 7 December." uses the `dates` rows. Garden open, Valley booked on the 6th, in the words of the template.
- "Book it under Arnav." is an escalation. Gemini is not called. No name is written on a room.
- "What is the capital of France?" stays under the floor. The reply is the owner-callback line.

`python test_phase1.py` covers the date parser, the floor, and one template fill, with no network. `python sample_workbook.py` writes the stand-in workbook.

### Phase 2 — Wispr, English

The same turn as phase 1. The typed line is replaced by Wispr. Wispr Flow is already installed and logged in. `listen.py` reads that login and posts the wav to `https://api.wisprflow.ai/llm/dictation`, which is the call this version of the app makes. A silent clip returns nothing and does not open a conversation.

`python app.py --wav breakfast.wav` runs one file. `python app.py --mic` listens for one sentence at a time until the guest says goodbye. The reply is printed, not spoken. Speaking is the next phase so a bad transcript is not confused with a bad voice.

**Test.** `python test_phase2.py`. A silent wav returns nothing. The wav "is breakfast included" prints a transcript that mentions breakfast, then the food template.

### Phase 3 — Two English voices

The reply text is already decided. This phase only plays it.

Kokoro and the Arnav Qwen voice each write a wav of that same sentence. A switch at the top of the voice file picks which one plays on the call. Qwen is the cloned voice. Kokoro is the fast one. We keep both until we have heard them on the same answers.

**Test.** One template sentence, two wav files, both audible, same words.

### Phase 4 — The call

The mic stays open, including while a voice is playing. This is not push-to-talk.

Two steps, because Jev never hears audio:

1. While the reply is playing, Wispr is still listening. If it starts returning real words, playback stops immediately. The rest of the sentence is dropped.
2. When the utterance ends, Jev labels the text: `interference`, `booking`, or `question`. Interference is noise, a cough, or fragments. It is not saved as a guest question, Excel is not searched, and Gemini is not called. If we stopped our own sentence for that, the agent says "sorry" and continues. A question or a booking runs the phase 1 path.

**Test.** Play a reply and speak "what about parking" over it. The audio stops, and the next reply is about parking. Play a reply and rustle the mic. Jev marks interference, and the guest transcript does not gain a fake question.

### Phase 5 — Hindi and Hinglish

Sarvam joins Wispr. Wispr stays for English. Sarvam takes Hindi and Hinglish. The Excel facts and templates stay English. Gemini already rewrites into the guest's language when Jev asks for a rewrite. A coherent English template, spoken to a Hindi guest, is also a rewrite: Jev treats "wrong language" as not ok, and Gemini says it in Hindi or Hinglish.

Kokoro and Arnav stay for English lines. A Hindi or Hinglish line uses Sarvam's voice.

**Test.** The same pets question in English, Hindi, and Hinglish. Three replies, one fact, no invented price. "Book it" in Hindi still escalates and does not confirm a stay.

### Phase 6 — Docker

The whole platform starts with one command. Two containers:

| Container | What it runs |
| --- | --- |
| `db` | Postgres. The transcript and the escalations live here. The data volume survives a restart. |
| `app` | The Python turn: MiniLM, the Excel search, Jev, Gemini, Kokoro, and the Arnav voice. |

`docker-compose.yml` wires them. The app's `DATABASE_URL` points at `db`, not at localhost. `homestay.xlsx` is a mounted file, so the owner can edit nights and the container sees the save. Model weights sit on a mounted cache, so a rebuild does not download Kokoro and Qwen again. Keys stay in `.env` and are passed in. They are not copied into the image.

Wispr stays on the Windows desktop. It is the installed app, and it owns the microphone. The container receives text or a wav. It does not capture the mic. Playback of the reply wav can be the container writing a file and the host playing it.

**Test.** `docker compose up`. A typed pets question against the app container returns the pets template. A booking line is an escalation row inside `db`. Stop the containers, start them again, and the conversation is still there. The Excel file on the host is unchanged.

### Phase 7 — Run the independent steps together

This is the last phase. The answers stay the same. The wait gets shorter because steps that do not need each other stop taking turns.

Today, after the guest's words are known, the turn waits on each of these in order: save the line, ask Jev if it is a booking, ask Jev if the guest is leaving, embed the line, search, fill the template, ask Jev if the wording is fit, then maybe Gemini. The microphone also stays on the word `listening...` while Wispr and those calls run, so the pause feels longer than the recording.

Once the text exists, these three start together:

- Save the guest line.
- One Jev call with both questions: is this a booking, and is the guest leaving? Two questions in one call, not two round trips.
- Embed the line with MiniLM.

The search waits for that Jev call and for the vector. A booking or a goodbye does not use the vector. A question uses the vector that was already being built during the Jev call. Filling the template and reading the named nights stay immediate local work after the rows are chosen.

The wording check waits for the filled sentence. Gemini waits for Jev to say the wording is not ok. The usual reply is the template, so Gemini is not started early. Saving the reply can overlap with speaking it, once phase 3 is playing audio.

Wispr still needs the finished clip before it can return text. The screen should show that text as soon as Wispr returns, while the three steps above are still running.

**Test.** Time "Are pets allowed?" from the moment the text is known to the moment the template is printed. The wait should be about the slower of the database save, the single Jev call, and the MiniLM embed, plus the wording check. It should not be the sum of two Jev calls, the embed, and the save. "Book it under Arnav." is still an escalation, and the lunch line that mentions paying for a meal is still the food template. The words of those replies do not change.

### Later, not in these phases

A phone number, and a screen where the owner reads open escalations. The database row is already saved in phase 1. The screen is a separate round.

## Files

Phase 1 splits today's `app.py`. Later phases add a file only when a new step appears.

| File | Phase | Purpose |
| --- | --- | --- |
| `homestay.xlsx` | 0 | Owner's facts, questions, templates, vectors, and the `dates` sheet. |
| `search.py` | 1 | Load rows, embed the guest sentence, find the nearest rows, fill a template. |
| `decide.py` | 1, 4 | Jev booking check. Jev goodbye check. Jev wording check. In phase 4, Jev also labels interference. |
| `speak.py` | 1 | Gemini rewrite, only when Jev says the template is not ok. |
| `store.py` | 1 | Postgres: conversations, turns, escalations. |
| `schema.sql` | 1 | The tables. Already written. |
| `app.py` | 1 | The loop. One turn calls the files above in order. |
| `sample_workbook.py` | 1 | Writes a stand-in `homestay.xlsx`. The owner replaces that file. |
| `test_phase1.py` | 1 | Offline checks. Temporary. |
| `listen.py` | 2, 4 | Wispr in, from the desktop login. Phase 4 keeps the microphone open during playback. |
| `talk.py` | 3 | Kokoro and the Arnav Qwen voice. |
| `Dockerfile` | 6 | The app image: Python, MiniLM, Kokoro, Qwen voice. |
| `docker-compose.yml` | 6 | `app` and `db`. Excel file and model cache are mounted in. |
| `.dockerignore` | 6 | Keeps the virtual environments and old wavs out of the image. |

Nothing in these files writes a guest name, a booking, or a change to `dates`.

## Functions

`search.py`

- `load_rows(path)` reads every sheet into a list of rows. Each row keeps its sheet name, its template, and its vector.
- `embed_sentence(text)` runs MiniLM on the guest sentence. Same model that wrote the Excel column.
- `nearest_rows(rows, sentence)` returns the closest rows and the best score. Marks them confident when the score is at or above the floor.
- `named_nights(text)` reads a day number next to an English month name. A range returns each night from the first date up to, and not including, the end date. One date returns that night. A line it does not understand returns nothing. Weekdays, "tomorrow", written-out ordinals, and "December 5 to 7" are in that last group. "December 5 to 7" returns only 5 December.
- `keep_named_nights(rows, text)` runs only when the nearest rows are on `dates`. It keeps rows whose date is in `named_nights`. If the line has no date, the rows stay as they are.
- `fill_template(row)` replaces `{column}` with that row's cells and returns one sentence.

`decide.py`

- `is_booking(text)` asks Jev if the guest wants the room booked, held, or paid for. A meal they would pay for, a price, and "is the room booked" are not bookings. No key, or a failed call, returns no.
- `wants_stop(text)` asks Jev if the guest is ending the call. No key, or a failed call, returns no and the call continues.
- `wording_ok(guest_text, sentence)` asks Jev if that sentence sounds spoken and answers the guest. Returns yes or no. No key, or a failed call, returns yes and we speak the template.
- `label_utterance(text)` is phase 4. Jev returns `interference`, `booking`, or `question`.

`speak.py`

- `rewrite(guest_text, sentence, rows, history)` asks Gemini for one or two sentences, same facts, guest's language, no new numbers, no booking. `history` is the saved conversation. Used only after `wording_ok` says no.
- `chat(guest_text, history)` asks Gemini for one sentence of small talk. Same saved conversation.

`store.py`

- `open_database()` connects and applies `schema.sql`. Missing or down database returns nothing and the call still runs.
- `start_conversation()` opens one conversation.
- `save_turn(conversation_id, role, content, language, source)` appends a guest line or a reply. `source` is `template`, `gemini`, `escalation`, or `unsure`.
- `save_escalation(conversation_id, turn_index)` writes reason `booking` and no guest name.
- `transcript(connection, conversation_id)` returns the saved lines, oldest first, for Gemini.
- `end_conversation(conversation_id)` sets `ended`.

`app.py`

- `guess_language(text)` tags the script for the transcript: Hindi, Hinglish, or English. Latin-only Hinglish is tagged English.
- `one_turn(guest_text, rows, connection, conversation_id)` runs the phase 1 order above and returns the reply, and whether the call has ended.
- `main()` reads lines until Jev says the guest is leaving.

`listen.py`

- `transcribe_file(wav_path)` sends one wav to Wispr and returns English text. Silence returns nothing and the caller does not open a turn.
- `transcribe_mic()` records one sentence from the microphone, then uses the same dictation call. Phase 4 is when this microphone stays open during playback.

`talk.py`

- `speak_kokoro(text)` writes a wav and plays it.
- `speak_arnav(text)` does the same with the Qwen voice cloned from `tts_scripts/ref/arnav.wav`.
- `play(text)` calls whichever of those two the switch selects. `stop()` cuts playback. Phase 4 calls `stop()` when Wispr starts returning words.

## Keys

`.env`, same names as `.env.example`.

- `AICREDITS_API_KEY` from phase 1, for the goodbye check and the wording check. The same key under `AI_GATEWAY_API_KEY` is accepted.
- `GEMINI_API_KEY` from phase 1, for rewrites only.
- `DATABASE_URL` from phase 1, optional.
- Wispr uses the desktop login, not a key in `.env`.
- Sarvam's key is added in phase 5, not before.
