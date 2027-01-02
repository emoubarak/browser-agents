# The landing page

`public/` is the site: plain HTML, CSS and JavaScript, no build, nothing loaded from another company. `functions/api/setup.js` receives the
« ask for a quote » form (a Cloudflare Pages Function). The documentation stays where it is, https://usebrowsie.pages.dev.

- Colours are one warm family taken from the ball, only at the top of `public/site.css`. Orange: Browsie acts, or the offer for organizations. Ink: you act.
  `.night` keeps the text over a film light in both themes. The made-up sites of the demo keep their own green.
- A section is never taller than one screen on a computer (measured at 1366x660, 1274x727 and 1440x900), and a film is never cut.
- Order, as on openclaw.ai and browser-use.com: a small orange name above each title, a thin line between two parts, and blocks that go together in one
  frame cut into cells (`.frame`, `.tiles`, `.scroll`), never loose cards. Sentences have a contrast of 10 to 1 or more, notes 7 to 1 (`--ink-2`, `--ink-3`).
- Few words: one short sentence under a title, and what needs explaining goes to the questions or the documentation. At least 110 px of air between
  two sections, on a phone too.
- The demo has three scenes, written in HTML so that they stay readable: selling a desk and finding a deal replay two filmed runs on Loopmarket,
  a made-up shop; the two accounts are an illustration. Each scene opens as the app does: the box alone, the request is written
  (`composer` in `site.js`), then the screen comes in and the answer arrives part by part. Labels of the cards are those of the app: change one with the other.
- The first screen is the whole screen, whatever its height (`main > .hero`): the words in the middle of the sky, the land at the bottom, and on the land
  « See how it works » (`.cue`), which leads to the three examples in the section below (`#how`, no visible title). The cue is in sight from 1158x608 and 390x664
  up: check it after any change of the words. One plain sentence says what Browsie does; what it is made of (AI, own browser) comes further down.
- « You left » tells one real run as one conversation, top to bottom, in a single column (`.left`): the request, the pages that add up, the answer. Never spread
  over the picture: nobody knows where to look. The wall goes on to the left of the film to make room, so the empty chair, the one who left, stays in sight.
  Its figures are those of « Two real errands » in the README.
- `browsie.dev/install.sh` and `/install.ps1` lead to the two installers of `main` (`public/_redirects`): a command short enough for one line.
- Figures and comparisons come from the README. Change them there first, then here. The date and the sources of the table are behind the « i » of its title.
- The film of fifty pages exists twice, `assets/swarm-day.*` and `assets/swarm-night.*`: the app in its light and in its dark theme. The page shows
  the one of its own theme (`dress` in `site.js`). A new take gets new names: browsers keep the old file for a week.
- « For organizations » is one picture, `assets/house.*`: an office open like a dollhouse, a ball in each room, made with local models. Each promise is the
  plate of the room that keeps it (`.house li`, HTML, placed in percent of the film: move them if it changes); on a narrow screen they become a list below.
  Its button leads to `organizations.html`, which says the rest; the form of the quote is the section right below. « Have it set up for you » at the top leads to the form.
- `assets/away.*`, `hills*.webp`, `loaf.webp` and `mats.webp` were made for this page with local models. The furniture comes from
  the made-up shop. `share.jpg` is the first screen without its buttons. When the first screen changes, write its words in `pictures/cover.html`
  and run `pictures/make.py`: it draws `share.jpg`, the top of the README (day and night) and `docs/assets/social.png` from the same styles.

## The AI included

`terms.html` is the contract of the paid AI, `legal.html#ai-included` what happens to the data, and the home page says it twice: under « With Browsie’s AI »
and in « Is it really free? ». Its price, its number of tasks and its privacy are also in `pricing.html`, the comparison, the app, the README and the docs:
change them together.

`pricing.html` is built like a part of the first page: a small name, a title, a frame. It names the models of the included AI: when the server changes model,
change it there. Its three scenes (`.sight`) are drawn in HTML at real size, never a film made small. Its quote section has the form and the three steps of the first page, under another title. **A page is never squeezed to fit a low screen**: the title keeps at least 48 px of air under the menu and the text its size; what does not fit goes
below. Read it at real size on 1274x727 before showing it.

## The menu

It opens pages, never a part of the first page: Use cases, Pricing, Organizations, Docs, GitHub, and the Download button. The ball leads to the first page.
It is written once, `LINKS` in `site/pages.py`, for the menu and the foot. `download.html` and `organizations.html` use the scenes of `pricing.html` (`.sight`).
`organizations.html` opens on its own film, `assets/office.*` (`office-tall.*` on a phone): the office before the team comes in, a ball at each desk, the
last one waiting for a yes. The picture was made with GPT Image, the movement with a local model. The labels of the desks are HTML, placed in percent of
the film: move them if it changes. Its share picture is `share-organizations.jpg`. The first page has its own, `house.*`.
The first page keeps its own parts on both: a short way in, the page says the rest.

## The pages by job

`facebook-marketplace-search.html`, `ai-for-real-estate-agents.html` and `fsbo-leads.html` answer what people type in Google (Semrush, US, January 2027:
« better facebook marketplace search », « claude / chatgpt for real estate agents », « fsbo leads »). Same look, shorter sections: the rules `.use` at the
end of `site.css`.

- The first screen shows the whole film, its four moments and both buttons, from 1274x660 up (`.use .open` in `site.css`): title and film on the left, the
  sentence, the moments and the buttons in one column on the right. The film takes the height that is left (`--film`), never less: a film cut by the bottom
  of the screen looks broken. The title holds on two lines, one is better (`h1.short` gives its room to the film). After a change of `site.css` or `site.js`, run `python3 site/pages.py`: it signs their address.
- Each opens on a film of Browsie doing that job (`.reel`): a real run with a small model, in the real app, on sites made up for the film (Loopmarket,
  Porchlight, Yardsign), cut and sped up, and the caption says so. Four moments under the film (`data-at`, in seconds; `data-tall-at` on a phone) light up
  as it plays and jump to it. Nobody has to read to understand the page.
- **Filming in three minutes**: `site/film/film.py prices homes` runs each job of `site/film/jobs/*.toml` once in a demo instance, with six cameras on the
  same run (computer and phone, light and dark), then cuts, encodes, and writes `site/film/films.json` (where each chapter starts) and a contact sheet to look
  at. `--cut` cuts again from the last take in about 30 s. A new job is one toml (the request, the follow-up, the words the answer must hold, the
  story) and one made-up site in `site/film/demo/sites/`; `site/film/studio.sh` serves the sites again after a change. The demo instance is set up once
  (`docs/deploy.md`, another instance) and its folder is `BROWSIE_STUDIO`. Read the answer before keeping a take. `files` in the toml joins papers
  or photos of `demo/files/` to the request. A site where one signs in must be among the accounts of the demo profile, or Browsie asks which profile to use.
  In a story, `form:4:threadly` films the form of one site, `form:4:tallybook#2` its second one. `foot` shows the end of an answer, its table. Jobs on sites that are not read through the proxy run one
  after the other: film them one at a time. A site that remembers something has a `reset()`, called before each take.
- Each film exists four times: `assets/<film>-day.mp4`, `-night.mp4`, and `-day-tall.mp4`, `-night-tall.mp4` for phones, each with its `.webp` poster. Film
  again when the app changes. On a phone the film comes right after the title.
- **Write the structure before the page**: for each section its job (promise, pain, search intent, proof, objection, quote), its title, its one picture. Then
  compare the page with the first page, side by side at real size. `slop-check` finds no page that tires the eyes.
- One left edge from top to bottom (`--wide`). Words on the left and the thing on the right, or the thing over the whole width: never a zigzag. One picture a
  section, about thirty words beside it, and a different weight each time: the land, a card (`.split`), a wide frame (`.tiles`, `.comps`, `.wall`), the
  evening (`.scene`), a table, the form. Never two numbered lists, never a list of prompts to copy.
- The pictures of the sections are written in HTML, with the real content of the run, in text of 15 px or so. No shrunk screenshot. One note under the film says
  the site was made up; it covers the whole page. `assets/p/` holds the photos, `assets/scene-<film>.webp` the evening of each page, made with local models.
- The evening scene keeps the figures of a run on the real one, its mistakes included. Change a figure only after a new run. No address, no
  seller's name, no photo of theirs.
- Say what the terms of these sites say about automated tools, with the link.
- Each page asks for the quote like the first page: the button « Have it set up for you » at the top and the same form below (`#request`), with an example of
  that job in the box. Change the form, its three steps or the installers in `index.html`, then run `python3 site/pages.py`: it copies them to the other pages.
- The shot of the request ends before the app changes screen (0.1 s after the click at most): later, the tight frame shows a lone « Reading your request... »
  cut in a corner, which looks like a bug. A film cut again gets a new name (`marketplace-day-2.mp4`, its upright cut too): browsers keep the old one a week.
- The end of a film shows the state the sentence announces: never « Ready to send » under « Your listing is online ».
- Address without `.html`.
- `assets/share-<page>.jpg`: the title and a picture of the film, 1200x630. Make it again when one of them changes.
- browsie.dev is a domain property of the Search Console (TXT record at Cloudflare: keep it).
- **Adding a page**: its `.html`, a 480x300 picture of its film (`assets/menu-<name>.webp`), one line in `USES` in `site/pages.py`, then
  `python3 site/pages.py`. It writes the « Use cases » menu and the foot of every page, `sitemap.xml` and `_headers` (`no-transform`, or Cloudflare adds its
  audience script); `--check` says what is late. From seven pages on, the menu turns to small rows by itself (look at it). Never edit the menu by hand in a page.

## Try it with the form

From a copy, because wrangler writes files where it runs:

```bash
d=$(mktemp -d) && cp -r site/public site/functions "$d"
(cd "$d" && npx wrangler pages dev public --kv REQUESTS)
```

## Put it online

Needs `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`, never in this repository.

Done on 1 January 2027: Pages project `browsie-dev`, domain browsie.dev (`www` is redirected to it), store `browsie-site-requests`, worker
`browsie-site-mail`. To publish a change: step 3. From nothing:

1. Create the project, and a KV namespace bound to it as `REQUESTS`: requests are kept there for a year, then deleted by themselves.
2. Turn on Email Routing for the domain, then `npx wrangler deploy` and `npx wrangler secret put TO` in a copy of `mail/`: the address that
   receives the requests, already verified in the Cloudflare account. Bind this worker to the project as `MAIL`. Answering the email writes to
   the person who asked.
3. From a copy as above: `npx wrangler pages deploy public --project-name browsie-dev --branch main`.
4. Another domain? Change it in the head of `public/index.html`, in `mail/` and in the redirect.
5. Send a real request from the live page, and check that it arrives.

Without the store and without the email, the form says that the request did not go through. It never pretends. With the store alone, requests are
kept but nobody is told: look at the keys `request-…`, where `told` is false. More than five requests an hour from one address are refused.
