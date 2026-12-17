#!/usr/bin/env bash
# CYRUS setup script. Run it with:  bash install.sh   (works even without the executable
# bit and from fish). Intent: it should also be marked executable (chmod +x install.sh).
# Targets Omarchy Linux (Arch), Linux Mint and Pop!_OS. Runs as the normal user, never uses
# sudo, never installs system packages (on Mint and Pop it only lists the missing ones).
# Safe to run again: it refreshes things and skips finished work.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
HOME_DIR="${HOME:?HOME is not set}"

YES=0
START=0
NOVOICE=0
DRY=0
UNINSTALL=0

DONE=()
SKIPPED=()
FAILED=()

KOKORO_BASE="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
MODEL_DIR="$ROOT/models/kokoro"
MODEL_FILES=("kokoro-v1.0.onnx" "voices-v1.0.bin")
VOICE_PKG_RE='^(faster-whisper|kokoro-onnx|sounddevice|numpy)([<>=!~ ;[].*)?$'

BIN_LINK="$HOME_DIR/.local/bin/cyrus"
APP_DIR="$HOME_DIR/.local/share/applications"
ICON_DIR="$HOME_DIR/.local/share/icons/hicolor/scalable/apps"
UNIT_DIR="$HOME_DIR/.config/systemd/user"
PLUGIN_DIR="$HOME_DIR/.config/omarchy/plugins"
PANEL_LINK="$HOME_DIR/Projects/cyrus"
WIDGETS=("cyrus.bar" "cyrus.panel")
UNITS=("cyrus.service" "cyrus-unlock.service")

usage() {
  cat <<'EOF'
Usage: bash install.sh [options]

Sets up CYRUS from this checkout. Never uses sudo and never installs system packages
(on Linux Mint and Pop!_OS it lists the missing apt packages and the command to get them).
Safe to run again (for example after "update yourself" to pick up new requirements).

Options:
  --yes        accept the default answer to every question (no prompts). Still never
               installs system packages and never starts the service unless --start.
  --start      enable and start the CYRUS services without asking
  --no-voice   typed chat only: skip speech packages, voice models and the services
  --dry-run    print every action without changing anything (no downloads, no writes)
  --uninstall  remove what this script installed (asks first). Never touches data/,
               the checkout, models/ or ~/.config/cyrus
  --help       show this text
EOF
}

for arg in "$@"; do
  case "$arg" in
    --yes|-y) YES=1 ;;
    --start) START=1 ;;
    --no-voice) NOVOICE=1 ;;
    --dry-run) DRY=1 ;;
    --uninstall) UNINSTALL=1 ;;
    --help|-h) usage; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; usage >&2; exit 2 ;;
  esac
done

# ---------- small helpers ----------
# Note: functions called from "if" run without errexit, so each step checks its own
# commands with || and reports instead of aborting the whole script.
say() { printf '%s\n' "$*"; }
step() { printf '\n== Step %s: %s ==\n' "$1" "$2"; }
ok() { DONE+=("$1"); say "  OK: $1"; }
skip() { SKIPPED+=("$1"); say "  Skipped: $1"; }
fail() { FAILED+=("$1"); say "  FAILED: $1"; }
have() { command -v "$1" >/dev/null 2>&1; }

ask() { # ask "question" default(y|n)
  local q="$1" def="${2:-n}" ans=""
  if [ "$YES" = 1 ]; then
    say "  $q -> $def (--yes)"
    [ "$def" = y ]
    return
  fi
  if [ ! -t 0 ]; then
    say "  $q -> no (no terminal to ask on)"
    return 1
  fi
  read -r -p "  $q [y/n, default $def] " ans || ans=""
  ans="${ans:-$def}"
  case "$ans" in y|Y|yes|YES|Yes) return 0 ;; *) return 1 ;; esac
}

# put_file DEST LABEL CMD...: CMD prints the wanted content. Writes DEST (via .part),
# says so if it is already identical, and asks before replacing a different file.
put_file() {
  local dest="$1" label="$2"
  shift 2
  if [ -e "$dest" ] || [ -L "$dest" ]; then
    if [ -L "$dest" ] || [ ! -f "$dest" ]; then
      fail "$label: $dest exists and is not a plain file, left alone"
      return 0
    fi
    if "$@" | cmp -s - "$dest"; then
      ok "$label already up to date"
      return 0
    fi
    say "  $label exists but differs from this checkout's version:"
    { "$@" | diff -u "$dest" - | head -n 20; } || true
    if ! ask "Replace $dest (a backup is kept as .bak)?" y; then
      skip "$label (kept your different file)"
      return 0
    fi
    if [ "$DRY" = 1 ]; then
      say "  [dry-run] would back up and replace $dest"
      return 0
    fi
    cp -p "$dest" "$dest.bak" || { fail "$label: could not make a backup"; return 0; }
  elif [ "$DRY" = 1 ]; then
    say "  [dry-run] would write $dest"
    return 0
  fi
  mkdir -p "$(dirname "$dest")" || { fail "$label: could not create the folder"; return 0; }
  if "$@" >"$dest.part" && mv -f "$dest.part" "$dest"; then
    ok "$label installed: $dest"
  else
    rm -f "$dest.part"
    fail "$label: could not write $dest"
  fi
}

is_omarchy() {
  have omarchy-version || [ -d "$HOME_DIR/.local/share/omarchy" ] || [ -d /usr/share/omarchy ]
}

os_field() { # os_field ID -> that value from /etc/os-release (empty if there is none)
  [ -r /etc/os-release ] || return 0
  grep -E "^$1=" /etc/os-release | head -n 1 | cut -d= -f2- | tr -d '"' || true
}

distro_family() { # arch (Omarchy, Arch), debian (Mint, Pop!_OS, Ubuntu, Debian) or other
  local ids
  ids=" $(os_field ID) $(os_field ID_LIKE) "
  if is_omarchy; then echo arch; return 0; fi
  case "$ids" in
    *" arch "*|*" omarchy "*) echo arch ;;
    *" debian "*|*" ubuntu "*|*" linuxmint "*|*" pop "*) echo debian ;;
    *) echo other ;;
  esac
}

FAMILY="$(distro_family)"
case "$FAMILY" in
  arch) INSTALL_CMD="sudo pacman -S" ;;
  debian) INSTALL_CMD="sudo apt install" ;;
  *) INSTALL_CMD="(use your package manager to install)" ;;
esac

# What Mint and Pop!_OS need from apt. Only listed, never installed from here.
APT_PKGS=(python3-gi python3-venv libportaudio2 fprintd wmctrl xdotool libnotify-bin playerctl)

check_apt_packages() {
  local p missing=()
  if ! have dpkg-query; then
    say "  system packages: can't check (dpkg-query not found)"
    return 0
  fi
  for p in "${APT_PKGS[@]}"; do
    [ "$(dpkg-query -W -f='${Status}' "$p" 2>/dev/null || true)" = "install ok installed" ] || missing+=("$p")
  done
  if [ "${#missing[@]}" = 0 ]; then
    say "  system packages: all there (${APT_PKGS[*]})"
    return 0
  fi
  say "  system packages: missing ${missing[*]}"
  say "  To install them, run this yourself (CYRUS never runs sudo):"
  say "    sudo apt install ${missing[*]}"
  skip "system packages still to install: ${missing[*]}"
}

venv_python() { printf '%s' "$ROOT/.venv/bin/python"; }

render_unit() { # print a unit file with the real checkout path
  local esc
  esc="$(printf '%s' "$ROOT" | sed 's/[&|\\]/\\&/g')"
  sed "s|%h/Projects/cyrus|$esc|g" "$ROOT/$1"
}

unit_active() { have systemctl && systemctl --user is-active --quiet "$1" 2>/dev/null; }

# ---------- uninstall ----------
do_uninstall() {
  say "CYRUS uninstall. This removes only what install.sh put in your home folder:"
  say "  the cyrus launcher link, desktop entry, icon, the two service files and the"
  say "  two bar widget copies. data/, this checkout, models/ and ~/.config/cyrus stay."
  if ! ask "Remove them now?" y; then
    say "Nothing removed."
    return 0
  fi
  local f id
  if [ -L "$BIN_LINK" ] && [ "$(readlink -f "$BIN_LINK")" = "$ROOT/cyrus-app" ]; then
    if [ "$DRY" = 1 ]; then say "  [dry-run] would remove $BIN_LINK"; else rm -f "$BIN_LINK" && ok "removed $BIN_LINK"; fi
  else
    skip "launcher link (not ours or not there)"
  fi
  for f in "$APP_DIR/cyrus.desktop" "$ICON_DIR/cyrus.svg"; do
    if [ -f "$f" ] && [ ! -L "$f" ]; then
      if [ "$DRY" = 1 ]; then say "  [dry-run] would remove $f"; else rm -f "$f" && ok "removed $f"; fi
    else
      skip "$f (not there)"
    fi
  done
  for f in "${UNITS[@]}"; do
    if [ -f "$UNIT_DIR/$f" ] && [ ! -L "$UNIT_DIR/$f" ]; then
      if [ "$DRY" = 1 ]; then
        say "  [dry-run] would stop, disable and remove $UNIT_DIR/$f"
      else
        have systemctl && { systemctl --user disable --now "$f" >/dev/null 2>&1 || true; }
        rm -f "$UNIT_DIR/$f" && ok "removed $UNIT_DIR/$f"
      fi
    else
      skip "$f (not there)"
    fi
  done
  if [ "$DRY" != 1 ] && have systemctl; then
    systemctl --user daemon-reload >/dev/null 2>&1 || true
  fi
  for id in "${WIDGETS[@]}"; do
    if [ -d "$PLUGIN_DIR/$id" ] && [ ! -L "$PLUGIN_DIR/$id" ] \
       && diff -rq "$ROOT/omarchy-plugin/$id" "$PLUGIN_DIR/$id" >/dev/null 2>&1; then
      if [ "$DRY" = 1 ]; then say "  [dry-run] would remove $PLUGIN_DIR/$id"; else rm -rf "${PLUGIN_DIR:?}/$id" && ok "removed widget $id"; fi
    else
      skip "widget $id (not there, or changed since install)"
    fi
  done
  if [ -L "$PANEL_LINK" ] && [ "$(readlink -f "$PANEL_LINK")" = "$ROOT" ]; then
    if [ "$DRY" = 1 ]; then say "  [dry-run] would remove the link $PANEL_LINK"; else rm -f "$PANEL_LINK" && ok "removed link $PANEL_LINK"; fi
  fi
  return 0
}

# ---------- steps ----------
step1() {
  step 1 "Checking what you already have"
  local missing=0
  say "  System: $(os_field PRETTY_NAME) (${XDG_CURRENT_DESKTOP:-unknown desktop}, ${XDG_SESSION_TYPE:-unknown session})"
  have git && say "  git: found" || { say "  git: MISSING. Install it with: $INSTALL_CMD git (CYRUS updates need it)"; missing=1; }
  have curl && say "  curl: found" || { say "  curl: MISSING. Install it with: $INSTALL_CMD curl (needed to download models)"; missing=1; }
  if [ "$FAMILY" = debian ]; then check_apt_packages; fi
  # Optional: only remote control needs Tailscale. Never counts as missing, never installed here.
  if [ "$NOVOICE" != 1 ]; then
    if have tailscale; then
      say "  tailscale: found"
      if have systemctl && systemctl is-active --quiet tailscaled 2>/dev/null; then
        say "  tailscaled service: active"
      else
        say "  tailscaled service: not active (start it with: sudo systemctl enable --now tailscaled)"
      fi
      if timeout 10 tailscale status >/dev/null 2>&1; then
        say "  tailscale: logged in"
      else
        say "  tailscale: not logged in (run: sudo tailscale up)"
      fi
    else
      if [ "$FAMILY" = debian ]; then
        say "  tailscale: not installed (optional, needed for remote control between your CYRUS devices). Follow https://tailscale.com/download/linux, then: sudo systemctl enable --now tailscaled && sudo tailscale up"
      else
        say "  tailscale: not installed (optional, needed for remote control between your CYRUS devices). Install with: sudo pacman -S tailscale && sudo systemctl enable --now tailscaled && sudo tailscale up"
      fi
    fi
  fi
  if have uv; then
    say "  uv: found"
  else
    say "  uv: missing (needed to build the Python environment)"
    if have python3.12; then say "  python 3.12: found"; else say "  python 3.12: not found (uv can fetch it)"; fi
    say "  uv is a small user-level tool from astral.sh. It installs into ~/.local/bin."
    if ask "Install uv for you now with its official installer (curl https://astral.sh/uv/install.sh)?" y; then
      if [ "$DRY" = 1 ]; then
        say "  [dry-run] would download and run the uv installer"
      elif have curl; then
        local tmp
        tmp="$(mktemp -d)" || tmp=""
        if [ -n "$tmp" ] && curl -fsSL --retry 3 -o "$tmp/uv-install.sh" https://astral.sh/uv/install.sh && sh "$tmp/uv-install.sh"; then
          PATH="$HOME_DIR/.local/bin:$PATH"
          have uv && ok "uv installed" || fail "uv installer ran but uv is not on PATH"
        else
          fail "could not install uv. Get it from https://docs.astral.sh/uv/ (or: sudo pacman -S uv)"
        fi
        [ -z "$tmp" ] || rm -rf "$tmp"
      else
        fail "cannot install uv without curl"
      fi
    else
      skip "uv install (the Python environment step will be skipped without it)"
    fi
  fi
  if have systemctl; then
    if systemctl --user show-environment >/dev/null 2>&1; then
      say "  systemctl --user: working"
    else
      say "  systemctl --user: found but no user session reachable right now (log in on the desktop to use the service)"
    fi
  else
    say "  systemctl: MISSING. The background service needs systemd."
    missing=1
  fi
  if is_omarchy; then
    say "  Omarchy: found"
  else
    say "  Omarchy: not detected. Continuing without the Omarchy bar widgets. Window control depends on your desktop (see the README)."
  fi
  if have claude; then
    say "  Claude Code: found"
  else
    say "  Claude Code: not found. Typed chat and self-changes need it: https://docs.claude.com/en/docs/claude-code/overview (optional for now)"
  fi
  [ "$missing" = 0 ] && ok "prerequisites checked" || skip "some prerequisites are missing (see above)"
  return 0
}

step2() {
  step 2 "Python environment (.venv) and packages"
  local py pkgs=() line
  py="$(venv_python)"
  if [ ! -f "$ROOT/requirements.txt" ]; then
    fail "requirements.txt is missing from $ROOT"
    return 0
  fi
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in ''|'#'*) continue ;; esac
    if [ "$NOVOICE" = 1 ] && printf '%s' "$line" | grep -Eq "$VOICE_PKG_RE"; then continue; fi
    pkgs+=("$line")
  done <"$ROOT/requirements.txt"
  if [ "$NOVOICE" = 1 ]; then
    say "  --no-voice: skipping the speech packages. Saying \"Hey Cyrus\" will not work until you run bash install.sh without it."
  fi
  if [ "$DRY" = 1 ]; then
    [ -x "$py" ] && say "  [dry-run] .venv already exists" || say "  [dry-run] would run: uv venv --python 3.12 $ROOT/.venv"
    say "  [dry-run] would install: ${pkgs[*]}"
    return 0
  fi
  if ! have uv; then
    fail "uv is not available, so the environment was not built. Install uv (https://docs.astral.sh/uv/) and run this again"
    return 0
  fi
  if [ -x "$py" ]; then
    say "  .venv already exists, keeping it"
  else
    say "  Creating .venv with Python 3.12 ..."
    uv venv --python 3.12 "$ROOT/.venv" || { fail "could not create .venv"; return 0; }
  fi
  say "  Installing packages (already installed ones are left as they are) ..."
  if uv pip install --python "$py" "${pkgs[@]}"; then
    ok "Python packages installed in .venv"
  else
    fail "package install failed (check your internet connection and run again)"
  fi
  return 0
}

step3() {
  step 3 "Kokoro voice models"
  if [ "$NOVOICE" = 1 ]; then skip "voice models (--no-voice)"; return 0; fi
  local f missing=() url
  for f in "${MODEL_FILES[@]}"; do
    [ -s "$MODEL_DIR/$f" ] || missing+=("$f")
  done
  if [ "${#missing[@]}" = 0 ]; then ok "voice models already present"; return 0; fi
  say "  Missing: ${missing[*]}. The download is about 340 MB in total."
  if [ "$DRY" = 1 ]; then
    say "  [dry-run] would download to $MODEL_DIR: ${missing[*]}"
    return 0
  fi
  if ! have curl; then fail "curl is needed to download the voice models"; return 0; fi
  if ! ask "Download the voice models now?" y; then skip "voice models (you said no)"; return 0; fi
  mkdir -p "$MODEL_DIR" || { fail "could not create $MODEL_DIR"; return 0; }
  for f in "${missing[@]}"; do
    url="$KOKORO_BASE/$f"
    say "  Downloading $f (an interrupted download resumes next time) ..."
    if curl -fL --retry 3 -C - -o "$MODEL_DIR/$f.part" "$url" && mv -f "$MODEL_DIR/$f.part" "$MODEL_DIR/$f"; then
      ok "downloaded $f"
    else
      fail "download of $f did not finish. Run bash install.sh again to resume"
    fi
  done
  return 0
}

step4() {
  step 4 "The cyrus command (~/.local/bin/cyrus)"
  local target="$ROOT/cyrus-app"
  if [ -L "$BIN_LINK" ] && [ "$(readlink -f "$BIN_LINK")" = "$target" ]; then
    ok "launcher link already points here"
    return 0
  fi
  if [ -e "$BIN_LINK" ] || [ -L "$BIN_LINK" ]; then
    skip "launcher link: $BIN_LINK already exists and is not a link to this checkout, left alone"
    return 0
  fi
  if [ "$DRY" = 1 ]; then say "  [dry-run] would link $BIN_LINK -> $target"; return 0; fi
  mkdir -p "$(dirname "$BIN_LINK")" && ln -s "$target" "$BIN_LINK" \
    && ok "linked $BIN_LINK -> $target" || fail "could not create the launcher link"
  case ":$PATH:" in
    *":$HOME_DIR/.local/bin:"*) ;;
    *) say "  Note: $HOME_DIR/.local/bin is not in your PATH yet." ;;
  esac
  return 0
}

step5() {
  step 5 "Desktop entry and icon"
  put_file "$APP_DIR/cyrus.desktop" "desktop entry" cat "$ROOT/cyrus.desktop"
  put_file "$ICON_DIR/cyrus.svg" "icon" cat "$ROOT/gui/cyrus.svg"
  return 0
}

step6() {
  step 6 "Background service (systemd user)"
  if [ "$NOVOICE" = 1 ]; then skip "services (--no-voice)"; return 0; fi
  case "$ROOT" in
    *[[:space:]%]*) fail "the checkout path has spaces or % in it, which systemd units can't handle: $ROOT"; return 0 ;;
  esac
  local u
  for u in "${UNITS[@]}"; do
    put_file "$UNIT_DIR/$u" "$u" render_unit "$u"
  done
  if [ "$DRY" = 1 ]; then
    say "  [dry-run] would run: systemctl --user daemon-reload"
  elif have systemctl; then
    systemctl --user daemon-reload >/dev/null 2>&1 && ok "systemd reloaded" || fail "systemctl --user daemon-reload failed (no user session?)"
  else
    fail "systemctl not found"
    return 0
  fi
  if [ "$START" = 1 ] || ask "Start CYRUS now and at login?" n; then
    if [ "$DRY" = 1 ]; then
      say "  [dry-run] would run: systemctl --user enable --now cyrus cyrus-unlock"
    elif systemctl --user enable --now cyrus.service cyrus-unlock.service; then
      ok "CYRUS enabled and started"
    else
      fail "could not start the services (check: journalctl --user -u cyrus)"
    fi
  else
    skip "starting the service (not enabled or started). Later: systemctl --user enable --now cyrus"
    if unit_active cyrus.service; then
      say "  CYRUS is running with its old code. Restart it with: systemctl --user restart cyrus"
    fi
  fi
  return 0
}

step7() {
  step 7 "Omarchy bar widgets"
  if ! is_omarchy; then skip "bar widgets (Omarchy only, so left out on $(os_field PRETTY_NAME))"; return 0; fi
  local id pending=()
  for id in "${WIDGETS[@]}"; do
    if [ -d "$PLUGIN_DIR/$id" ] && diff -rq "$ROOT/omarchy-plugin/$id" "$PLUGIN_DIR/$id" >/dev/null 2>&1; then
      say "  $id is already installed and identical"
    else
      pending+=("$id")
    fi
  done
  if [ "${#pending[@]}" = 0 ]; then
    ok "bar widgets already up to date"
  elif ask "Install or refresh the bar widgets (${pending[*]}) in $PLUGIN_DIR?" y; then
    for id in "${pending[@]}"; do
      if [ "$DRY" = 1 ]; then
        say "  [dry-run] would copy omarchy-plugin/$id to $PLUGIN_DIR/$id"
      elif mkdir -p "$PLUGIN_DIR/$id" && cp -R "$ROOT/omarchy-plugin/$id/." "$PLUGIN_DIR/$id/"; then
        ok "widget $id installed"
      else
        fail "could not copy widget $id"
      fi
    done
    say "  Add \"CYRUS\" and \"CYRUS panel\" to your bar from Omarchy's bar settings."
  else
    skip "bar widgets (you said no)"
  fi
  # The panel widget looks for CYRUS in ~/Projects/cyrus.
  if [ "$ROOT" != "$HOME_DIR/Projects/cyrus" ]; then
    if [ -L "$PANEL_LINK" ] && [ "$(readlink -f "$PANEL_LINK")" = "$ROOT" ]; then
      say "  ~/Projects/cyrus already points to this checkout"
    elif [ ! -e "$PANEL_LINK" ] && [ ! -L "$PANEL_LINK" ]; then
      if [ "$DRY" = 1 ]; then
        say "  [dry-run] would link $PANEL_LINK -> $ROOT"
      else
        mkdir -p "$HOME_DIR/Projects" && ln -s "$ROOT" "$PANEL_LINK" \
          && ok "linked ~/Projects/cyrus -> $ROOT (the panel widget needs it)" \
          || fail "could not link ~/Projects/cyrus"
      fi
    else
      say "  WARNING: ~/Projects/cyrus already exists and is not this checkout, so the CYRUS panel widget will not find CYRUS."
      skip "~/Projects/cyrus link"
    fi
  fi
  return 0
}

step8() {
  step 8 "First-run profile"
  if [ -e "$ROOT/data/about-me.txt" ]; then skip "profile setup (data/about-me.txt already exists)"; return 0; fi
  if [ ! -t 0 ] || [ ! -t 1 ]; then
    skip "profile setup (no terminal). Later: cd \"$ROOT\" && .venv/bin/python -m cyrus.app setup"
    return 0
  fi
  if [ "$DRY" = 1 ]; then say "  [dry-run] would run: python -m cyrus.app setup"; return 0; fi
  if [ ! -x "$(venv_python)" ]; then fail "profile setup needs the .venv from step 2"; return 0; fi
  if (cd "$ROOT" && "$(venv_python)" -m cyrus.app setup); then ok "profile saved"; else fail "profile setup did not finish"; fi
  return 0
}

step9() {
  step 9 "Optional offline chat model (Ollama)"
  if ! have ollama; then
    skip "local model (Ollama is optional, not installed. See https://ollama.com if you want offline chat)"
    return 0
  fi
  if ! ask "Install the offline chat models with Ollama?" n; then skip "local models"; return 0; fi
  local m
  for m in qwen2.5:3b qwen2.5:1.5b; do
    if [ "$DRY" = 1 ]; then say "  [dry-run] would run: ollama pull $m"; continue; fi
    if ollama pull "$m"; then ok "pulled $m"; else fail "ollama pull $m failed (is the ollama service running?)"; fi
  done
  return 0
}

summary() {
  step 10 "Summary"
  local x
  say "  Installed or checked:"
  for x in ${DONE[@]+"${DONE[@]}"}; do say "    - $x"; done
  say "  Skipped:"
  for x in ${SKIPPED[@]+"${SKIPPED[@]}"}; do say "    - $x"; done
  if [ "${#FAILED[@]}" -gt 0 ]; then
    say "  Failed:"
    for x in "${FAILED[@]}"; do say "    - $x"; done
  fi
  if [ "$NOVOICE" = 1 ]; then
    say "  Not available because of --no-voice: speech, \"Hey Cyrus\" and the background service."
  fi
  if [ "$DRY" = 1 ]; then say "  (dry run: nothing was changed)"; fi
  say ""
  say "Try these:"
  say "  1. Open \"CYRUS\" from the app launcher, or run: cyrus window"
  say "  2. Start voice: systemctl --user start cyrus"
  say "  3. Update later: cd \"$ROOT\" && .venv/bin/python -m cyrus.app update   (then bash install.sh again)"
}

# ---------- main ----------
say "CYRUS setup. Checkout: $ROOT"
[ "$DRY" = 0 ] || say "Dry run: nothing will be changed."

if [ "$UNINSTALL" = 1 ]; then
  step "U" "Uninstall"
  do_uninstall || true
  summary
  [ "$DRY" = 1 ] || [ "${#FAILED[@]}" = 0 ] || exit 1
  exit 0
fi

step1 || fail "step 1 stopped unexpectedly"
step2 || fail "step 2 stopped unexpectedly"
step3 || fail "step 3 stopped unexpectedly"
step4 || fail "step 4 stopped unexpectedly"
step5 || fail "step 5 stopped unexpectedly"
step6 || fail "step 6 stopped unexpectedly"
step7 || fail "step 7 stopped unexpectedly"
step8 || fail "step 8 stopped unexpectedly"
step9 || fail "step 9 stopped unexpectedly"
summary

if [ "$DRY" = 0 ] && [ "${#FAILED[@]}" -gt 0 ]; then exit 1; fi
exit 0
