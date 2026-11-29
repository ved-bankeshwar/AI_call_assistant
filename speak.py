"""Gemini rewrites a template only after Jev says the wording is not ok."""

import json
import os
import urllib.error
import urllib.request

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
GEMINI_TIMEOUT = 8

_SKIP_KEYS = {"sheet", "vector", "questions", "template", "score"}


def rewrite(guest_text, sentence, rows, history):
    """One or two sentences, same facts, guest's language. No new numbers, no booking.

    history is the saved conversation, including the current guest line.
    Returns an empty string when Gemini is missing or fails. The caller then
    speaks the template.
    """
    facts = _facts(rows)
    language = _language(guest_text)
    prompt = (
        "You are the host of this homestay on a phone call.\n"
        "Rewrite the reply in one or two short spoken sentences.\n"
        f"Reply in {language}.\n"
        "Use the conversation for context. Use only the facts below for anything about the stay.\n"
        "Keep every number that is already in the facts. Do not invent a price, a date, a distance, or a rule.\n"
        "Keep every room, status, and date from the facts. Say each date as a day and month, such as 6 December 2026.\n"
        "Do not replace a date with a phrase such as the second night.\n"
        "Do not confirm a booking, a hold, or a payment.\n\n"
        f"Conversation:\n{history}\n\n"
        f"Reply to rewrite: {sentence}\n\n"
        f"Facts:\n{facts}\n"
    )
    return _generate(prompt, 200)


def chat(guest_text, history):
    """One short spoken reply for thanks, a greeting, or how-are-you.

    history is the saved conversation, including the current guest line.
    Returns an empty string when Gemini is missing or fails.
    """
    language = _language(guest_text)
    prompt = (
        "You are the host of a homestay on a phone call.\n"
        "The guest's latest line is small talk. Reply to that line.\n"
        "Use the conversation so the reply follows what was just said.\n"
        "Reply in one short spoken sentence.\n"
        f"Reply in {language}.\n"
        "Do not mention a price, a date, a room, or whether anything is free.\n"
        "Do not confirm a booking.\n\n"
        f"Conversation:\n{history}\n"
    )
    return _generate(prompt, 80)


def _generate(prompt, max_tokens):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        return ""
    model = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
    url = GEMINI_URL.format(model=model)
    try:
        body = _post_json(
            url,
            {
                "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.4, "maxOutputTokens": max_tokens},
            },
            {"x-goog-api-key": key},
            GEMINI_TIMEOUT,
        )
        parts = body["candidates"][0]["content"]["parts"]
        spoken = [part["text"].strip() for part in parts if part.get("text") and not part.get("thought")]
        return spoken[-1] if spoken else ""
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, json.JSONDecodeError) as error:
        print(f"gemini skipped: {error}")
        return ""


def _facts(rows):
    lines = []
    for row in rows:
        parts = []
        for key, value in row.items():
            if key in _SKIP_KEYS or value in ("", None):
                continue
            parts.append(f"{key}: {value}")
        if parts:
            lines.append(", ".join(parts))
    return "\n".join(lines)


def _language(text):
    """Same script check as the transcript tag.

    Hindi words written in the English alphabet stay English here.
    Phase 1 does not detect that kind of Hinglish.
    """
    devanagari = any("\u0900" <= char <= "\u097f" for char in text)
    latin = any("a" <= char.lower() <= "z" for char in text)
    if devanagari and latin:
        return "Hinglish"
    if devanagari:
        return "Hindi"
    return "English"


def _post_json(url, payload, headers, timeout):
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))
