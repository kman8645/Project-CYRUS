from cyrus import gdrive, llm

NOT_CONNECTED = "Google Drive isn't connected yet."


def run(file="", question=""):
    if not gdrive.connected():
        return NOT_CONNECTED
    try:
        items = gdrive.files()
        if not file:
            names = ", ".join(i["name"] for i in items[:5])
            return f"Your latest files: {names}." if names else "I don't see any docs or sheets."
        item = gdrive.find(file, items)
        if not item:
            return f"I couldn't find a file called {file}."
        text = gdrive.read(item)
    except gdrive.ERRORS:
        return "I couldn't reach Google Drive."
    try:
        return llm.answer_about_file(item["name"], text, question or "Summarize it.")
    except llm.Unavailable:
        return f"I found {item['name']}, but couldn't read it to you right now."
