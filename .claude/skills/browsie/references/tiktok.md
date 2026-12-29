# TikTok: posts, scheduling, bio, messages, comments, statistics

- TikTok Studio photo post, checked 2026-11-03 (task 264): images in `data/files/N/`, `admin jev N
  https://www.tiktok.com/@<account> "<the profile is shown>" --keep` (the studio URL typed directly is refused),
  `admin click N "Importer"`, `admin click N "Photos"`, `admin upload N slide-01.jpg … slide-07.jpg` (the order
  given is the slide order), `admin type N "<title>" --field "Ajoute un titre accrocheur"`, `admin type N
  "<caption>" --replace` (no `--field`: the description is the active field; `--replace` clears the file name
  TikTok puts there), `admin click N "Afficher plus"`, `admin click N
  "Contenu généré par IA"`, `admin click N "Activer"` in TikTok's dialog, then `a_valider --click "Publier"`.
  « Importer » sometimes opens a « Vidéos » / « Photos » menu instead of the import page (checked 2026-11-15, task
  317): `admin click N "Vidéos"` then presses the profile's own « Vidéos » tab (task 319); aim the menu entry beside
  its sibling, `admin click N "Vidéos" --near "Photos"`.
  Scheduling it (checked 2026-11-14, tasks 293-294; the wheel and the button below, re-checked 2026-11-15 on
  @bouffon_lucide, tasks 315-334, shots of tasks 327 and 330 in `data/shots/`): `admin click N "Programmer" --option`
  picks the radio under « Quand publier » (`--option` presses only a radio, so the final word is allowed), `admin click
  N "Autoriser"` the first time per account (TikTok's « Autoriser la programmation… » consent, the one dialog allowed),
  then set the time yourself, never left to the user (episode 15 went out at the picker's default, 23:25): `admin click
  N "<shown time, e.g. 00:50>"` opens the wheel of hours and minutes. A bare number is never safe there: a plain
  `admin click N "21"` or `admin click N "00"` presses the LAST element whose text holds those digits — a legend
  saying « 2026 » contains « 20 » (tasks 315-334). What worked at every try: the hour with `--near "13"` (13 exists
  only in the column of hours), the minute with `--near "55"` (the wheel offers minutes by 5: 00, 05, … 55), the day
  of the calendar after clicking the shown date (`admin click N "2026-11-15"`, then `--near "28"`). Set the DATE
  before the hour (task 339): today's wheel only lists hours still to come, and clicking only the hour keeps the
  minute already selected (06 + the current 05 gave 06:05).
  The red button at the bottom (« Programmer » / « Publier ») is on screen only after `admin click N "Afficher
  moins"`, which folds the settings: seeing it is the only sure sign Studio is in scheduling mode (task 296 showed
  21:00 with the « Programmer » option and went out at once). Read the shot, then `a_valider --click "Programmer"`
  with the date and time in the detail. And when « Ta marque » is checked, the « Contenu généré par IA » row leaves the
  screen centred on « Qui peut voir cette publication »: `admin click N "Afficher moins"` then `admin click N
  "Afficher plus"` brings it back (tasks 327 and 330).
  Scheduling a post the same way every week: `board/tiktok_prepare.py` of https://github.com/mahdidaemon/content-board runs
  this whole flow as one script; the final click stays yours.
  TikTok Studio video post, pitfalls seen 2026-11-15 (tasks 338-339): `admin upload` right after « Importer » can find
  no file field yet: wait a few seconds and retry. After the upload, an info dialog (« Nouvelles fonctionnalités
  d'édition », « Prévisualise ta vidéo sur ton téléphone ») covers the page: close it with `admin click N "J'ai compris"`
  and check `admin page N` shows no dialog BEFORE `admin type --replace`, otherwise the file name stays in front of the
  caption and « Contenu généré par IA » is not found. If « Activer » is not found, the label may already be on: read the
  shot. Never run `admin jev` once the page is kept (even « read only, click nothing »): it closes the prepared page and
  everything is lost (task 338 had to be redone); check with `admin page N` and the shots of `admin click` only.
  « Divulguer le contenu de la publication » then « Ta marque » for a brand's own promotion.
  Sound: `admin click N "Ajouter un son"`, `admin type N "piano instrumental" --field "Rechercher des sons"`, click a
  suggestion, then `admin click N "Use" --near "<song title>"` (every row has its « Use »); `admin type N ""` after,
  else a_valider says the typed text left the composer.
  Reading TikTok, checked 2026-11-03 (task 269): a post's comments need `admin read N <post url> --click
  "Commentaires"`; TikTok Studio statistics (`/tiktokstudio/analytics/<video id>`) come back empty from `admin read`
  (the page draws late): `admin jev N <url> "wait for the statistics, click the « Spectateurs » tab, stop"` reads them.
  The account-wide audience mixes every post ever made: a video's own « Spectateurs » tab describes its viewers.
- TikTok Studio, posts table (`/tiktokstudio/content?tab=scheduled`, checked 2026-11-29, task 1434): a row's icons carry no
    text, aria-label nor title (their names are tooltips shown on hover, so `click "Supprimer"` finds nothing, whatever the
    window). On a scheduled row Pen / ChartRise / Comments are disabled; the only live one is the bare « ... » button at the
    row's end (inside `aria-haspopup`), which opens a menu: `bin/admin click N 'button[data-tt="components_ActionCell_Clickable"]'
    --css --near "<start of the caption>"` (no `--final`: a no-word control that only opens a menu is allowed). The menu's
    « Supprimer » is then a labelled final click (`click N "Supprimer" --final "<their words>"`, then the dialog's own button). A post with « Divulgation du contenu » on (Ta marque / Contenu de marque) cannot be
    deleted nor edited on the web: « Supprimer » is greyed with the tooltip « Les vidéos à contenu commercial ne peuvent être
    modifiées que sur l'application TikTok » (checked 2026-11-29, task 1477) : only the app can.
    jev lays every tiktok.com page out at 1366 px (`WIDE_SITES` in bin/upstream_check.py; upstream's 1120 hid that button
    and answered BLOCKED, task 1434, and hid the Studio sidebar's menu labels below 1366 on a profile URL, #9); `admin click`
    scrolls a control into view, sideways too, before pressing it.
  - TikTok bio, checked 2026-11-16 (tasks 430-431): `click "Modifier le profil"`, `type "<bio>" --field "Biographie"
    --replace` (80 UTF-16 characters at most: 🇨🇳 counts 4, ⬇️ 2), **wait 4 s**, then `click "Enregistrer"`: clicked at
    once, the dialog closes and nothing is sent. Re-read the public profile. The « Site web » link is app-only.
- TikTok, checked 2026-11-16 (task 419): DM `click "<name>"`, request
  `click "Accepter" --final`, `type --field "Envoyer un message…"` (one line), `click "Envoyer" --final`; Studio
  comment `click "Répondre" --near "<username>" --final`, `type --field "Répondre au commentaire"`, `click
  "button.TUXButton--primary" --css --near "<typed text>" --final`; a reply is 150 characters at most.
