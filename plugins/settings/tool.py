from cyrus import platform


def run(setting="", state=""):
    name = setting.lower().replace(" ", "").replace("_", "")
    state = state.lower()
    if state not in ("on", "off"):
        return "On or off?"
    desk = platform.backend()
    try:
        if name == "nightlight":
            wanted = state == "on"
            if desk.nightlight_status() != wanted:
                desk.nightlight_set(wanted)
                if desk.nightlight_status() != wanted:
                    return "Night light did not change."
            return f"Night light {state}."
        if name == "donotdisturb":
            desk.set_dnd(state)
            return f"Do not disturb {state}."
        if name == "bluetooth":
            desk.bluetooth_power(state)
            return f"Bluetooth {state}."
    except platform.Unsupported as e:
        return str(e)
    return "I can switch night light, do not disturb, or bluetooth."
