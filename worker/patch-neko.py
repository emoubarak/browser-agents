"""Run once while the image is built: two changes to Neko's own files. A file of its own, not a heredoc in the Containerfile:
podman 4.9 (Ubuntu 24.04) and a Docker without buildx cannot read those."""
import re

# Neko declares a virtual touchscreen (10 touch points) to X: a Linux desktop should report none. Drop it
# (mouse and keyboard stay; NEKO_DESKTOP_INPUT_ENABLED=false makes Neko use plain X input instead).
p = "/etc/neko/xorg.conf"
s = open(p).read()
s = re.sub(r'Section "InputDevice"\s*Identifier "dummy_touchscreen".*?EndSection\n', '', s, flags=re.S)
s = s.replace('InputDevice  "dummy_touchscreen" "CorePointer"\n', '')
s = s.replace('InputDevice  "dummy_mouse"\n', 'InputDevice  "dummy_mouse" "CorePointer"\n')
open(p, "w").write(s)

# The screen's media watchdog (#164): Neko's client keeps the last frame when the WebRTC connection dies (the viewer's
# tailscaled restarted) and never reconnects. neko-watchdog.js reloads the page once the host answers again, or says the
# video was lost with a « Reload » button. It is added to Neko's own index.html, so it covers every way of opening the
# screen. The build fails if the base page no longer has the <head> it hooks into (a bumped base).
p = "/var/www/index.html"
s = open(p).read()
tag = '<script src="neko-watchdog.js"></script>'
assert "<head>" in s, "Neko's index.html has no <head>: update the watchdog hook"
if tag not in s:
    s = s.replace("<head>", "<head>" + tag, 1)
    open(p, "w").write(s)
