import re
import shutil
import subprocess
from urllib.parse import quote, quote_plus

from cyrus import desktop


def first_video(query):
    """The id of YouTube's top result, if yt-dlp is installed."""
    if not shutil.which("yt-dlp"):
        return None
    try:
        found = subprocess.run(
            ["yt-dlp", "--flat-playlist", "--print", "id", "--", f"ytsearch1:{query}"],
            capture_output=True, text=True, timeout=15,
        ).stdout.strip()
    except subprocess.TimeoutExpired:
        return None
    return found if re.fullmatch(r"[\w-]{11}", found) else None


def run(query="", service="spotify", workspace=""):
    if not query.strip():
        return "Play what?"
    if (service or "").lower() == "youtube":
        if video := first_video(query):
            desktop.open_url(f"https://www.youtube.com/watch?v={video}", workspace)
            return f"Playing {query}."
        desktop.open_url(f"https://www.youtube.com/results?search_query={quote_plus(query)}", workspace)
        return f"Here's YouTube for {query}."
    desktop.open_app(
        ["spotify", f"--uri=spotify:search:{quote(query, safe='')}"],
        lambda c: c.lower() == "spotify", name="spotify", workspace=workspace,
    )
    return f"Spotify has {query} up. Press play."
