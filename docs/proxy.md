# Undercover: the proxy, and reading many pages at once

A proxy is another internet address, rented from a provider. browsie uses it for two things:

- **It protects your own address.** Public pages are opened from other addresses, so a site that blocks robots does not
  block your home connection, nor the accounts you use on it.
- **It saves time.** On your own address, pages of a site are read one by one, 6 to 11 seconds apart, like a person.
  Undercover, each page has its own address, so up to 50 pages load at the same time. Measured on
  `books.toscrape.com`: 50 pages on 50 addresses in 16 seconds; one by one, the pauses alone would take over 5 minutes.

## When it goes undercover

One setting, **Undercover**, with four choices:

| Choice | What happens |
|---|---|
| **Never** | Only your own address, with your accounts signed in. |
| **If blocked** | Your own address. A public page that refuses it is opened undercover. |
| **Auto** (default) | Your accounts on your own address; public pages undercover, many at the same time. |
| **Always** | Never your address, never your accounts. If the proxy is missing, fails or reached its limit, the task stops. |

It can be set in three places, and the most precise wins: on a task (+, then More, once an account is picked), else on a browser (Settings, Browsers), else
for the whole app (Settings, Plan and usage, then **Change** or **Set up** under “Goes undercover”). *Always* is refused on a browser that has accounts, because undercover never
uses one.

**The address is chosen page by page, not once per task.** A task can have two browsers: one with your account, on your
address, and a blank one undercover, opened only when a page needs it. "Compare my favourites to the market and prepare a
message to the cheapest seller" reads the favourites with your account, the 40 listings undercover, then writes the message
with your account again. The rule of *Auto*, with no model involved:

1. an action, or something about your account (your messages, your listings, your orders): your account, always;
2. a site where you have an account: your account, except when 5 public pages or more are asked at once: undercover,
   because reading them one by one would be slow. The first page is read alone, to check the site shows it without a login;
3. any other site: undercover. If it asks to sign in, that site goes back to your account;
4. a public page refused on one side is tried once on the other. Refused on both, it stops and tells you.

On the task's page, the ball is black while it works undercover, the timeline has one line per change with its reason, and
the summary counts the pages: "3 pages with your account, 40 undercover".

## What is guaranteed

- **The cookies of your accounts never go through the proxy.** The undercover browser is blank: no profile, no session.
- **Nothing done with your account is moved undercover**: neither an action nor a page about your account.
- **Always never falls back to your address**, whatever fails.
- **Pages are read in parallel over separate browser contexts,** one per exit IP: one browser process, up to
  `BROWSIE_LANES` contexts (50 by default). Contexts cost tabs, not containers.
- **What each site answered on each exit is learned page by page.** A site that refused this PC's IP is read on the
  proxy. A site that refused residential IPs is read at home. A site that refused both is left alone: the workers
  stop instead of burning retries. A refused page can be retried on new proxy IPs (`--rotations N`, or stealth
  mode's default of 3), and refused sites are paused machine-wide instead of hammered.
- **A monthly limit** (`PROXY_BUDGET_GB`) caps what the proxy can bill, whatever a site answers: past it, tasks go on
  with your own address, and a task set to *Always* stops. The relay inside each proxied worker counts every byte and keeps Chrome's background
  traffic off the proxy.

## Why a marketplace research task does not get your account flagged

1. You already have a logged-in profile (say `work`) for the marketplace. Its cookies are never sent to the proxy:
   the proxied worker is a **blank browser**.
2. A search of many pages (5 or more at once) is scouted undercover: one page alone. If it works logged out, the others
   are read in parallel across residential IPs, each with its own pacing. A few pages are simply read with your account.
3. If a page wants your account (a message box, your own ads, a checkout), that site is read in the copy of your
   logged-in profile. It does not try to log in on the proxy. The other sites of the task stay undercover.
4. If the site refuses this machine's IP, that is learned for the site, so the next read goes undercover directly.
   If it refuses residential IPs too, it is left alone and `admin doctor` can tell you which sites are in that state.
5. If you turn on the opt-in stealth mode (`STEALTH=1`, off by default), a refused page is loaded again on up to 3
   new residential IPs, and the pacing mirrors a person on the sites that score behaviour.

This is the pattern for price comparison, listing monitoring, directory and lead research: one task reads dozens of
pages at once from rotating residential IPs, archives the raw pages and links (`--out`, `--links`, `--link-cards`,
`--page-data`, `--images`), while the account that matters stays at home.

## Configure it

Any HTTP proxy provider works. We use [DataImpulse](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browsie-setup) (affiliate link, see below). You need three values in `.env` (or in the app, on that same page):

```bash
PROXY_HOST=gw.dataimpulse.com        # the provider's gateway
PROXY_USER=your-login
PROXY_PASS=your-password
PROXY_PARAMS=__cr.fr;sessttl.120     # provider-specific username parameters (optional)
PROXY_BUDGET_GB=5                    # monthly limit in GB
UNDERCOVER=auto                      # never | if-blocked | auto | always
```

`PROXY_AUTO=0` (older installs) keeps *Auto* on your own address. `admin proxy usage` shows what the proxy spent, by day and
by site. `admin doctor` checks the configuration and the budget.

### Recommended provider (affiliate link)

We use and recommend [DataImpulse](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browsie-docs) for residential proxies: $1/GB pay as you go,
no subscription, 90M+ IPs in 195 countries, sticky sessions and a gateway that works with the configuration above.
[Create your DataImpulse account](https://dataimpulse.com/?aff=018a90aa-687f-45b1-ae8c-bf3431feb22b&utm_source=browsie-docs) and copy `PROXY_USER` / `PROXY_PASS` from its
dashboard into `.env`. **This is an affiliate link**: if you sign up through it, the project earns a commission at no
extra cost to you. Any HTTP proxy provider works; the mechanism is provider-agnostic.

## Commands and flags

```bash
# a task that reads pages without a model: parallel reads on the proxy when the rule says so
bin/admin task add research "Compare prices for these 40 references" --sites marketplace.example --depth normal
bin/admin read 42 https://marketplace.example/search?page=1 https://marketplace.example/search?page=2 ... \
  --links '/item/' --out listings.jsonl

# choose for a task, for a browser (the app-wide choice is UNDERCOVER in .env)
bin/admin task add research "..." --undercover always
bin/admin task undercover 42 if-blocked
bin/admin profile undercover work never              # default = follow Settings

# say what one read is about, when you know better than the rule
bin/admin read 42 <url> <url> --public               # nothing of the account is needed: undercover, faster
bin/admin read 42 <url> --account                    # it shows something of the account

# a profile that always leaves through the proxy
bin/admin profile add research --proxy residential

# retry a refused page on new proxy IPs (N), or never
bin/admin read 42 <url> --rotations 2
bin/admin read 42 <url> --no-rotate
```

```bash
# lanes: max parallel contexts per read (default 50)
BROWSIE_LANES=12

# stealth mode: human-like gestures, per-profile screen/time zone, default rotations, phone emulation
STEALTH=1
```

## What it costs and how it stays cheap

- One browser context is around 56 MB of memory on a light page; a read never takes more contexts than the machine's
  free memory allows (`MB_PER_CONTEXT`, 250 MB budget per context).
- The proxy relay blocks Chrome's own background hosts (`gvt1.com`, `gstatic.com`, Google sign-in) by default, which
  are a large share of what an unconfigured proxy bills. `RELAY_BLOCK_HOSTS` adds more.
- Pages read without a model (`admin read`) do not pay for a click decision: you pay for proxy bytes only.
- `PROXY_BUDGET_GB` is a hard ceiling: past it, nothing uses the proxy until the month's use goes down.

## Limits and safety

- The proxy is for public reads and blank browsers. A proxy profile (`--proxy residential`) can be used when an
  identity should always leave through the proxy; only an explicit `--egress home` takes a copy out, as a blank
  browser on this machine's IP, and its cookies never cross.
- A site that refuses both exits is not retried; see `docs/policy.md` for the project's rules on automation.
- Residential proxy traffic leaves your machine to the provider you configured. Read `docs/policy.md` for where data
  goes; nothing else of the system sends page text to the proxy.
