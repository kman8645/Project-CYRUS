import subprocess

MODES = {
    "powersaver": ("power-saver", "Power saver"),
    "powersaving": ("power-saver", "Power saver"),
    "batterysaver": ("power-saver", "Power saver"),
    "balanced": ("balanced", "Balanced"),
    "performance": ("performance", "Performance"),
}


def run(mode=""):
    key = "".join(c for c in mode.lower() if c.isalpha()).removesuffix("mode")
    if key not in MODES:
        return "Power saver, balanced, or performance."
    profile, name = MODES[key]
    subprocess.run(["omarchy-powerprofiles-set", "autodetect", profile], capture_output=True, timeout=10, check=True)
    return f"{name} mode."
