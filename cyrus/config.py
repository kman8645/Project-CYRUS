"""Settings, all overridable with environment variables."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLUGIN_DIR = ROOT / "plugins"
DATA_DIR = Path(os.environ.get("CYRUS_DATA", ROOT / "data"))

# Point OLLAMA_URL at the desktop later to use its GPU.
OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
LOCAL_MODEL = os.environ.get("CYRUS_LOCAL_MODEL", "qwen2.5:1.5b")  # picks tools
# Chats when Claude can't be reached. Slow on a laptop CPU, so it gets a while.
CHAT_MODEL = os.environ.get("CYRUS_CHAT_MODEL", "qwen2.5:3b")
CHAT_TIMEOUT = int(os.environ.get("CYRUS_CHAT_TIMEOUT", "180"))  # seconds
CLAUDE_MODEL = os.environ.get("CYRUS_CLAUDE_MODEL", "claude-haiku-5-5")
CLAUDE_CODE_MODEL = os.environ.get("CYRUS_CLAUDE_CODE_MODEL", "haiku")

# Voice
WHISPER_MODEL = os.environ.get("CYRUS_WHISPER_MODEL", "base.en")
# Small model that only listens for the wake word, to save battery.
WAKE_MODEL = os.environ.get("CYRUS_WAKE_MODEL", "tiny.en")
# Mostly "michael", with some of the livelier "puck" voice mixed in.
# Set to 1 to require "Hey Cyrus" every time, with no follow-up window.
FOLLOW_UP_REQUIRES_WAKE = os.environ.get("CYRUS_FOLLOW_UP_REQUIRES_WAKE", "0") == "1"
# How long (seconds) the mic stays open for a reply without "Hey Cyrus".
AFTER_COMMAND = float(os.environ.get("CYRUS_AFTER_COMMAND", "4"))
AFTER_CHAT = float(os.environ.get("CYRUS_AFTER_CHAT", "6"))
LISTEN_FOR = float(os.environ.get("CYRUS_PLANNING_LISTEN_FOR", "15"))  # between planning turns
AFTER_WAKE = float(os.environ.get("CYRUS_AFTER_WAKE", "5"))  # after a bare "Hey Cyrus"
AFTER_GREETING = float(os.environ.get("CYRUS_AFTER_GREETING", "5"))  # after the unlock greeting
VOICE_BLEND ={"am_michael": 0.75, "am_puck": 0.25}
VOICE_SPEED = 1.08
VOICE_POLISH = 0.2  # 0 for a completely natural sound

# Kept outside the project so it can't be committed by accident.
API_KEY_FILE = Path.home() / ".config" / "cyrus" / "api_key"
# Where the weather is for, when the desktop doesn't know (Omarchy saves its own). A city name, or empty to guess.
WEATHER_FILE = Path.home() / ".config" / "cyrus" / "weather_location"


def weather_location():
    if place := os.environ.get("CYRUS_WEATHER_LOCATION"):
        return place.strip()
    try:
        return WEATHER_FILE.read_text().strip()
    except OSError:
        return ""


def api_key():
    if key := os.environ.get("ANTHROPIC_API_KEY"):
        return key.strip()
    try:
        return API_KEY_FILE.read_text().strip()
    except OSError:
        return ""
