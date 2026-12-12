"""Spots sentences that ask for more than a simple rule can do, so Claude handles them."""
import re

VERBS = (r"(?:open|launch|close|quit|move|send|put|throw|switch|go|take me|bring|search|google|look up|"
         r"play|pause|find|pull up|show|set|turn|mute|unmute|lock|focus|make|start|full ?screen)")
# "open spotify and move it to workspace 3"
SEVERAL = re.compile(rf"\b(?:and|then|after that)\b[ ,]+(?:(?:then|also|please|can you) )*{VERBS}\b", re.IGNORECASE)
# "google cat pictures on workspace 4"
PLACED = re.compile(r"\b(?:open|launch|search|google|look up|play|find|pull up|show)\b.+\bworkspace\b", re.IGNORECASE)
# Everything after these words is content, not more commands.
LITERAL = re.compile(r"^(?:type|dictate|remember|note|take a note|make a note|remind|build|forget|change your code|edit your code|update your code|fix your code|fix yourself|change yourself|change how you|change the way you|update yourself|act like|talk like|speak like|change your personality|teach yourself|improve yourself|upgrade yourself|use claude|(?:can|could) you (?:use claude|teach yourself|improve yourself))\b", re.IGNORECASE)


def needs_claude(text):
    return not LITERAL.match(text) and bool(SEVERAL.search(text) or PLACED.search(text))
