# jev went round in circles (`error: loop`)

- `error: loop: « A » then « B » 3 times in a row` (or `« A » 4 times in a row`): jev went round in circles, e.g. opened
  a window and closed it unused (amazon.fr's « Votre adresse de livraison », #58). The step stops there instead of
  running to its 60-action budget. After an action, jev now looks again (up to 2 s) at a page that offers only a
  window's « Close » or nothing but controls under a mask, so it no longer closes a window whose fields have not
  arrived yet, and at a page it sees empty because its content is aria-hidden behind a window that has just closed
  (up to 4 s, after a `wait` too); it offers no « Scroll down » while a window has the page locked, and tells the model an action
  did change the page when it did after the first look. If it still loops, do not run the same goal again: open the window with `--keep`, then `admin type` /
  `admin select` / `admin click` / `admin page` and read the page back (on amazon.fr, 2026-11-20, `admin click "Actualiser"` after the
  zip code changed nothing visible within 10 s: check the header with `admin page`, do not assume it worked).
