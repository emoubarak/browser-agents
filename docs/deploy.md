# Deploy

## This machine (Linux, rootless podman or Docker)

- Enable linger for your user (`loginctl enable-linger $USER`) so containers keep running with no session, and
  disable suspend while the workers are in use.
- Ports are bound to `127.0.0.1` only. To reach the back-office, the phone take-over page and Neko from your phone or
  another PC, expose them through your private network (for example Tailscale):
  ```bash
  tailscale serve --bg --https=8090 http://127.0.0.1:8090        # back-office
  tailscale serve --bg --https=8095 http://127.0.0.1:8095        # phone take-over page
  for p in $(seq 6301 6400); do tailscale serve --bg --https=$p http://127.0.0.1:$p; done   # Neko UIs
  for p in $(seq 7301 7400); do tailscale serve --bg --tcp=$p tcp://127.0.0.1:$p; done      # WebRTC media
  ```
  **One address** (optional): route `/h` on the back-office's address to the take-over page, and port 8095 needs no
  exposure of its own. On a phone where the app is installed, « Take over » then stays inside the app:
  ```bash
  tailscale serve --bg --https=8090 --set-path=/h http://127.0.0.1:8095/h
  ```
  Any reverse proxy that sends `/h/` to the same path on port 8095 works too. The reconciler checks it every 5 minutes and
  the links follow; without it they keep using port 8095. If the app is on https, `PUBLIC_BASE` must be too (a browser
  refuses an http Neko inside an https page), otherwise the links stay on port 8095.
  Neko streams over WebRTC: the media does not go through the HTTPS port. Set `NEKO_NAT1TO1` in `.env` to the
  address your browser reaches this host on (its LAN or VPN IP) so the browser connects to the media port, and
  `PUBLIC_BASE` to the address links should open (`https://host.example.com` or `http://192.168.1.20`; never a bare
  hostname without a dot — Telegram refuses those). A `.ts.net` name must be served over HTTPS on every port a link
  uses; with plain TCP ports, use the IP instead. Give the back-office its own host name (`BACKOFFICE_URL`) if you
  want to install it as a web app. **Never publish these ports on a public interface**: anyone who reaches a worker
  controls its logged-in browser.
- Start at boot: generate systemd units for the back-office container (`podman generate systemd` or Quadlet);
  `restart: unless-stopped` covers container crashes. `bin/admin daemon install` installs the reconciler user unit.
- `admin doctor` audits the instance (secret permissions, services, workers, ports, network, disk, leaks) and prints
  what to fix.

## The packages (an icon instead of a command)

`Browsie-Setup.exe`, `browsie.deb` (Ubuntu, Debian, Mint) and `browsie.rpm` (Fedora) add an icon. Its first click runs the same script as
the command, in a window that shows where it is; the next ones open the app, signed in (`admin open`). They hold no copy of
Browsie: a new package is needed only when `packaging/` or an install script changes. They are in the
[latest release](https://github.com/mahdidaemon/browsie/releases/latest); pushing a tag `v*` builds, tries and publishes them.

- **Built and clicked** by [a workflow](../.github/workflows/packages.yml): Ubuntu 24.04 from the icon to the open app, Fedora for the
  install alone. `Browsie-Setup.exe` was tried by hand on a new Windows 11, restart included.
- **Updating** is yours to ask: « Update Browsie » in the Start menu, in the icon's right-click menu on Linux, or `browsie update`.
- **Linux**: the package brings git and podman, and a `browsie` command (`browsie doctor` is `~/browsie/bin/admin doctor`).
- **Windows**: for your account only, no administrator needed except to turn WSL on. The file is not signed yet, so Windows warns about an unknown
  publisher: More info, then Run anyway.
- **Removing it** stops nothing on Linux (`~/browsie/bin/admin uninstall` does); on Windows it stops Browsie and its start with Windows.
  Your accounts and their logins stay in `~/browsie`, in WSL on Windows: delete that folder to remove them.

## Windows (WSL 2)

`install.ps1` (README, Install) runs Browsie in WSL 2, the Linux that comes with Windows; there is no native Windows version. It uses
your default WSL 2 distribution, or sets up Ubuntu 24.04 when there is none (`BROWSIE_DISTRO` names another one), turns systemd on in
it, installs git and podman, then runs `install.sh` there. It asks before it installs WSL or Ubuntu, restarts a distribution you
already had, or adds an account to it. Tried on Windows 11 with a new Ubuntu; Windows 10 and Docker Desktop are not tested yet.

- **Kept running**: WSL stops a distribution shortly after its last window closes, background services included. A shortcut in your
  Startup folder (« Browsie ») holds it open without a window. To turn it off: Windows Settings, Apps, Startup.
- **Your AI's command line** (Claude Code, OpenCode...) must be installed in WSL, not only in Windows.
- **Commands** run in the distribution: `~/browsie/bin/admin doctor`.
- **Phone**: install Tailscale inside the distribution, then the commands above.
- **Memory**: WSL takes half of the computer's memory by default (`memory=` in `%UserProfile%\.wslconfig`); a busy browser uses about 0.8 GB.

## Mac (a Linux virtual machine)

The same `install.sh` on macOS 14 or later sets up a small Ubuntu virtual machine with [Lima](https://lima-vm.io) (its own copy, in
`~/.browsie`; no Homebrew, no Docker), then installs Browsie inside it. The app opens in your Mac's browser at the same address.

- **Commands**: `~/.browsie/admin doctor`; a terminal in that Linux: `~/.browsie/linux`.
- **Your AI's command line** (Claude Code, OpenCode...) must be installed in that Linux: run `~/.browsie/linux`, then install it there.
- **Started when you log in**: `~/.browsie/lima-*/bin/limactl autostart disable browsie` turns it off.
- **Files**: no folder of the Mac is visible from the virtual machine.
- **Memory**: half of the Mac's, 8 GB at most, while it runs.
- **On the disk**: the virtual machine is in `~/.lima/browsie`, Lima and the two commands in `~/.browsie`, the downloaded Ubuntu in
  `~/Library/Caches/lima`.
- **Remove everything**, accounts and logins included: with `~/.browsie/lima-*/bin/limactl`, run `autostart disable browsie`,
  `delete --force browsie`, then `prune`; then delete `~/.browsie`.
- **What sites see**: Chrome on Linux, from your own connection, drawing 3D without the graphics card; on Apple silicon, also an ARM
  processor, which is rare for a Linux computer.
- **Tried** by [a workflow](../.github/workflows/platforms.yml) on an Intel Mac, and on Linux ARM for the browser image Apple silicon uses.
  On an Apple silicon Mac, [another one](../.github/workflows/apple-silicon.yml) tries the install and the start at login, with the
  Linux emulated by QEMU (that machine cannot virtualize). Not tried yet: Apple's own virtual machine, and a task from start to end.

## One podman storage per user, one run folder

Rootless podman keeps images and containers in a graph root (`~/.local/share/containers/storage`, or under
`$XDG_DATA_HOME`) but its run folder, `/run/user/UID/containers`, is the same whatever the graph root. Never start
`bin/admin` or podman with another `XDG_DATA_HOME` (a harness may set it to keep a tool's data apart): a second
storage breaks the mounts of the running containers. `admin doctor` lists such containers and the command to remove
them.

## Another PC or a cloud VM

1. Install podman, or Docker with its compose plugin, then run `install.sh` (README, Install), or clone and run `bin/admin start`. It checks
   the machine, writes `.env` with a password of its own, builds the browser image, installs the background service, starts the app and
   prints a link that opens it signed in (once, within 15 minutes). Run it again at any time: it only does what is missing.
2. To keep the keys of another machine, copy its `.env` first (or set `BROWSIE_ENV=/path`).
3. `admin profile add <name>`; start its browser and sign in by hand. To move a profile, use
   `admin profile export NAME --file NAME.tar.gz` then `admin profile import` on the other machine (prefer signing in
   again from the new network: a profile keeps its own IP).
4. On a cloud VM, datacenter IPs are distrusted by many sites: fine for simple reads, poor for account-sensitive ones.

## Several instances on one machine (one engine)

Another project can run its own instance of this engine (own back-office, profiles, workers and reconciler) without
copying the code:
```
my-project/
  vendor/browsie   git submodule: the engine
  bin/admin                  BROWSIE_HOME="<my-project>" exec vendor/browsie/bin/admin "$@"
  instance.env               committed, non-secret: BACKOFFICE_PORT=8190  CDP_BASE=9401  NOVNC_BASE=6401
                             RECONCILER_UNIT=myproject-reconciler.service   (BROWSIE_INSTANCE defaults to the folder name)
  .env                       secrets (gitignored): BACKOFFICE_PASSWORD, ...
  data/  profiles/  compose.workers.yaml   created at run time (gitignored)
```
Then `bin/admin daemon install`, `bin/admin serve`, `bin/admin profile add <name>`. Give each instance its own
100-port ranges (9301/6301 for the engine's own instance, 9401/6401, 9501/6501, ...): the media port is the Neko port
+ 1000. Site pauses and per-site pacing are shared by every instance (`~/.local/share/browsie/shared.db`),
because they all leave through this machine's IP; so are the exit IP's time zone and the Chrome versions `admin
doctor` compares. Update an instance's engine with `git submodule update --remote vendor/browsie`, then
restart its reconciler and `bin/admin serve`.

## A local-model-only instance

`tools/private-instance/setup.sh` creates a separate Linux user with its own instance whose `LAUNCH_ENGINES=local`
accepts only the local model (no Claude run, no Telegram), read-only engine clone kept up to date by its own timer
(`tools/private-instance/update-engine`). Run it yourself in your terminal with `sudo`, following the script's
comments; set the ports in its `instance.env`.

## Back up

Only `profiles/` (cookies/logins) and `data/state.db` (`data/shots/` and `data/pages/` too if you want the step
screenshots and the text of the pages read; both can show logged-in pages). Encrypt the backup: a profile is a set of
live logins.

## The browser screens' passwords

Each worker's screen (Neko) has its own random password, in `data/neko/` (mode 600); the back-office logs in with it. Set `VNC_PASSWORD`
in `.env` to use yours for all of them (then restart the workers; links ask for it). Workers created before 2026-12-30 keep the password
`jev` until their next start. Keep Neko on `127.0.0.1` and your private network only.

## Profile folders and user ids

A profile is `profiles/<name>/`, owned by you, mounted in the worker whose user has uid 1000 (podman: `keep-id` maps
your uid onto it; Docker maps nothing, so `admin build` gives the image your uid, `runtime.worker_uid`).
