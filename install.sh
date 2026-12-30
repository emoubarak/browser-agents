#!/bin/sh
# Browsie, from nothing to an open app:
#   curl -fsSL https://raw.githubusercontent.com/mahdidaemon/browsie/main/install.sh | sh
# It asks before using sudo, installs in ~/browsie, and is safe to run again (it then updates).
# BROWSIE_DIR: another folder. BROWSIE_YES=1: answer yes to the question. BROWSIE_REPO, BROWSIE_BRANCH: another git address,
# another branch.
# On a Mac it first sets up a small Linux virtual machine (Lima, in ~/.browsie), then runs itself again inside it.
# BROWSIE_INSTALL_SH: another address for that second run.
set -eu

DIR=${BROWSIE_DIR:-$HOME/browsie}
REPO=${BROWSIE_REPO:-https://github.com/mahdidaemon/browsie.git}
BRANCH=${BROWSIE_BRANCH:-main}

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

LIMA=2.3.2   # with the checksum of each archive, from its release page (SHA256SUMS)
LIMA_arm64=40fcf4757d218735382c25ac69b82eb6cff87e85f55eb476352372080d92cf51
LIMA_x86_64=ee8fdd7001c04ae27056b212cef451a5453fa9533858a2d74773dc8a179f9f6f

mac() {
  [ "$(id -u)" != 0 ] || stop "Run this as your normal user, not with sudo."
  version=$(sw_vers -productVersion)
  [ "${version%%.*}" -ge 14 ] || stop "Browsie needs macOS 14 or later (this is $version)."
  arch=x86_64   # asked to the chip: a Terminal opened with Rosetta says x86_64 on Apple silicon too
  [ "$(sysctl -n hw.optional.arm64 2>/dev/null || true)" != 1 ] || arch=arm64
  ram=$(($(sysctl -n hw.memsize) / 1073741824))
  [ "$ram" -ge 8 ] || stop "Browsie needs a Mac with 8 GB of memory or more (this one has $ram)."
  own=$HOME/.browsie; vm=$own/lima-$LIMA/bin/limactl
  unset LIMA_HOME   # the start at login would not know it: always ~/.lima
  known=; [ ! -d "$HOME/.lima/browsie" ] || known=1   # whatever the version of Lima that made it
  state=; [ ! -x "$vm" ] || state=$("$vm" list browsie --format '{{.Status}}' 2>/dev/null || true)
  if [ "$state" != Running ] && nc -z 127.0.0.1 8090 >/dev/null 2>&1; then
    # a virtual machine started by an earlier version of Lima runs too
    [ -n "$known" ] && [ -S "$HOME/.lima/browsie/ha.sock" ] && [ ! -x "$vm" ] || stop "Port 8090 is already used by another program. Close it, then run this again."
  fi

  if [ -z "$known" ]; then
    say "On a Mac, Browsie runs in a small Linux virtual machine of its own, in the background."
    say "It takes about 10 GB of disk and, while it runs, up to half of the memory. It is kept in ~/.lima and ~/.browsie."
    confirm "Set it up now?" || stop "Nothing was changed."
  fi
  if [ ! -x "$vm" ]; then
    say "Downloading Lima, which runs the virtual machine (in ~/.browsie)..."
    eval "sum=\$LIMA_$arch"
    mkdir -p "$own/lima-$LIMA"
    curl -fsSL -o "$own/lima.tar.gz" "https://github.com/lima-vm/lima/releases/download/v$LIMA/lima-$LIMA-Darwin-$arch.tar.gz" || stop "The download failed. Check your connection, then run this again."
    [ "$(shasum -a 256 "$own/lima.tar.gz" | cut -d' ' -f1)" = "$sum" ] || stop "The download of Lima is damaged. Run this again."
    tar -xzf "$own/lima.tar.gz" -C "$own/lima-$LIMA" && rm "$own/lima.tar.gz"
  fi
  if [ -z "$known" ]; then
    say "Preparing the virtual machine (a few minutes)..."
    cpus=$(($(sysctl -n hw.ncpu) / 2)); [ "$cpus" -ge 2 ] || cpus=2
    memory=$((ram / 2)); [ "$memory" -le 8 ] || memory=8
    # no folder of the Mac inside it: what a page makes the browser do stays in there
    # and only the ports a person opens: the app, the take-over page, the browsers' screens
    ports='{"proto":"any","guestPortRange":[8090,8095]},{"proto":"any","guestPortRange":[6301,6400]},{"proto":"any","guestPortRange":[7301,7400]}'
    "$vm" start --tty=false --log-level=warn --name=browsie --cpus="$cpus" --memory="$memory" --disk=60 --mount-none --containerd=none \
      --set ".portForwards=[$ports,{\"guestIP\":\"0.0.0.0\",\"guestIPMustBeZero\":false,\"proto\":\"any\",\"ignore\":true}]" template:ubuntu-24.04 </dev/null ||
      stop "The virtual machine did not start. To begin again: $vm delete --force browsie, then run this again."
  elif [ "$("$vm" list browsie --format '{{.Status}}' 2>/dev/null)" != Running ]; then
    "$vm" start --tty=false --log-level=warn browsie </dev/null || stop "The virtual machine did not start. See: $vm start browsie"
  fi
  login="Browsie starts when you log in to this Mac."
  "$vm" --tty=false --log-level=warn autostart enable browsie </dev/null >/dev/null ||
    login="Browsie will not start by itself when you log in to this Mac. To start it: $vm start browsie"

  # two short commands: Browsie's own, and a terminal in its Linux (to install your AI there)
  printf '#!/bin/sh\n# Browsie commands, from the Mac: ~/.browsie/admin doctor\nexec "%s" shell --workdir / browsie env -u SSH_CONNECTION "BROWSIE_ADMIN=~/.browsie/admin" sh -c '"'"'exec "$HOME/browsie/bin/admin" "$@"'"'"' admin "$@"\n' "$vm" >"$own/admin"
  printf '#!/bin/sh\n# A terminal in the Linux of Browsie\nexec "%s" shell --workdir / browsie "$@"\n' "$vm" >"$own/linux"
  chmod +x "$own/admin" "$own/linux"

  lang=$(defaults read -g AppleLocale 2>/dev/null || true)
  # to a file first: `curl | sh` succeeds when the download failed
  "$own/linux" env -u SSH_CONNECTION BROWSIE_YES=1 BROWSIE_OPEN_TO=/tmp/browsie-link "BROWSIE_ADMIN=~/.browsie/admin" "BROWSIE_REPO=$REPO" "BROWSIE_BRANCH=$BRANCH" "BROWSIE_LANG=$lang" \
    "BROWSIE_SH=${BROWSIE_INSTALL_SH:-https://raw.githubusercontent.com/mahdidaemon/browsie/main/install.sh}" \
    sh -c 'cd && rm -f $BROWSIE_OPEN_TO && f=$(mktemp) && curl -fsSL -o $f $BROWSIE_SH && sh $f; code=$?; rm -f $f; exit $code' </dev/null ||
    stop "Browsie was not installed. Fix what is said above, then run this again."
  link=$("$own/linux" cat /tmp/browsie-link </dev/null 2>/dev/null || true)
  [ -z "$link" ] || open "$link" || true
  say ""
  say "$login"
  say "Its commands: ~/.browsie/admin (for example ~/.browsie/admin doctor)."
  say "Your AI (Claude Code, OpenCode...) goes in Browsie's Linux: ~/.browsie/linux opens a terminal there."
}

main() {
  case $(uname -s) in
    Linux) ;;
    Darwin) mac; return ;;
    *) stop "Browsie runs on Linux, on a Mac, and on Windows through WSL (install.ps1). Not on $(uname -s)." ;;
  esac
  case $(uname -r) in *Microsoft) stop "This is WSL 1, which cannot run the browsers. In PowerShell: wsl --set-version ${WSL_DISTRO_NAME:-Ubuntu} 2" ;; esac
  case $(uname -m) in x86_64|amd64|aarch64|arm64) ;; *) stop "Browsie needs a 64-bit Intel, AMD or ARM computer: Google publishes no Chrome for Linux on $(uname -m)." ;; esac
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
    git -C "$DIR" pull --quiet --ff-only </dev/null || stop "$DIR has changes of its own, so it was left as it is. Start it with: ${BROWSIE_ADMIN:-$DIR/bin/admin} start"
  elif [ -e "$DIR" ]; then
    stop "$DIR already exists and is not Browsie. Choose another folder: BROWSIE_DIR=~/somewhere"
  else
    say "Downloading Browsie to $DIR..."
    git clone --quiet --branch "$BRANCH" "$REPO" "$DIR" </dev/null || stop "The download failed. Check your connection, then run this again."
  fi
  exec "$DIR/bin/admin" start </dev/null
}

main "$@"
