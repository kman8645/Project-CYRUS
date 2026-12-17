from cyrus import platform

WORDS = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


def run(number=""):
    text = str(number).lower()
    n = WORDS.index(text) + 1 if text in WORDS else int(text) if text.isdigit() else 0
    if not 1 <= n <= 10:
        return "Workspaces go from 1 to 10."
    try:
        platform.backend().switch_workspace(n)
    except platform.Unsupported as e:
        return str(e)
    return f"Workspace {n}."
