"""Wake phrase matching on transcribed text."""
import re

# Includes the ways speech recognition tends to spell "Cyrus".
WAKE = re.compile(
    r"^\W*(?:hey|hay|hi|okay|ok)\W+(?:cyrus|sirus|cyris|siris|syrus|cirrus|sairus)\b\W*",
    re.IGNORECASE,
)


def command_after_wake(text):
    """None if not addressed to CYRUS, "" for a bare wake word, else the command."""
    if m := WAKE.match(text):
        return text[m.end():].strip()
    return None


_NAME = r"(?:cyrus|sirus|cyris|siris|syrus|cirrus|sairus)"
_QUIET = r"(?:stop|shut up|be quiet|quiet|enough)"
INTERRUPT = re.compile(
    rf"\b{_NAME}\W+(?:please\W+)?{_QUIET}\b|\b{_QUIET}\W+{_NAME}\b|\bhey\W+{_NAME}\b",
    re.IGNORECASE,
)


def wants_interrupt(text):
    """"Cyrus, stop" (or "Hey Cyrus") said while it's talking. A bare "stop" isn't enough."""
    return bool(INTERRUPT.search(text))
