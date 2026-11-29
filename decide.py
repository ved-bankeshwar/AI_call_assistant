"""Decisions on the turn.

Jev decides whether the guest is booking, whether they are leaving,
whether a near row actually answers them, and whether a reply is fit to say.
"""

import os

from typesafe_sdk import AsyncTypeSafeClient, Choice, RetryPolicy

JEV_MODEL = "typesafe/jev-1.14"
JEV_BASE_URL = "https://api.aicredits.in"
JEV_TIMEOUT = 8

async def opening(text):
    """One Jev call: is this a booking, and is the guest leaving?

    A failed call means neither. The line stays a question and the call continues.
    """
    choices = await _choices(
        f"Guest: {text}",
        {
            "booking": Choice(
                instructions="Is the guest asking us to book, hold, or take payment for the room?",
                criteria={
                    "yes": "They want the room reserved, held, confirmed, or paid for.",
                    "no": "They are asking about the stay. A meal they would pay for, a price, or whether a night is already booked is not a booking.",
                },
            ),
            "leaving": Choice(
                instructions="Is the guest ending the call?",
                criteria={
                    "yes": "They said goodbye, or they asked to stop, hang up, or end the conversation.",
                    "no": "They are still talking about the stay. Thanks or ok is not goodbye.",
                },
            ),
        },
    )
    return choices.get("booking") == "yes", choices.get("leaving") == "yes"


async def is_small_talk(text):
    """Jev: is this only a greeting, thanks, or how-are-you?

    A question about the stay, and a question we cannot answer, are not small talk.
    No key, or a failed call, means no.
    """
    choice = await _yes_no(
        f"Guest: {text}",
        "Is the guest only making small talk, with no question to look up?",
        "A greeting, thanks, how are you, or another polite remark.",
        "They asked about the stay, or they asked something that is not just politeness.",
    )
    return choice == "yes"


async def answers_guest(guest_text, sentence):
    """Jev: does this near match actually answer the guest?

    Used only when the score is below the floor and still above the review line.
    No key, or a failed call, means no. The owner-callback line is spoken.
    """
    if not sentence.strip():
        return False
    choice = await _yes_no(
        f"Guest: {guest_text}\nPossible answer: {sentence}",
        "Does this answer what the guest asked?",
        "It is about the same thing the guest asked.",
        "It is a different subject, or it only shares a word with the question.",
    )
    return choice == "yes"


async def wording_ok(guest_text, sentence):
    """Jev: does this sentence sound spoken, and does it answer the guest?

    No key, or a failed call, means yes. The template is spoken as it is.
    """
    if not sentence.strip():
        return True
    choice = await _yes_no(
        f"Guest: {guest_text}\nReply: {sentence}",
        "Would a host say this reply on the call, and does it answer the guest?",
        "It is understandable when spoken, and it answers the guest.",
        "It is garbled, or it does not answer what the guest asked.",
    )
    if choice is None:
        return True
    return choice == "yes"


async def _yes_no(state, instructions, yes, no):
    """One Jev yes or no. None when there is no key or the call fails."""
    choices = await _choices(
        state,
        {"answer": Choice(instructions=instructions, criteria={"yes": yes, "no": no})},
    )
    return choices.get("answer")


async def _choices(state, questions):
    """Jev choices for one state. Empty when there is no key or the call fails."""
    key = os.environ.get("AICREDITS_API_KEY", "").strip() or os.environ.get("AI_GATEWAY_API_KEY", "").strip()
    if not key or not state.strip():
        return {}
    model = os.environ.get("JEV_MODEL", JEV_MODEL).strip() or JEV_MODEL
    if model in {"jev-latest", "typesafe-ai/jev", "jev"}:
        model = JEV_MODEL
    try:
        async with AsyncTypeSafeClient(
            api_key=key,
            base_url=JEV_BASE_URL,
            timeout=JEV_TIMEOUT,
            retry=RetryPolicy(max_retries=0),
        ) as client:
            response = await client.system_one(model=model, state=state, questions=questions)
        return {name: answer.choice for name, answer in response.choices.items()}
    except Exception as error:
        status = getattr(error, "status_code", None)
        detail = f" {status}" if status else ""
        print(f"jev skipped: {type(error).__name__}{detail}")
        return {}
