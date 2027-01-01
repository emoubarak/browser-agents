#!/usr/bin/env bash
# The made-up sites and the pretend proxy, for the demo instance that is already up (docs/deploy.md, "another instance"). Run again after a change in demo/.
set -e
here=$(cd "$(dirname "$0")" && pwd); studio=${BROWSIE_STUDIO:-$HOME/scratch/browsie-film-2027}; image=${STUDIO_IMAGE:-browsie-backoffice}
hosts=$(python3 -c "
import sys,importlib,pathlib
d=pathlib.Path('$here/demo'); sys.path[:0]=[str(d),str(d/'sites')]
print(*[a for f in sorted((d/'sites').glob('*.py')) for h in importlib.import_module(f.stem).HOSTS for a in (h,'www.'+h)])")
names=$(printf 'DNS:%s,' $hosts); tls=$studio/site/tls   # the studio's own certificate, for the made-up names only
printf 'subjectAltName=%s\n' "${names%,}" > "$tls/ext"
openssl x509 -req -in "$tls/site.csr" -CA "$tls/ca.pem" -CAkey "$tls/ca.key" -CAcreateserial -days 300 -extfile "$tls/ext" -out "$tls/site.pem" 2>/dev/null
podman rm -f -t 1 browsiefilm_site browsiefilm_exit >/dev/null 2>&1 || true
podman run -d --rm --name browsiefilm_site --network browsiefilm_default $(printf -- '--network-alias %s ' $hosts) --user 0 -v "$here/demo:/demo:ro,z" -v "$studio/site/tls:/tls:ro,z" --entrypoint python3 "$image" -u /demo/serve.py 80 --tls /tls >/dev/null
podman run -d --rm --name browsiefilm_exit --network browsiefilm_default --network-alias exit.example --user 0 -v "$here/demo:/demo:ro,z" --entrypoint python3 "$image" -u /demo/serve.py 80 --proxy >/dev/null
for h in $hosts; do case $h in www.*) ;; *) podman exec browsiefilm_site python3 -c "import urllib.request as u,sys; r=u.urlopen(u.Request('http://127.0.0.1/',headers={'Host':'$h'})); print('$h',r.status,len(r.read()))";; esac; done
