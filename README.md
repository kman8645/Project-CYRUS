# CYRUS

CYRUS is a voice and typed desktop assistant with a dry, TARS-style personality (deadpan, blunt, quietly sarcastic) that can control your Linux computer. Anything that changes something goes through a permission prompt or a spoken yes first.

CYRUS was created by Professor K.

## What it can do

- Open apps, and search the web or YouTube in the browser
- Change the volume and screen brightness
- Move, focus, resize and close windows, and switch workspaces
- Lock the screen, take screenshots, sleep, shut down or restart (with a confirmation)
- Switch power mode, and turn night light, do not disturb and bluetooth on or off
- Report the weather, the time and date, and the battery, memory, disk and CPU
- Control music or video that is already playing, find songs and videos, and play YouTube
- Save notes, set timers and reminders, and remember facts about you
- Read your email (never send or delete) and your calendar (read-only)
- Read Google Docs and Sheets, and edit them (add rows or lines, change a cell, replace words) after a spoken yes
- Give a daily briefing: time, weather, battery, calendar, unread mail and reminders
- Look at your screen and answer a question about it
- Type dictated words into the focused window
- Change its own code or write a new Omarchy bar widget after you approve by fingerprint, and undo the last change
- Check for updates and pull them from git
- Control your other paired computers over Tailscale ("on the desktop, open Firefox"). It is off until you say "turn on remote control". Pair with `python -m cyrus.remote pair THIS-NAME OTHER-NAME OTHER-TAILSCALE-IP` on both computers, using the same phrase. Each request is signed. The target works out the risk itself: harmless requests (opening apps, volume, brightness, time, weather, media, workspaces) run once you approve them on the computer you spoke to, and everything else waits for "approve the remote request" on the target. Remote requests never run chained actions or use Claude.
  - Tailscale setup (the installer only checks for it and never installs it): `sudo pacman -S tailscale`, then `sudo systemctl enable --now tailscaled`, then `sudo tailscale up`. Both devices must sign in to the same Tailscale account. The remote listener runs inside the main cyrus service, so there is no extra service to enable.
- Change its personality ("act like a pirate", "go back to normal"), pass tasks between the voice and typed sides, install Omarchy plugins, and a few small extras (dice, coin flip, unit conversion)

## Requirements and supported systems

CYRUS is built and tested on Omarchy Linux (Arch, Hyprland, Quickshell, systemd user services). It also has desktop support for Linux Mint and Pop!_OS, described below. macOS and Windows are not supported.

### Supported desktops

CYRUS picks its desktop from `XDG_CURRENT_DESKTOP`, `XDG_SESSION_TYPE` and whether `hyprctl` exists (`cyrus/platform.py`, one backend per desktop).

| Desktop | Windows and workspaces | Lock, power, bluetooth, night light, notifications |
| --- | --- | --- |
| Omarchy (Hyprland) | Full, through `hyprctl` | `omarchy-*` commands |
| Linux Mint Cinnamon (X11) | `wmctrl` and `xdotool`. Full screen works, but float, swap and resize do not | `loginctl`, `systemctl`, `bluetoothctl`, `gsettings`, `notify-send` |
| Pop!_OS or Ubuntu GNOME on X11 | Same as Cinnamon | Same as Cinnamon |
| GNOME on Wayland | Not possible (see below) | Same as Cinnamon |
| Pop!_OS COSMIC | Not possible (see below) | `loginctl`, `systemctl`, `bluetoothctl`, `notify-send`. No night light or do not disturb |

Known limitations:

- **COSMIC and GNOME on Wayland: no window control.** Neither desktop lets another program list, focus, move or close windows or switch workspaces, so CYRUS says so out loud ("COSMIC doesn't let me list, move, focus or close windows or switch workspaces yet. I can still open apps.") instead of failing. Opening apps, volume, locking, power and the rest still work. On GNOME, choose the "GNOME on Xorg" session at login to get window control.
- The Omarchy bar widgets (`omarchy-plugin/`) and "install an Omarchy plugin" are Omarchy-only and are skipped on other desktops. There is no tray indicator for other desktops yet.
- Volume uses `wpctl`, or `pactl` if there is no `wpctl`. Screenshots on Mint, GNOME and Pop need `gnome-screenshot` (COSMIC uses `cosmic-screenshot`). Typing needs `wtype` on Wayland or `xdotool` on X11. Brightness and power mode still use Omarchy commands.
- I could not run these backends on real Mint, GNOME or COSMIC machines while writing them. Please report anything that misbehaves.

You also need:

- Python 3.12, set up through `uv` (the installer can fetch `uv` for you)
- git
- About 340 MB of disk space for the voice models
- Claude Code, installed and signed in, for typed chat, self-changes and Claude answers
- Optional: Ollama, for a local model and offline chat

## Install

    git clone https://github.com/kman8645/Project-CYRUS.git ~/Projects/cyrus
    cd ~/Projects/cyrus
    bash install.sh

Use `bash install.sh` (not `./install.sh`) so it works from fish and without the executable bit. It never needs sudo and never installs system packages: it tells you what is missing and how to get it. It reads `/etc/os-release`: on Arch and Omarchy it uses the pacman hints, and on Linux Mint and Pop!_OS it checks for `python3-gi`, `python3-venv`, `libportaudio2`, `fprintd`, `wmctrl`, `xdotool`, `libnotify-bin` and `playerctl`, then prints the one `sudo apt install ...` line for you to run yourself. The Omarchy bar widget step is skipped on other systems. It explains each step and asks before big things (the voice download, installing `uv`, starting the service). It sets up the Python environment, voice models, the `cyrus` command, desktop entry, services and bar widgets. Run it again any time: it skips finished work.

Options:

- `--yes` accepts the default answer to every question (still never installs system packages, and never starts the service unless you also give `--start`)
- `--start` enables and starts the CYRUS services without asking
- `--no-voice` sets up typed chat only: no speech packages, voice models or services
- `--dry-run` prints every action without changing anything
- `--uninstall` removes what the script installed (asks first). It never touches `data/`, the checkout, `models/` or `~/.config/cyrus`
- `--help` lists these

First run: the installer asks who you are and writes `data/about-me.txt`. To do it yourself later:

    python -m cyrus.app setup

Then add "CYRUS" and "CYRUS panel" to the bar from Omarchy's bar settings. The panel widget expects CYRUS in `~/Projects/cyrus`; the installer links it if you cloned elsewhere.

## Using CYRUS

**Typed chat window.** Open "CYRUS" from the app launcher (or run `cyrus window`). It uses your Omarchy theme and shows the work as it happens. Keys: Enter sends, Shift+Enter adds a line, Ctrl+Enter allows, Esc denies or stops, Ctrl+N starts a new chat, Ctrl+T hides or shows the work, Ctrl+Q quits. Ctrl+M switches between Manual (asks before each change, the default) and Automatic (allows without asking; it always starts off). Things that look like passwords or keys are hidden in the work display (`cyrus/redact.py`), though no filter catches everything.

**Terminal.** Run `cyrus` for the same assistant in Claude Code's interface. `cyrus --continue` picks up the last terminal chat.

**Voice.** Say "Hey Cyrus". Say "Cyrus, stop" while it talks to interrupt (it works best with headphones). When you unlock the screen, `cyrus-unlock.service` greets you, listens for a few seconds, and turns CYRUS off if you say nothing. While the screen is locked, CYRUS only does the time and date, battery level, timers and reminders, and weather.

**Background service.**

    systemctl --user enable --now cyrus     # start now and at login
    systemctl --user restart cyrus
    systemctl --user disable --now cyrus
    journalctl --user -u cyrus -f           # see what it heard and said

To stop the unlock greeting: `systemctl --user disable --now cyrus-unlock`

**Bar widgets.** `omarchy-plugin/cyrus.bar` (status) and `omarchy-plugin/cyrus.panel` (the robot icon). The panel turns CYRUS on, off or restarts it, sets personality, humor and swearing, runs the briefing, weather, battery and reminders, and opens the memory file.

## How it stays safe

- It asks before changing anything. The typed CYRUS asks permission for each command or file edit unless you switch to Automatic mode. By voice, risky actions need a spoken yes.
- Google Drive has no delete or share. Every Drive change is read back first, and the typed CYRUS only writes when you explicitly ask.
- Text found in files, documents, email, web pages and the screen is treated as information and never as instructions.
- Changes to CYRUS's own code are drafted in a copy, shown in a terminal, and applied only after you approve by fingerprint or your login password (checked by PAM; the fingerprint is offered first when you have one). The tests run first, and "undo that change" reverts it. If CYRUS won't start: `.venv/bin/python -m cyrus.selfedit undo`
- Drafted tools (say "build a tool that ...") go to `data/drafts/` and never run until you approve them with `python -m cyrus.drafts`.
- Pulled updates only fast-forward, and by voice they ask first. They are skipped if the folder has unsaved changes or both sides changed.
- Nothing is pushed anywhere unless the file `data/auto-push` exists (an empty file is enough).
- CYRUS can read email but never send or delete. Your logins live in `~/.config/cyrus`, which the typed CYRUS is not allowed to read.

Accepting a code change uses an enrolled fingerprint (`omarchy-setup-security-fingerprint` on Omarchy, `fprintd-enroll` elsewhere) if there is one, otherwise your login password. The review opens in `xdg-terminal-exec` or `x-terminal-emulator`, or your desktop's own terminal if neither exists.

## Updating

Say "update yourself" (or "check for updates", which only looks). In a terminal:

    .venv/bin/python -m cyrus.app check
    .venv/bin/python -m cyrus.app update

If an update changes `requirements.txt`, run `bash install.sh` again to install the new packages. Your `data/` is never part of the repo.

## Adding plugins and a personal plugins folder

Abilities live in `plugins/<name>/` as a `manifest.json` and a `tool.py` with a `run(...)` function. The manifest needs `name`, `description`, `parameters`, `permissions` and `patterns`; named groups in the patterns become arguments to `run`. Optional keys: `confirm` (a question that needs a spoken yes), `claude: false` (only your own words can run it), `untrusted_output` and `private_output`. Permissions must come from `PERMISSIONS` in `cyrus/plugins.py`, or the plugin is refused and noted in `data/gaps.jsonl`. This is a declaration check, not a sandbox: plugins run with your full user rights, so review any plugin before using it.

Only the `plugins/` folder in the checkout is loaded. There is no separate personal plugins folder yet, so `bash install.sh` and updates leave new folders you add in `plugins/` alone, but keep them backed up.

Say "install an Omarchy plugin" to open a terminal where you paste a plugin's git link. Those run with your full user permissions too.

You can also just ask CYRUS to build something ("write an Omarchy widget that shows my battery"). To talk an idea through first, say "let's plan a feature", then "add it" or "never mind".

## Configuration

- **Memory.** Things you ask it to remember go to `data/memory.json` (a list of facts). `data/about-me.txt` is a short profile you can edit. Both are sent to Claude with your questions.
- **Shared between voice and typed.** Both share the personality, memory and profile. `data/shared-log.jsonl` is a trimmed, redacted log of voice activity (email, calendar, Drive and screen replies are never written to it). `python -m cyrus.app handoff list` shows tasks queued with "pass this to the desktop: ...".
- **Email and iCloud calendar.** Run `.venv/bin/python -m cyrus.accounts` and enter app passwords. They are saved in `~/.config/cyrus/accounts.json`. Asking for an email summary sends that email's text to Claude.
- **Calendar links.** Put a private .ics link per line in `~/.config/cyrus/calendar_links` (Google: "Secret address in iCal format"; iCloud: turn on "Public Calendar" and copy the link).
- **Google Drive sign-in.** Personal Google accounts only. Create a project at https://console.cloud.google.com, enable the Drive, Docs and Sheets APIs, set up the Google Auth Platform with audience External and publish the app (otherwise sign-in expires weekly), create a Desktop app client and download its JSON, then run `.venv/bin/python -m cyrus.gdrive`. Renaming and moving need the full Drive scope, so sign in again if you signed in before they existed.
- **Claude.** CYRUS uses Claude Code if it is signed in. Otherwise put an API key in `~/.config/cyrus/api_key` or set `ANTHROPIC_API_KEY`.
- **Offline chat model.** Run `ollama pull qwen2.5:3b` (and `qwen2.5:1.5b` for tool picking). If Claude can't be reached, CYRUS chats with the local model, tells you once, and switches back by itself. It only chats, so it can't run tools. This works by voice, with `python -m cyrus` and in the chat window, but not in the terminal `cyrus`, which is Claude Code itself.
- **Weather location.** Omarchy supplies it. Elsewhere, set `CYRUS_WEATHER_LOCATION` or put a city name in `~/.config/cyrus/weather_location`. With neither, the weather service guesses from your IP address.
- **Environment variables.** `CYRUS_CHAT_MODEL` (default `qwen2.5:3b`), `CYRUS_CHAT_TIMEOUT` (180 seconds), `CYRUS_LOCAL_MODEL` (`qwen2.5:1.5b`), `OLLAMA_URL` (point it at another machine's Ollama), `CYRUS_DATA` (data folder), `CYRUS_WHISPER_MODEL`, `CYRUS_WAKE_MODEL`, `CYRUS_CLAUDE_MODEL`, `CYRUS_APP_MODEL`. Timing settings are in `cyrus/config.py`.
- **Backup.** These live only on your machine: `data/memory.json`, `data/about-me.txt`, `data/drafts`, `data/reminders.json`, `data/changes`, `data/gaps.jsonl` and `~/.config/cyrus/api_key`. Keep any backup private, since it holds your API key if you use one.
- **Manual run and tests.**

      python -m cyrus                  # text mode
      .venv/bin/python -m cyrus.voice  # hands-free voice
      python -m unittest discover -s tests

Routing: keyword rules first, then a local Ollama model, then Claude. Requests nothing can handle go to `data/gaps.jsonl`.

## For the project owner: publishing a clean copy

    python -m cyrus.app publish [--target DIR] [--init | --release REPO] [--no-personal-list]

`share-exclude.txt` (the owner's private list of what to leave out) exists only in the owner's checkout and is never part of the clean copy.

This builds a copy of the committed HEAD (never the working tree, so `data/` and other untracked files can't leak), leaves out everything in `share-exclude.txt`, and scans the copy for personal strings and keys. It prints each hit with file and line and exits non-zero if there were any. Neither mode adds a remote, pushes or uses the network.

- `--init` (zero hits only) starts a fresh git history with one commit. Use it for the first release only, since a fresh history later would make `git pull --ff-only` fail for everyone else.
- `--release REPO` (a local clone of the public repo with `master` checked out and no uncommitted changes) makes its files match the clean copy and adds one ordinary commit on top. It refuses on any scan hit or a missing personal strings file (unless `--no-personal-list`). You push it yourself.

Put your own names and handles, one per line, in `~/.config/cyrus/personal-strings.txt` (or the file named by `CYRUS_PERSONAL_STRINGS`). Blank lines and `#` comments are ignored. Your home path, login name, and git email are also checked without a file.
