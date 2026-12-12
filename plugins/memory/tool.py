from cyrus import memory


def run(action="list", fact=""):
    action = (action or "list").lower()
    if action == "remember" and fact:
        memory.add(fact)
        return "I'll remember that."
    if action == "forget" and fact:
        gone = memory.forget(fact)
        return f"Forgot {len(gone)}." if gone else "I had nothing on that."
    items = memory.facts()
    return " ".join(f"{f}." for f in items[-8:]) if items else "Nothing yet."
