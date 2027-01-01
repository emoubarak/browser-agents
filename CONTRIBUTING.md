# Contributing

Thanks for helping. Issues and pull requests are welcome.

## Development setup

Requirements: Python 3.12, [`uv`](https://docs.astral.sh/uv/), and podman or Docker with the compose plugin for the
containers (the test suite needs neither: it runs offline).

```bash
cd browsie
uv run pytest -q          # offline suite: no browser, no network, no container, no real .env
```

The CLI is `bin/admin` (it runs `uv run --project browsie admin "$@"`). Copy `.env.example` to `.env` for a
real instance; tests never read it.

## Guidelines

- Docs and back-office / Telegram / notification labels are in English. Stored status values (`en_cours`, `termine`…)
  stay as they are and are mapped to English labels at display time; old French anchors are kept as redirects.
- Keep it portable: compose files and containers only; host-specific bits (systemd, `tailscale serve`) belong in
  `docs/deploy.md`. Never hardcode a path, port, unit or image name: use `runtime` (`HOME`, `DATA`, `CODE`,
  `BACKOFFICE_PORT`, `PROJECT`…).
- Anything that looks like a stealth or account-creation feature is opt-in, off by default, and documented as such.
- Never commit real secrets, cookies, profiles or personal data; use `example.com` addresses and documentation IPs
  (203.0.113.0/24, 100.64.0.0/10) in tests and docs.
- The documentation is part of the product: update `docs/index.html` (English text and its `data-fr` French twin
  together) and `docs/internals.md` in the same change as any edit to what they describe. The last section of
  `docs/internals.md` lists what maps to what.
- Run the suite before opening a pull request. A new behaviour gets a test; a bug fix gets a test that fails without
  the fix.

## Reporting

Security issues: see `SECURITY.md`. Everything else: open an issue with what you ran, what you expected and what
happened (logs from `admin doctor` help).
