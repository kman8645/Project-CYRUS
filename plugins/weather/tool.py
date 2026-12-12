import re
import subprocess
import urllib.parse
import urllib.request

place = ""  # remembered after the first lookup


def run():
    global place
    if not place:
        # Omarchy's saved location, or a city guessed from your IP address.
        for _ in range(2):
            found = subprocess.run(["omarchy-weather-location"], capture_output=True, text=True, timeout=10)
            if place := found.stdout.strip():
                break
    # With no place, the weather service guesses it from your IP address.
    # Asked directly because the service can take longer than Omarchy's 4 second limit.
    url = f"https://wttr.in/{urllib.parse.quote(place)}?format=%t|%C|%w"
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
        with urllib.request.urlopen(request, timeout=15) as response:
            temperature, sky, wind = response.read(200).decode().strip().split("|")
    except (OSError, ValueError):
        return "Weather is unavailable."
    # Drop the plus sign and wind arrow, which the voice would stumble on.
    wind = re.sub(r"[←-⇿]", "", wind).replace("mph", " miles per hour").replace("km/h", " kilometers per hour")
    prefix = f"{place}: " if place else ""
    return f"{prefix}{temperature.lstrip('+')}, {sky.strip().lower()}, wind {wind.strip()}."
