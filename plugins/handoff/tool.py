from cyrus import shared


def run(task=""):
    if task and task.strip():
        shared.hand_off("desktop", task, "voice")
        return "Passed to the desktop session."
    tasks = shared.take("voice")
    if not tasks:
        return "Nothing from the desktop."
    return "The desktop session passed: " + " ".join(f"{t}." for t in tasks[-5:])
