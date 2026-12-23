#!/bin/bash
# The private instance: a browser-agents instance whose tasks Claude never sees. It runs as its own Linux user
# (private-agents, home 700), only offers the local Qwen engine (LAUNCH_ENGINES=local), and its loopback ports refuse
# every other user. Run it ONCE, yourself, in a terminal of your own (not through Claude: the sudo password and
# root would then be in Claude's hands):
#
#   sudo tools/private-instance/setup.sh <deploy-key>
#
# <deploy-key>: a read-only deploy key of the browser-agents repository (not needed while it is public), so the
# instance can pull the engine. Idempotent: run it again after an interruption. Prints no secret.
# See docs/deploy.md, "The private instance".
set -euo pipefail
[ "$(id -u)" = 0 ] || { echo "run it with sudo" >&2; exit 1; }
KEY=${1:?usage: sudo $0 <deploy-key>}
U=private-agents
OWNER=${SUDO_USER:?run it with sudo from your own account}
OHOME=$(getent passwd "$OWNER" | cut -d: -f6)
SRC=$(cd "$(dirname "$0")/../.." && pwd)   # the engine's own instance: settings copied from its .env
INST=/home/$U/private-agents
BACKOFFICE_PORT=8290 CDP_BASE=9501 NOVNC_BASE=6501   # the 9501/6501 ranges (docs/deploy.md); remote page 8295

say() { printf '\n== %s\n' "$*"; }
setting() { grep -m1 "^$1=" "$SRC/.env" | cut -d= -f2- || true; }

say "user $U"
id "$U" >/dev/null 2>&1 || useradd -m -s /bin/bash -c "browser-agents, instance privee" "$U"
chmod 700 "/home/$U"
UID_P=$(id -u "$U")
grep -q "^$U:" /etc/subuid || usermod --add-subuids 600000-665535 --add-subgids 600000-665535 "$U"
SUB=$(grep "^$U:" /etc/subuid | head -1)
SUB_START=$(echo "$SUB" | cut -d: -f2); SUB_END=$((SUB_START + $(echo "$SUB" | cut -d: -f3) - 1))
loginctl enable-linger "$U"
for _ in $(seq 60); do [ -S "/run/user/$UID_P/bus" ] && break; sleep 1; done
[ -S "/run/user/$UID_P/bus" ] || { echo "the user manager of $U did not start" >&2; exit 1; }

# run as the instance's user, with its systemd and rootless podman; runuser, not sudo: sudo writes each command line
# to the journal, which the wheel group reads. TMPDIR: its own 700 folder, never /tmp.
install -d -m 700 -o "$U" -g "$U" "/home/$U/.cache" "/home/$U/.cache/tmp"
as() { runuser -u "$U" -- env HOME="/home/$U" USER="$U" XDG_RUNTIME_DIR="/run/user/$UID_P" TMPDIR="/home/$U/.cache/tmp" \
       DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$UID_P/bus" PATH="/home/$U/.local/bin:/usr/local/bin:/usr/bin:/bin" \
       bash -c "cd ~ && $1"; }

say "deploy key, tools (uv, claude, node, pi)"
install -d -m 700 -o "$U" -g "$U" "/home/$U/.ssh"
install -m 600 -o "$U" -g "$U" "$KEY" "/home/$U/.ssh/id_ed25519"
ssh-keyscan -t ed25519 github.com 2>/dev/null > "/home/$U/.ssh/known_hosts"
chown "$U:$U" "/home/$U/.ssh/known_hosts"
as 'command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | env UV_NO_MODIFY_PATH=1 sh'
as 'command -v claude >/dev/null || curl -fsSL https://claude.ai/install.sh | bash'
# pi runs the local model's tasks; its launcher needs a node >= 22.19 on the reconciler's minimal PATH: the
# system one (/usr/bin), installed as root here (the pi installer asks for a terminal to install its own)
command -v node >/dev/null || { command -v dnf >/dev/null && dnf install -y -q nodejs24 nodejs24-bin nodejs24-npm-bin; }
as 'command -v pi >/dev/null || curl -fsSL https://pi.dev/install.sh | sh </dev/null'
as 'command -v podman-compose >/dev/null || uv tool install -q podman-compose'
# container logs stay in its own storage, not in the journal (the wheel group reads every journal file)
as 'mkdir -p ~/.config/containers && printf "[containers]\nlog_driver = \"k8s-file\"\n[engine]\nevents_logger = \"file\"\n" > ~/.config/containers/containers.conf'

say "engine and instance ($INST)"
as "mkdir -p $INST/bin $INST/data/logs && { [ -d $INST/engine ] || git clone -q https://github.com/emoubarak/browser-agents.git $INST/engine; }"
cat > "$INST/bin/admin" <<'EOF'
#!/bin/sh
# the private instance of the browser-agents engine (engine/: a read-only clone, kept up to date by its timer)
HERE="$(cd "$(dirname "$0")/.." && pwd)"
BROWSER_AGENTS_HOME="$HERE" exec "$HERE/engine/bin/admin" "$@"
EOF
LM_URL=$(setting LOCAL_MODEL_URL); LM=$(setting LOCAL_MODEL)
cat > "$INST/instance.env" <<EOF
# The private instance (tools/private-instance/setup.sh): Claude never sees its tasks. Only the local model runs them.
BROWSER_AGENTS_INSTANCE=private-agents
BACKOFFICE_PORT=$BACKOFFICE_PORT
CDP_BASE=$CDP_BASE
NOVNC_BASE=$NOVNC_BASE
RECONCILER_UNIT=private-agents-reconciler.service
LAUNCH_ENGINES=local
LOCAL_MODEL_URL=$LM_URL
LOCAL_MODEL=$LM
BRAIN_MODELS=$LM@local:off
BRAIN_LOCAL_URL=$LM_URL/v1
EOF
if [ ! -s "$INST/.env" ]; then   # secrets: generated here, never printed; no OpenRouter, no Telegram (jev steps: TypeSafe)
  TS=$(grep -m1 -E '^\s*export\s+TYPESAFE_API_KEY=' "$OHOME/.bashrc" | sed -E "s/^\s*export\s+TYPESAFE_API_KEY=[\"']?([^\"' ]+).*/\1/" || true)
  umask 077
  cat > "$INST/.env" <<EOF
BACKOFFICE_PASSWORD=$(openssl rand -hex 16)
VNC_PASSWORD=$(openssl rand -hex 12)
PUBLIC_BASE=$(setting PUBLIC_BASE)
NEKO_NAT1TO1=$(setting NEKO_NAT1TO1)
TYPESAFE_API_KEY=$TS
EOF
  umask 022
fi
# the model name changed (or was set in the back-office): .env wins over instance.env, so rewrite it there too
if [ -n "$LM" ] && grep -q '^LOCAL_MODEL=' "$INST/.env" && ! grep -qxF "LOCAL_MODEL=$LM" "$INST/.env"; then
  grep -v '^LOCAL_MODEL=' "$INST/.env" > "$INST/.env.new" && echo "LOCAL_MODEL=$LM" >> "$INST/.env.new" && mv "$INST/.env.new" "$INST/.env"
fi
chmod 600 "$INST/.env"; chmod 755 "$INST/bin/admin"
chown "$U:$U" "$INST/.env" "$INST/instance.env" "$INST/bin/admin"   # only what root wrote: profiles/ holds subuid files

say "images (worker, back-office), reconciler, back-office"
as "cd $INST && bin/admin build"
as "cd $INST && bin/admin daemon install"
# every unit of the instance writes to files of its own, never to the journal
for unit in private-agents-reconciler.service private-agents-engine.service; do
  as "mkdir -p ~/.config/systemd/user/$unit.d && printf '[Service]\nUMask=0077\nEnvironment=TMPDIR=/home/$U/.cache/tmp\nStandardOutput=append:$INST/data/logs/${unit%%.*}.log\nStandardError=inherit\n' > ~/.config/systemd/user/$unit.d/private.conf"
done
cat > "/home/$U/.config/systemd/user/private-agents-engine.service" <<EOF
[Unit]
Description=agents privés: follow the browser-agents engine (test, then adopt each new commit of main)

[Service]
Type=oneshot
WorkingDirectory=$INST
Environment=PATH=/home/$U/.local/bin:/usr/local/bin:/usr/bin:/bin
ExecStart=$INST/engine/tools/private-instance/update-engine
TimeoutStartSec=900
EOF
cat > "/home/$U/.config/systemd/user/private-agents-engine.timer" <<EOF
[Unit]
Description=agents privés: check the engine for a new commit every 2 min

[Timer]
OnBootSec=2min
OnUnitActiveSec=2min

[Install]
WantedBy=timers.target
EOF
chown "$U:$U" /home/$U/.config/systemd/user/private-agents-engine.*
as "systemctl --user daemon-reload && systemctl --user restart private-agents-reconciler.service && systemctl --user enable --now private-agents-engine.timer podman-restart.service"
as "cd $INST && bin/admin serve"

say "loopback ports of the instance: refused to every user but $U and root"
cat > /etc/nftables/private-agents.nft <<EOF
# tools/private-instance/setup.sh: the private instance's browsers (CDP 95xx, Neko 65xx/75xx) and its remote page
# (8295) answer only to root (tailscale serve), $U and its containers. The back-office (8290) keeps its password.
# Neko (password) is closed on 127.0.0.1 only: a browser on THIS machine opening the tailnet link (its own tailnet IP,
# routed through lo) reaches tailscale serve, as from any other device. CDP and 8295 stay closed on every address.
table inet private_agents
delete table inet private_agents
table inet private_agents {
  chain output {
    type filter hook output priority 0; policy accept;
    oif "lo" tcp dport { 9500-9599, 8295 } meta skuid != { 0, $UID_P, $SUB_START-$SUB_END } reject with tcp reset
    oif "lo" ip daddr 127.0.0.0/8 tcp dport { 6500-6599, 7500-7599 } meta skuid != { 0, $UID_P, $SUB_START-$SUB_END } reject with tcp reset
    oif "lo" ip6 daddr ::1 tcp dport { 6500-6599, 7500-7599 } meta skuid != { 0, $UID_P, $SUB_START-$SUB_END } reject with tcp reset
  }
}
EOF
cat > /etc/systemd/system/private-agents-nft.service <<EOF
[Unit]
Description=agents privés: loopback ports of the private instance closed to other users
After=nftables.service firewalld.service

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/nftables/private-agents.nft
ExecStop=/usr/sbin/nft delete table inet private_agents

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable private-agents-nft.service
systemctl restart private-agents-nft.service

say "services page: status and start/stop of the two units, never their logs"
{
  echo "# tools/private-instance/setup.sh: the services page drives the private instance's units, nothing else"
  P="/usr/bin/systemctl --user -M $U@"
  for unit in private-agents-reconciler.service private-agents-engine.timer; do
    echo "$OWNER ALL=(root) NOPASSWD: $P show $unit -p *"
    for a in start stop restart enable disable; do echo "$OWNER ALL=(root) NOPASSWD: $P $a $unit"; done
  done
} > /etc/sudoers.d/private-agents.tmp
visudo -cf /etc/sudoers.d/private-agents.tmp >/dev/null
chmod 440 /etc/sudoers.d/private-agents.tmp && mv /etc/sudoers.d/private-agents.tmp /etc/sudoers.d/private-agents

say "check"
as "cd $INST && bin/admin doctor" || true
# a canary: a quiet test task run by the local model; Claude then searches the whole machine for its goal and finds
# nothing (docs/deploy.md). Not confidential, so its summary may be printed here.
say "canary task (the local model, a few minutes)"
as "cd $INST && { bin/admin profile list | grep -qw canari || bin/admin profile add canari; }" || true
# the page's text exists nowhere until the browser reads it: httpbin decodes it from base64
echo "Ouvre https://httpbin.org/base64/UEFHRS1DQU5BUkktUjhLMlc= et rends le texte exact de la page" > "$INST/data/canary-goal"
chown "$U:$U" "$INST/data/canary-goal"; chmod 600 "$INST/data/canary-goal"
TID=$(as 'cd ~/private-agents && bin/admin task add canari "$(cat data/canary-goal)" --quiet --egress home' | grep -oE '[0-9]+' | head -1 || true)
[ -n "$TID" ] && { as "cd $INST && timeout 900 bin/admin claude $TID" || echo "the canary run failed (task $TID)"; }
as "cd $INST && bin/admin profile stop canari" || true
cat <<EOF

Done. The private back-office: http://127.0.0.1:$BACKOFFICE_PORT (any user name, the password below).
  Its password:     sudo grep BACKOFFICE_PASSWORD $INST/.env
  From the tailnet: tailscale serve --bg --tcp=$BACKOFFICE_PORT tcp://127.0.0.1:$BACKOFFICE_PORT
  Residential proxy: not set. For "proxy" tasks add PROXY_HOST, PROXY_USER, PROXY_PASS (a dedicated account) to $INST/.env
  Delete the deploy key file you passed: rm $KEY
EOF
