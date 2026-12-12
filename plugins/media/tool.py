"""Talks to media players over MPRIS, the same interface the media keys use."""
import json
import subprocess

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
METHODS = {
    "play": ("Play", "Playing."),
    "resume": ("Play", "Playing."),
    "pause": ("Pause", "Paused."),
    "next": ("Next", "Next."),
    "skip": ("Next", "Skipped."),
    "previous": ("Previous", "Going back."),
    "last": ("Previous", "Going back."),
}


def busctl(*args):
    return subprocess.run(["busctl", "--user", *args], capture_output=True, text=True, timeout=5, check=True).stdout


def players():
    names = json.loads(busctl("list", "--json=short"))
    return [n["name"] for n in names if n["name"].startswith(PREFIX)]


def is_playing(name):
    return "Playing" in busctl("get-property", name, PATH, PLAYER, "PlaybackStatus")


def run(action="play"):
    if action.lower() not in METHODS:
        return "Play, pause, next, or previous."
    method, reply = METHODS[action.lower()]
    found = players()
    if not found:
        return "Nothing to control."
    # Prefer whatever is playing right now.
    target = next((n for n in found if is_playing(n)), found[0])
    busctl("call", target, PATH, PLAYER, method)
    return reply
