"""Deterministic (non-LLM) confirmation gate. The LLM cannot place an order unless ALL hold:
 1. a preview_order result is recorded in conversation state, and the confirmation_id matches it
 2. that preview was shown in an EARLIER turn than the current user message
 3. the current user message is an explicit affirmative (and not a negation / question)
The server separately enforces the confirmation_id; this layer enforces 'explicit user confirmation'."""
import re

_NEG = re.compile(r"\b(no|nope|don'?t|do not|dont|not yet|wait|stop|cancel|hold on|change|instead|remove|actually|but|why|what|\?)\b", re.I)
_YES = re.compile(r"\b(yes|yep|yeah|yup|confirm(ed)?|place (it|the order|order)|go ahead|order it|proceed|approved?|"
                  r"looks good|sounds good|do it|sure|ok(ay)? place|please place|that'?s fine|book it)\b", re.I)


def is_affirmative(text: str) -> bool:
    t = (text or "").strip()
    if not t or len(t) > 160:
        return False
    return bool(_YES.search(t)) and not _NEG.search(t)


def check_place_allowed(state: dict, user_text: str, confirmation_id: str | None) -> tuple[bool, str]:
    p = state.get("pending")
    if not p:
        return False, "No order preview has been shown to the user yet. Call preview_order, show it, and wait for the user's approval."
    if confirmation_id != p["confirmation_id"]:
        return False, "confirmation_id does not match the latest preview shown to the user."
    if p["turn"] >= state.get("turn", 0):
        return False, "The preview was only just created. Show it to the user and wait for their explicit approval in their next message."
    if not is_affirmative(user_text):
        return False, "The user's latest message is not an explicit confirmation. Ask them to confirm (e.g. 'yes, place it')."
    return True, ""
