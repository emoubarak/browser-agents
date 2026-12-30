#!/bin/sh
# Browsie, from nothing to an open app:
#   curl -fsSL https://raw.githubusercontent.com/mahdidaemon/browsie/main/install.sh | sh
# It asks before using sudo, installs in ~/browsie, and is safe to run again (it then updates).
# BROWSIE_DIR: another folder. BROWSIE_YES=1: answer yes to the question. BROWSIE_REPO: another git address.
set -eu

DIR=${BROWSIE_DIR:-$HOME/browsie}
REPO=${BROWSIE_REPO:-https://github.com/mahdidaemon/browsie.git}

say() { printf '%s\n' "$*"; }
stop() { printf '\n%s\n' "$*" >&2; exit 1; }
have() { command -v "$1" >/dev/null 2>&1; }

confirm() {   # the script itself comes on stdin (curl | sh): the answer is read from the terminal
  [ "${BROWSIE_YES:-}" = 1 ] && return 0
  (: </dev/tty) 2>/dev/null || return 1
  printf '%s [Y/n] ' "$1" >/dev/tty
  read -r answer </dev/tty || return 1
  case $answer in ''|y|Y|yes|Yes|YES) return 0 ;; *) return 1 ;; esac
}

main() {
  [ "$(uname -s)" = Linux ] || stop "Browsie runs on Linux, and on Windows through WSL (install.ps1). Not on $(uname -s) yet."
  case $(uname -r) in *Microsoft) stop "This is WSL 1, which cannot run the browsers. In PowerShell: wsl --set-version ${WSL_DISTRO_NAME:-Ubuntu} 2" ;; esac
  case $(uname -m) in x86_64|amd64) ;; *) stop "Browsie needs a 64-bit Intel or AMD computer: Google publishes no Chrome for Linux on $(uname -m)." ;; esac
  # in WSL the PATH ends with Windows' folders: Docker Desktop leaves there a `docker` that does not run here
  case $(uname -r) in *microsoft*) PATH=$(printf %s "$PATH" | tr : '\n' | grep -v '^/mnt/[a-z]/' | paste -sd: -); export PATH ;; esac
  [ "$(id -u)" != 0 ] || stop "Run this as your normal user, not as root: the browsers belong to your account."

  need=
  have git || need="git"
  have podman || have docker || need="$need podman"
  need=${need# }
  if [ -n "$need" ]; then
    if have apt-get; then cmd="sudo apt-get install -y $need"; update="sudo apt-get update -qq"
    elif have dnf; then cmd="sudo dnf install -y $need"; update=:
    elif have pacman; then cmd="sudo pacman -S --needed --noconfirm $need"; update=:
    elif have zypper; then cmd="sudo zypper install -y $need"; update=:
    else stop "Browsie needs: $need. Install it with your system's package manager, then run this again."
    fi
    say "Browsie needs one more thing on this computer: $need"
    if confirm "Run: $cmd ?"; then
      $update </dev/null || true
      $cmd </dev/null || stop "That did not work. Install $need, then run this again."
    else
      stop "Nothing was changed. When you are ready: $cmd, then run this again."
    fi
  fi

  PATH="$HOME/.local/bin:$PATH"; export PATH
  if ! have uv; then
    say "Installing uv, the Python runner Browsie uses (in ~/.local/bin)..."
    if have curl; then curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1
    else wget -qO- https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; fi || true
    have uv || stop "uv could not be installed. See https://docs.astral.sh/uv/, then run this again."
  fi

  if [ -d "$DIR/.git" ]; then
    say "Updating Browsie in $DIR..."
    git -C "$DIR" pull --quiet --ff-only </dev/null || stop "$DIR has changes of its own, so it was left as it is. Start it with: $DIR/bin/admin start"
  elif [ -e "$DIR" ]; then
    stop "$DIR already exists and is not Browsie. Choose another folder: BROWSIE_DIR=~/somewhere"
  else
    say "Downloading Browsie to $DIR..."
    git clone --quiet --branch main "$REPO" "$DIR" </dev/null || stop "The download failed. Check your connection, then run this again."
  fi
  exec "$DIR/bin/admin" start </dev/null
}

main "$@"
