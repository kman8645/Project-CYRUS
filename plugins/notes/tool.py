from cyrus import config


def run(text=None):
    path = config.DATA_DIR / "notes.txt"
    if text:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a") as f:
            f.write(" ".join(text.split()) + "\n")
        return "Noted."
    if not path.exists():
        return "No notes."
    return "\n".join(f"- {line}" for line in path.read_text().splitlines()[-10:])
