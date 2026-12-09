"""
hub/reply.py -- the short reply for the owner: a small language model if one is running, else a template.

The language model runs OFFLINE on your laptop with Ollama (https://ollama.com):
    ollama pull qwen2.5:0.5b        (about 400 MB, once)
Ollama then serves it at http://127.0.0.1:11434. Nothing leaves the laptop.

Team 17 changes:
  - The template is the default and the fallback. Safety-relevant replies (urgent, do not disturb,
    held) are ALWAYS the template: they must say exactly what happened, never a paraphrase.
  - The language model is tried only if Ollama answers on 127.0.0.1 within 0.2 s ("localhost" on
    Windows first tries IPv6 and cost about 2 s per reply when Ollama was not running).
  - Its text is checked before the owner sees it: one sentence, at most 25 words, no number that
    was not in the facts we gave it, and no words that would alarm or mislead (police, fire, ...).
    Anything else -> the template.
"""
import os
import re
import socket
import time

import requests

LM = os.environ.get("HUB_LM", "qwen2.5:0.5b")
OLLAMA = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")

TIMEOUT_S = float(os.environ.get("HUB_LM_TIMEOUT", "5"))   # past this, the template answers instead
BACKOFF_S = 60          # after the language model fails or times out, use the template for this long,
_lm_down_until = 0.0    # so one slow model cannot make every later reply wait

CAUSE = {  # what the board detected, in the owner's words
    "gesture:wave": "a wave", "gesture:knock": "a knock", "gesture:circle": "a circle gesture",
    "gesture:shake": "a shake", "gesture:tilt": "the device being tilted",
    "word:go": 'the word "go"', "word:on": 'the word "on"', "word:stop": 'the word "stop"', "word:off": 'the word "off"',
}

TEMPLATES = {
    "visitor": "Someone is at the door (I noticed {cause}). Visitors today: {visitors}.",
    "ring": "A visitor is asking you to come to the door (they said \"go\").",
    "message": "A visitor wants to leave you a message.",
    "cancel": "The visitor changed their mind; nothing to do.",
    "urgent": "URGENT: a visitor is signalling an emergency. Please come to the door now.",
    "dnd_on": "Do not disturb is ON: rings and messages are held, urgent visitors still get through.",
    "dnd_off": "Do not disturb is OFF: you will be notified again.",
    "held": "A visitor asked for you, but do not disturb is on, so it is held for later.",
}
ALWAYS_TEMPLATE = {"urgent", "dnd_on", "dnd_off", "held"}
BANNED = re.compile(r"\b(police|fire|ambulance|danger|dangerous|intruder|burglar|thief|weapon|camera|recording|video)\b", re.I)

PROMPT = ("You are a smart doorbell talking to the owner of the house. Write ONE short, friendly sentence "
          "(at most 20 words) about this event, using only these facts. Event: {event}. Detected from: {cause}. "
          "Visitors today: {visitors}. Do not mention anything else, do not guess who the visitor is, "
          "and do not add numbers.")


def _ollama_up():
    host, port = OLLAMA.split("//")[-1].split(":")[0], int(OLLAMA.rsplit(":", 1)[-1])
    try:
        with socket.create_connection((host, port), timeout=0.2):
            return True
    except OSError:
        return False


def _ok(text, allowed_numbers):
    """The language model's sentence is shown only if it passes every check."""
    if not text or len(text.split()) > 25 or text.count(".") + text.count("!") + text.count("?") > 1:
        return False
    if BANNED.search(text):
        return False
    return all(n in allowed_numbers for n in re.findall(r"\d+(?:\.\d+)?", text))


def make_reply(action, cause, days_left, visitors, key=None):
    """Returns (reply, source, milliseconds). `key` picks the template (defaults to the action)."""
    t0 = time.perf_counter()
    key = key or action
    battery = f"about {days_left:.0f} days left" if days_left is not None else "unknown"
    tail = f" Battery: {battery}." + (" Please charge it soon." if days_left is not None and days_left < 14 else "")
    said = CAUSE.get(cause, cause or "the doorbell")
    global _lm_down_until
    if LM.lower() != "none" and key not in ALWAYS_TEMPLATE and time.monotonic() >= _lm_down_until:
        if not _ollama_up():
            _lm_down_until = time.monotonic() + BACKOFF_S
        else:
            try:
                r = requests.post(f"{OLLAMA}/api/generate", timeout=TIMEOUT_S, json=dict(
                    model=LM, prompt=PROMPT.format(event=action, cause=said, visitors=visitors),
                    stream=False, options=dict(num_predict=40, temperature=0.3)))
                r.raise_for_status()
                text = r.json().get("response", "").strip().split("\n")[0]
                if _ok(text, {str(visitors)}):
                    return text + tail, f"language model {LM}", round((time.perf_counter() - t0) * 1000, 1)
            except Exception:
                _lm_down_until = time.monotonic() + BACKOFF_S
    text = TEMPLATES.get(key, f"Event: {action}.").format(cause=said, visitors=visitors)
    return text + tail, "template", round((time.perf_counter() - t0) * 1000, 1)
