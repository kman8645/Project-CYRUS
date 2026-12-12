"""Checks the scanned finger against ALL your saved fingerprints.

fprintd-verify only checks the first one. Run with the system Python (it has gi).
Exit code 0 means a match; anything else is a no.
"""
import sys

from gi.repository import Gio, GLib

NAME = "net.reactivated.Fprint"


def main(seconds=60):
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)

    def call(path, interface, method, args=None):
        return bus.call_sync(NAME, path, f"{NAME}.{interface}", method, args, None,
                             Gio.DBusCallFlags.NONE, 10000, None)

    device = call("/net/reactivated/Fprint/Manager", "Manager", "GetDefaultDevice").unpack()[0]
    loop, result = GLib.MainLoop(), ["timed out waiting for your finger"]

    def on_status(*signal):
        status, done = signal[5].unpack()
        if done:
            result[0] = status
            loop.quit()

    bus.signal_subscribe(NAME, f"{NAME}.Device", "VerifyStatus", device, None, Gio.DBusSignalFlags.NONE, on_status)
    call(device, "Device", "Claim", GLib.Variant("(s)", ("",)))  # "" means you
    try:
        call(device, "Device", "VerifyStart", GLib.Variant("(s)", ("any",)))
        print("waiting for a finger", flush=True)
        GLib.timeout_add_seconds(seconds, loop.quit)
        loop.run()
        call(device, "Device", "VerifyStop")
    finally:
        call(device, "Device", "Release")
    print(f"Verify result: {result[0]}")
    return 0 if result[0] == "verify-match" else 1


if __name__ == "__main__":
    try:
        sys.exit(main(*(int(a) for a in sys.argv[1:2])))
    except GLib.Error as e:
        sys.exit(e.message)
