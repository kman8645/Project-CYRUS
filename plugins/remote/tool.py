from cyrus import remote


def run(action="", device="", command=""):
    action = action.lower()
    if action == "on":
        return remote.start()
    if action == "off":
        return remote.stop()
    if action == "approve":
        return remote.approve()
    if action == "deny":
        return remote.deny()
    if not device or not command.strip():
        return "Tell me which computer and what to do."
    # Only the user's own words reach this tool (claude is false), and those words are the
    # approval a harmless request needs on this computer. Risky ones wait for a yes on the target.
    return remote.ask(device, command, lambda question: True)
