# CYRUS

Text-mode core of the assistant of a personal voice assistant.

    python -m cyrus                  # run
    .venv/bin/python -m cyrus.voice  # hands-free, say "Hey Cyrus"
    python -m unittest discover -s tests

## For friends: installing CYRUS
1. Clone it (use the repository link you were given) and run the installer:

       git clone <repo-url> ~/Projects/cyrus     # for example https://github.com/<owner>/Project-CYRUS
       cd ~/Projects/cyrus
       bash install.sh

   Use `bash install.sh` (not `./install.sh`) so it works from fish and without the
   executable bit. It works from wherever you cloned, never needs sudo and never installs
   system packages: it tells you what is missing and how to get it. It explains each step
   and asks before big things (the ~340 MB voice download, installing `uv`, starting the
   service). It sets up the Python environment, voice models, the `cyrus` command,
   desktop entry, service and bar widgets, then asks who you are (`data/about-me.txt`;
   until then CYRUS just says "you").
2. Add "CYRUS" and "CYRUS panel" to the bar from Omarchy's bar settings.
3. Optional extras, only needed for those features: Ollama (local model), email and
   calendar (`python -m cyrus.accounts`), and Google Drive sign-in (see "Google Drive").
4. Keep your own plugins in `~/.config/cyrus/plugins` (or the folder in `CYRUS_PLUGINS`),
   so updates never touch them.
5. Update with "update yourself" or `python -m cyrus.app update`. It only fast-forwards
   and asks first. If an update changes `requirements.txt`, run `bash install.sh` again:
   it installs the new packages and refreshes everything else without redoing finished work.

`install.sh` options:

- `--yes` accepts the default answer to every question (still never installs system
  packages, and never starts the service unless you also give `--start`)
- `--start` enables and starts CYRUS (voice and unlock greeting) without asking
- `--no-voice` sets up typed chat only: no speech packages, voice models or services
- `--dry-run` prints every action without changing anything
- `--uninstall` removes what the script installed (asks first). It never touches `data/`,
  the checkout, `models/` or `~/.config/cyrus`
- `--help` lists these

<details>
<summary>Manual install (what the script does, step by step)</summary>

1. Clone it, then tell it who you are (writes `data/about-me.txt`, asks before replacing):

       git clone <repo-url> ~/Projects/cyrus
       cd ~/Projects/cyrus
       python -m cyrus.app setup

2. Create the venv and install the packages (see "Voice setup" below for the commands).
3. Download the Kokoro voice models (also in "Voice setup").
4. Link the `cyrus` launcher and desktop file (see "Typing to CYRUS") and install the
   service (see "Background service"). The service files assume `%h/Projects/cyrus`.
5. Copy `omarchy-plugin/cyrus.bar` and `omarchy-plugin/cyrus.panel` to
   `~/.config/omarchy/plugins/` and add them from Omarchy's bar settings.

</details>

Changes CYRUS makes to its own code are reviewed and approved by fingerprint. Nothing is
pushed anywhere unless the file `data/auto-push` exists (an empty file is enough).

## Typing to CYRUS
Open "CYRUS" from the app launcher for a chat window in your Omarchy theme, or run
`cyrus` in a terminal for the same thing in Claude Code's interface (`cyrus --continue`
picks up the last terminal chat). Both have CYRUS's personality and memory and can
control the computer, asking you before they change anything.

In the window: Enter sends, Shift+Enter adds a line, Ctrl+Enter allows, Esc denies or
stops, Ctrl+N starts a new chat, Ctrl+Q quits. The window is `gui/` (Quickshell) and
talks to Claude Code through `cyrus/gui.py`.

The window shows the work as it happens: thinking summaries, each command or file edit,
and what came back (click a line to collapse it, "Show all" for long ones). "Hide work"
or Ctrl+T hides it. Things that look like passwords or keys are hidden there
(`cyrus/redact.py`), though no filter catches everything. Permission questions still
show exactly what will run.

    ln -s "$PWD/cyrus-app" ~/.local/bin/cyrus
    cp cyrus.desktop ~/.local/share/applications/
    mkdir -p ~/.local/share/icons/hicolor/scalable/apps
    cp gui/cyrus.svg ~/.local/share/icons/hicolor/scalable/apps/

## Background service
    cp cyrus.service ~/.config/systemd/user/
    systemctl --user daemon-reload && systemctl --user enable --now cyrus
    journalctl --user -u cyrus -f      # see what it heard and said

The Omarchy bar widget lives in `~/.config/omarchy/plugins/cyrus.bar`.
Friends can add "CYRUS" and "CYRUS panel" to their bar from Omarchy's bar settings using
the two plugins in `omarchy-plugin/` (`cyrus.bar` and `cyrus.panel`).

The control panel widget (`cyrus.panel`, the robot icon) turns CYRUS on, off or
restarts it, sets personality, humor and swearing, and runs the briefing, weather,
battery and reminders. It can also open the memory file (`data/memory.json`, a list of
facts) in your default editor. It expects CYRUS in `~/Projects/cyrus`.

## Voice setup
    uv venv --python 3.12 .venv
    uv pip install --python .venv/bin/python -r requirements.txt
    mkdir -p models/kokoro && cd models/kokoro
    curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx
    curl -LO https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin

Routing: keyword rules, then a local Ollama model, then Claude.
Requests nothing can handle go to `data/gaps.jsonl`.

## Optional models
- Local: install Ollama, then `ollama pull qwen2.5:1.5b`
- Claude: if Claude Code is installed and signed in, CYRUS uses it (tools disabled).
  Otherwise put your API key in `~/.config/cyrus/api_key` (or set `ANTHROPIC_API_KEY`)
- Offline chat: `ollama pull qwen2.5:3b` (see below)
- Desktop GPU later: set `OLLAMA_URL` to the desktop's address

## When you're offline
If Claude can't be reached (no internet, a connection error or a timeout), CYRUS chats
using a local Ollama model instead. It tells you once when it switches, and goes back to
Claude by itself as soon as it can connect. This works by voice, with `python -m cyrus`
and in the chat window, but not in the terminal `cyrus`, which is Claude Code itself.

The local model only chats: it can't run tools or change anything. Spoken commands that
match a rule or the tool-picking model still work as usual, with the same confirmations.
It has the same personality and recent conversation (the window only passes on what was
said offline). Expect it to be slower and less clever.

It's `qwen2.5:3b` unless you set `CYRUS_CHAT_MODEL`, and gets 180 seconds to answer
(`CYRUS_CHAT_TIMEOUT`). The tool-picking model is set separately (`CYRUS_LOCAL_MODEL`).

## Adding a plugin
Add `plugins/<name>/manifest.json` and `tool.py` with a `run(...)` function.
Named groups in the manifest patterns become arguments to `run`.
Review any new plugin before using it: it runs with your full user permissions.
`permissions` is a declaration check, not a sandbox: a plugin must list at least one
permission, all from the known names in `PERMISSIONS` in `cyrus/plugins.py`, or it is
refused, not loaded, and noted in `data/gaps.jsonl`. Nothing stops a plugin that declares
`network` from also touching files: the plugin's code still runs with your full user rights.

## Omarchy plugins
Say "install an Omarchy plugin". A terminal opens: paste the plugin's git link there.
Omarchy plugins run with your full user permissions, so only add ones you trust.

## What CYRUS knows about you
`data/about-me.txt` is a short profile you can edit. Things you ask it to remember
go to `data/memory.json`. Both are sent to Claude with your questions.

## One assistant, two interfaces
The voice and typed CYRUS share their personality (`cyrus/persona.py`), `data/memory.json`
and `data/about-me.txt`. Anything remembered on either side reaches the other's next
prompt, with no restart.
- `data/shared-log.jsonl`: what was said by voice, which tools ran, shutdown triggers and
  errors. Secrets are redacted, it's trimmed to 200 entries, and replies from email, the
  calendar, Drive and the screen are never written to it. The typed session can read it.
- `data/desktop-summary.jsonl`: the typed session writes what it did with
  `python -m cyrus.app summary "..."`. The voice side loads the latest as information only.
- `data/handoff.jsonl`: say "pass this to the desktop: ..." to queue a task for the typed
  session (`python -m cyrus.app handoff list` shows it). The typed session passes tasks back with
  `python -m cyrus.app handoff "..."`; say "check the handoff" to hear them. Only your own
  words can queue a task by voice, and nothing queued runs by itself.

When the model decides CYRUS should turn off, it asks "Shut me down?" and needs a yes.
Every shutdown trigger is logged with the words heard (`shutdown` entries in the log).

## Backup and restore
These live only on this laptop: `data/memory.json`, `data/about-me.txt`, `data/drafts`,
`data/reminders.json`, `data/changes`, `data/gaps.jsonl` and `~/.config/cyrus/api_key`.
The backup holds your API key, so keep it somewhere private (`/mnt/backup` is an example).

    tar czf /mnt/backup/cyrus-backup.tgz -C ~/Projects/cyrus data/memory.json data/about-me.txt data/drafts data/reminders.json data/changes data/gaps.jsonl -C ~/.config/cyrus api_key
    tar xzf /mnt/backup/cyrus-backup.tgz -C ~/Projects/cyrus data && mkdir -p ~/.config/cyrus && tar xzf /mnt/backup/cyrus-backup.tgz -C ~/.config/cyrus api_key

The terminal `cyrus` has no offline fallback, because it is Claude Code itself.

## Unlock greeting
`cyrus-unlock.service` greets you when you unlock, listens for a few seconds
(`AFTER_GREETING` in `cyrus/voice.py`), and turns CYRUS off if you say nothing.
To disable: `systemctl --user disable --now cyrus-unlock`

## While the screen is locked
CYRUS only does the time and date, battery level, timers and reminders (including
listing and cancelling them), and weather. Everything else is turned down.

## Reviewing drafted tools
Say "build a tool that ...". The draft goes to `data/drafts/` and never runs until
you approve it in a terminal with `python -m cyrus.drafts`.

Reminders are restored at login if the laptop rebooted.

## Interrupting
Say "Cyrus, stop" while it's talking. Works best with headphones.

## Calendar
Put your calendar's private .ics link in `~/.config/cyrus/calendar_links`, one per line.
- Google: calendar settings, your calendar, "Secret address in iCal format"
- iCloud: share the calendar, turn on "Public Calendar", copy the link

## Personality
Say "act like a pirate", "be more cheerful" or "go back to normal". It stays
until you change it.

## Changing its own code
Just ask: "write an Omarchy widget that shows my battery", "I want you to be able
to flip a coin". Accepted bar widgets are installed on your bar.

To talk an idea through first, say "let's plan a feature" (or "I have an idea").
Take your time, answer its questions, then say "add it", or "never mind".

Say "change your code so ..." (or "add it" after talking an idea over). Claude Code
edits a copy, then a terminal shows the change. Touch the fingerprint sensor to
accept (Ctrl+C throws it away): the tests run, and if they pass CYRUS restarts
with it. "Undo that change" reverts it. If CYRUS ever won't start:
`.venv/bin/python -m cyrus.selfedit undo`

Accepting needs an enrolled fingerprint (`omarchy-setup-fingerprint`). There's no
keyboard fallback.

## Publishing a clean copy
    python -m cyrus.app publish [--target DIR] [--init | --release REPO] [--no-personal-list]

This section is for the project owner. `share-exclude.txt` (the owner's private list of what
to leave out) exists only in the owner's checkout; it is never part of the clean copy, so
friends don't have it and don't need it.

Builds a copy of the committed HEAD (never the working tree, so `data/` and other untracked
files can't leak) in a new temporary folder, or an empty `--target` folder. Everything listed
in `share-exclude.txt`, and that file itself, is left out. The copy is then scanned for personal
strings and keys (key patterns and personal-looking email addresses are built in; every file in
the copy is scanned, including `cyrus/publish.py` and its test); it prints the location, what
was left out and each hit with file and line, and exits non-zero if there were any. `--init`,
only with zero hits, also starts a fresh git history in the copy with one commit, "Initial
release", by CYRUS. Use `--init` for the very first release only: a fresh history on every
release would make `git pull --ff-only` fail for friends.

For later releases use `--release REPO`, where REPO is a local git clone of the public
repository. It refuses (non-zero exit) on any scan hit, a missing personal strings file (unless
`--no-personal-list`), a REPO that isn't a git repo, has uncommitted changes or doesn't have
`master` checked out. Otherwise it makes REPO's files match the clean copy (adding, changing and
removing files, never touching `.git`) and, if anything changed, adds one ordinary commit on top
of the existing history by CYRUS: "Update", plus the one-line summaries of the commits since the
last release when they can be found. That message is scanned for personal strings too, and a hit
refuses. It prints the commit hash and how many files were added, changed and removed, or says
nothing changed and makes no commit. You push it yourself. Neither mode adds a remote, pushes or
uses the network.

Your own names and handles are never kept in the repo. Put them, one per line, in
`~/.config/cyrus/personal-strings.txt` (or the file named by `CYRUS_PERSONAL_STRINGS`).
Blank lines and `#` comments are ignored; matching ignores case and also finds the text with
dots, dashes, underscores or spaces between the letters. For example:

    # names and handles to keep out of the public copy
    Alex Example
    zebra-handle
    alex@example.org

Also checked without a file: your home folder path, your login name (4+ letters), and the
`git config user.email` address and its part before the `@`. Without the file the scan warns
that only generic checks ran, and `--init` and `--release` refuse unless the file exists and isn't empty or
you pass `--no-personal-list`.

## Syncing between machines
Keep CYRUS's code in a git repo with an `origin` (for example a private GitHub repo).
After you accept a change, CYRUS pushes it to origin, but only if the file `data/auto-push`
exists (an empty file is enough). Without it nothing is ever pushed. On the other machine say "update
yourself" (or "pull the latest updates"): it says what's new and pulls only after your yes,
then restarts. "Check for updates" only looks. In a terminal:
`.venv/bin/python -m cyrus.app check` and `.venv/bin/python -m cyrus.app update`.
It only fast-forwards, and won't pull if its folder has unsaved changes or both sides changed.
If an update changes `requirements.txt`, run `bash install.sh` again to install the new packages.
Your `data/` (memory, API key, logs) is never part of the repo.

## Email and iCloud calendar
Run `.venv/bin/python -m cyrus.accounts` and enter app passwords. They're saved in
`~/.config/cyrus/accounts.json` (readable only by you). CYRUS can read but never send
or delete. Asking it to summarize an email sends that email's text to Claude.

## Google Drive
Personal Google accounts only (schools usually block this). One-time setup:
1. https://console.cloud.google.com : create a project.
2. Enable the Google Drive API, Google Docs API and Google Sheets API.
3. Google Auth Platform: Get started, audience External. Then Audience, Publish app
   (otherwise the sign-in expires every week).
4. Clients, Create client, type Desktop app, then Download JSON.
5. `.venv/bin/python -m cyrus.gdrive`

CYRUS can read docs and sheets, add rows or lines, change a cell and replace words.
Every change is read back and needs a spoken yes. It can't delete or share files.

The typed CYRUS also has `drive create`, `append`, `update`, `rename` and `move`, only
when you explicitly ask, and it confirms the file and change first. Renaming and moving
need the full Drive scope, so if you signed in before this, run
`.venv/bin/python -m cyrus.gdrive` again.
