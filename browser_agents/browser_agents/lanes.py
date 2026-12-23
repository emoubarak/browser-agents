"""Parallel reads on the residential proxy: a read of several pages on a worker that leaves through the proxy is spread
over N browser contexts of that one Chrome (bin/browser-attach --contexts), each on its own relay slot, so its own
residential exit IP and its own pace. One page per IP when there are enough: 200 pages, up to BROWSER_AGENTS_LANES IPs at once.
A context is a fresh, incognito-like browser inside the worker: nothing of the identity is in it, and it costs a tab,
not a container. Only for a worker already on the proxy (a blank task copy, or a --proxy profile).

BROWSER_AGENTS_LANES caps the contexts of one read (DEFAULT_LANES). Measured 2026-10-09 on books.toscrape.com: 50 pages on 50
distinct IPs in 16 s, about 2.8 GB of the host's memory at the peak (~56 MB a context on a light page). A read never
takes more contexts than the host's free memory allows at MB_PER_CONTEXT (a heavy page), and the proxy provider allows 2000
connections at once per plan (a page opens about 10).
Earlier versions used one container per lane (`<worker>-l2`...): names_of still finds them so they go with their task.
"""
import os

DEFAULT_LANES = 50
MB_PER_CONTEXT = 250


def _free_mb() -> int | None:
    try:
        for line in open("/proc/meminfo"):
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) // 1024
    except OSError:
        pass
    return None


def wanted(ident, urls: list[str]) -> int:
    """How many exit IPs this read gets: 1 off the proxy (this machine's IP keeps one rhythm), else one per page up
    to the cap."""
    if not ident["proxy"]:
        return 1
    cap = max(1, int(os.environ.get("BROWSER_AGENTS_LANES") or DEFAULT_LANES))
    free = _free_mb()
    if free is not None:
        cap = min(cap, max(1, free // MB_PER_CONTEXT))
    return max(1, min(cap, len(urls)))


def names_of(con, worker: str | None) -> list[str]:
    """The container lanes an older version gave a task's worker (deleted with it)."""
    if not worker:
        return []
    return [r[0] for r in con.execute("select name from identities where parent is not null and name like ? escape '\\'",
                                      (worker.replace("_", "\\_").replace("%", "\\%") + "-l%",))]
