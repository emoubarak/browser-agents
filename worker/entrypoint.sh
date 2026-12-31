#!/bin/sh
set -e
# Starts as root (Neko's supervisord needs it; it drops each program to `neko`, uid 1000). The profile work
# below runs as `neko` so the files stay yours on the host folder mounted on /profile.
runuser -u neko -- sh -s <<'SH'
set -e
PROFILE="${PROFILE_DIR:-/profile}"
mkdir -p "$PROFILE"
# Name the Chromium profile after the identity (shown in its profile menu / window), keeping everything else,
# and tell it that the last run ended cleanly (see below, #46).
python3 - <<'PY'
import json, os
name = os.environ.get("PROFILE_NAME", "")
profile = os.environ.get("PROFILE_DIR", "/profile")


def patch(path, fn):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        data = json.load(open(path))
    except Exception:
        data = {}
    fn(data)
    json.dump(data, open(path, "w"))


def prefs(d):
    p = d.setdefault("profile", {})
    # Chrome writes exit_type "Crashed" when it starts and only puts it back to "Normal" when it closes by
    # itself. Supervisord's SIGINT (browser.conf) ends Chrome in code 0 in under a second without that, so every
    # wake of a sleeping profile opened with "Chrome didn't shut down correctly. Restore pages?" over Neko
    # (found 2026-11-20, #46). Saying "clean" before Chrome starts removes the bubble and the stale restore.
    p["exit_type"], p["exited_cleanly"] = "Normal", True
    if name:
        p["name"], p["using_default_name"] = name, False


def state(d):
    c = d.setdefault("profile", {}).setdefault("info_cache", {}).setdefault("Default", {})
    c["name"], c["is_using_default_name"] = name, False


patch(os.path.join(profile, "Default", "Preferences"), prefs)
if name:
    patch(os.path.join(profile, "Local State"), state)
PY
# a crashed run leaves locks that make Chromium refuse the profile
rm -f "$PROFILE"/SingletonLock "$PROFILE"/SingletonSocket "$PROFILE"/SingletonCookie
SH
# Residential proxy: every request of Chrome goes to the local relay (which adds the credentials), never direct, and
# WebRTC may not reveal the host's address. Without PROXY_PORT the worker leaves through this machine's IP as before.
if [ -n "${PROXY_PORT:-}" ]; then
  [ -n "${PROXY_HOST:-}" ] && [ -n "${PROXY_USER:-}" ] && [ -n "${PROXY_PASS:-}" ] || { echo "PROXY_PORT set but PROXY_HOST/USER/PASS missing" >&2; exit 1; }
  cp /usr/local/share/browsie/proxy-relay.conf /etc/neko/supervisord/proxy-relay.conf
  cat > /etc/opt/chrome/policies/managed/proxy.json <<'JSON'
{"ProxySettings": {"ProxyMode": "fixed_servers", "ProxyServer": "127.0.0.1:3128"},
 "WebRtcIPHandling": "disable_non_proxied_udp",
 "GenAILocalFoundationalModelSettings": 1, "ComponentUpdatesEnabled": false, "TranslateEnabled": false,
 "SafeBrowsingProtectionLevel": 0}
JSON
  # the provider bills every byte: no Google model downloads in the background (16 MB at each start, seen 2026-10-08),
  # no Safe Browsing list (8.8 MB at each start, 2026-10-15), no push channel or component pings: a blank proxied
  # browser only reads pages, none of this is seen by a site
  # one --disable-features only (Chrome keeps the last): OverscrollHistoryNavigation is merged in, not a second flag (#107)
  export CHROME_EXTRA="--disable-features=OptimizationGuideModelDownloading,OptimizationHintsFetching,OptimizationTargetPrediction,OptimizationHints,OverscrollHistoryNavigation --disable-background-networking --disable-component-update"
else
  rm -f /etc/neko/supervisord/proxy-relay.conf /etc/opt/chrome/policies/managed/proxy.json
  # a task's terminal (admin exec) leaves through the relay in direct mode: public addresses only (proxy-relay.py)
  [ -n "${RELAY_SOCK:-}" ] && cp /usr/local/share/browsie/proxy-relay.conf /etc/neko/supervisord/proxy-relay.conf
  # a lateral touch swipe must not send the tab back in history (Chrome's "back" gesture): on the take-over page it would
  # lose the login page (#107); nothing else disables features here, so this is the only flag
  export CHROME_EXTRA="--disable-features=OverscrollHistoryNavigation"
fi
export CHROME_EXTRA="${CHROME_EXTRA:-}"
# A task's own copy has /files, shared with the engine and the task's terminal: what the browser downloads goes there, so it is
# kept with the task (media.take_downloads). A profile's own browser has none: Chrome keeps its usual folder.
if [ -d /files ]; then
  echo '{"DownloadDirectory": "/files/Downloads", "PromptForDownloadLocation": false}' > /etc/opt/chrome/policies/managed/downloads.json
  chmod 644 /etc/opt/chrome/policies/managed/downloads.json
fi
# Neko login: VNC_PASSWORD, a random one per browser made by the engine (runtime.screen_env) or the user's own (.env).
# None given (an engine older than that) -> the login "jev" its links use.
export NEKO_MEMBER_MULTIUSER_USER_PASSWORD="${VNC_PASSWORD:-jev}" NEKO_MEMBER_MULTIUSER_ADMIN_PASSWORD="${VNC_PASSWORD:-jev}"
# WebGL: the host GPU through Vulkan when the render node is passed in and a real device answers, else SwiftShader
# (gl-flags says why; run as `neko`, the user Chrome runs as, so the node's permissions are the ones that count).
GL_FLAGS="$(runuser -u neko -- /usr/local/bin/gl-flags 2>/dev/null || true)"
export GL_FLAGS="${GL_FLAGS:---use-angle=swiftshader --enable-unsafe-swiftshader --ignore-gpu-blocklist}"
echo "WebGL flags: $GL_FLAGS" >&2   # `podman logs` says which mode was picked: a render node neko cannot open falls back to software
# Chrome on Linux takes its locale (Intl: dates, numbers, hour cycle) from LANGUAGE, not from --lang: without it a
# worker said navigator.language fr-FR but Intl en-US, 12 h clock, "1,234.5" (measured 2026-11-20, #49), a mismatch a
# real French desktop never shows. fr-FR -> LANGUAGE=fr_FR:fr. Messages only: no glibc locale is needed for it.
export LANGUAGE="${LANGUAGE:-$(printf %s "$WORKER_LANG" | tr - _):${WORKER_LANG%%-*}}"
# what the browser tells sites it reads: fr-FR,fr,en-US,en; de-DE,de,en-US,en; en-US,en
BASE_LANG="${WORKER_LANG%%-*}"; ACCEPT_LANGS="$WORKER_LANG"
[ "$BASE_LANG" = "$WORKER_LANG" ] || ACCEPT_LANGS="$ACCEPT_LANGS,$BASE_LANG"
[ "$BASE_LANG" = en ] || ACCEPT_LANGS="$ACCEPT_LANGS,en-US,en"
export ACCEPT_LANGS
exec "$@"
