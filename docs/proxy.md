# Residential proxy and parallel reads

Reading the web at scale has two failure modes: getting your own IP (and the accounts behind it) flagged, and
being slow because one browser loads one page at a time. browser-agents separates the two, and this page explains
the mechanism.

![Residential proxy and parallel reads: one task fans out over many residential exit IPs in blank browser contexts](assets/proxy.png)

## The short version

- **A task that reads public pages leaves through a residential proxy, in a blank browser.** Nothing of your
  profile is in it: no cookies, no logged-in session, no account. Each task gets its own exit IP and its own pace.
- **Pages are read in parallel over separate browser contexts,** one per exit IP: one browser process, up to
  `BROWSER_AGENTS_LANES` contexts (50 by default), each on its own relay slot and therefore its own residential IP.
  A read of 200 pages can use up to 50 IPs at once. Measured on `books.toscrape.com`: 50 pages on 50 distinct IPs
  in 16 seconds. Contexts cost tabs, not containers.
- **Your account stays on your own connection.** A task about your profile's account (its listings, messages,
  orders, a post in your name) runs at home on the profile's copy. A site the profile has an account on is scouted
  first (one page alone on the proxied blank browser); if that page asks to log in, the task switches back to your
  logged-in profile by itself.
- **What each site answered on each exit is learned page by page.** A site that refused this PC's IP is read on the
  proxy. A site that refused residential IPs is read at home. A site that refused both is left alone: the workers
  stop instead of burning retries. A refused page can be retried on new proxy IPs (`--rotations N`, or stealth
  mode's default of 3), and refused sites are paused machine-wide instead of hammered.
- **A monthly byte budget** (`PROXY_BUDGET_GB`) caps what the proxy can bill; past it, reads go back to your own IP
  unless a site refuses it. The relay inside each proxied worker counts every byte and keeps Chrome's background
  traffic off the proxy.

## Why a marketplace research task does not get your account flagged

1. You already have a logged-in profile (say `work`) for the marketplace. Its cookies are never sent to the proxy:
   the proxied worker is a **blank browser**.
2. A search or listing read that needs no login is scouted on the proxy: one page alone. If the page works logged
   out, the rest of the pages are read in parallel across residential IPs, each with its own pacing.
3. If a page wants your account (a message box, your own ads, a checkout), the task goes home and continues in a
   copy of your logged-in profile. It does not try to log in on the proxy.
4. If the site refuses this machine's IP, that is learned for the site, so the next read goes to the proxy directly.
   If it refuses residential IPs too, it is left alone and `admin doctor` can tell you which sites are in that state.
5. If you turn on the opt-in stealth mode (`STEALTH=1`, off by default), a refused page is loaded again on up to 3
   new residential IPs, and the pacing mirrors a person on the sites that score behaviour.

This is the pattern for price comparison, listing monitoring, directory and lead research: one task reads dozens of
pages at once from rotating residential IPs, archives the raw pages and links (`--out`, `--links`, `--link-cards`,
`--page-data`, `--images`), while the account that matters stays at home.

## Configure it

Any HTTP proxy provider works. We use [DataImpulse](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browser-agents-setup) (affiliate link, see below). You need three values in `.env` (or the back-office's **Settings**, section
"Proxy (optional)"):

```bash
PROXY_HOST=gw.dataimpulse.com        # the provider's gateway
PROXY_USER=your-login
PROXY_PASS=your-password
PROXY_PARAMS=__cr.fr;sessttl.120     # provider-specific username parameters (optional)
PROXY_BUDGET_GB=5                    # monthly cap; past it, reads go home
```

`PROXY_AUTO=0` turns the automatic home/proxy rule off. `admin proxy usage` shows what the proxy spent, by day and
by site. `admin doctor` checks the configuration and the budget.

### Recommended provider (affiliate link)

We use and recommend [DataImpulse](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browser-agents-docs) for residential proxies: $1/GB pay as you go,
no subscription, 90M+ IPs in 195 countries, sticky sessions and a gateway that works with the configuration above.
[Create your DataImpulse account](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browser-agents-docs) and copy `PROXY_USER` / `PROXY_PASS` from its
dashboard into `.env`. **This is an affiliate link**: if you sign up through it, the project earns a commission at no
extra cost to you. Any HTTP proxy provider works; the mechanism is provider-agnostic.

## Commands and flags

```bash
# a task that reads pages without a model: parallel reads on the proxy when the rule says so
bin/admin task add research "Compare prices for these 40 references" --sites marketplace.example --depth normal
bin/admin read 42 https://marketplace.example/search?page=1 https://marketplace.example/search?page=2 ... \
  --links '/item/' --out listings.jsonl

# force one way for a task
bin/admin task add research "..." --egress proxy     # blank proxied browser (no account)
bin/admin task add work "..." --egress home          # this machine's IP, copy of the profile

# a profile that always leaves through the proxy
bin/admin profile add research --proxy residential

# retry a refused page on new proxy IPs (N), or never
bin/admin read 42 <url> --rotations 2
bin/admin read 42 <url> --no-rotate
```

```bash
# lanes: max parallel contexts per read (default 50)
BROWSER_AGENTS_LANES=12

# stealth mode: human-like gestures, per-profile screen/time zone, default rotations, phone emulation
STEALTH=1
```

## What it costs and how it stays cheap

- One browser context is around 56 MB of memory on a light page; a read never takes more contexts than the machine's
  free memory allows (`MB_PER_CONTEXT`, 250 MB budget per context).
- The proxy relay blocks Chrome's own background hosts (`gvt1.com`, `gstatic.com`, Google sign-in) by default, which
  are a large share of what an unconfigured proxy bills. `RELAY_BLOCK_HOSTS` adds more.
- Pages read without a model (`admin read`) do not pay for a click decision: you pay for proxy bytes only.
- `PROXY_BUDGET_GB` is a hard ceiling; past it reads stop using the proxy unless a site refuses this machine's IP.

## Limits and safety

- The proxy is for public reads and blank browsers. A proxy profile (`--proxy residential`) can be used when an
  identity should always leave through the proxy; only an explicit `--egress home` takes a copy out, as a blank
  browser on this machine's IP, and its cookies never cross.
- A site that refuses both exits is not retried; see `docs/policy.md` for the project's rules on automation.
- Residential proxy traffic leaves your machine to the provider you configured. Read `docs/policy.md` for where data
  goes; nothing else of the system sends page text to the proxy.
