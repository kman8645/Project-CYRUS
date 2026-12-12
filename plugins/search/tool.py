from urllib.parse import quote_plus

from cyrus import desktop

SITES = {
    "google": "https://www.google.com/search?q=",
    "youtube": "https://www.youtube.com/results?search_query=",
    "images": "https://www.google.com/search?udm=2&q=",
}


def run(query="", site="google", workspace=""):
    if not query.strip():
        return "Search for what?"
    site = (site or "google").lower()
    if site not in SITES:
        site = "google"
    desktop.open_url(SITES[site] + quote_plus(query), workspace)
    names = {"google": "Google", "youtube": "YouTube", "images": "Google Images"}
    return f"Searching {names[site]} for {query}."
