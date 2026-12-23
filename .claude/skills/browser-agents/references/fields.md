# Native lists (`admin select`) and drag and drop (`admin drag`)

- `bin/admin select N "<field>" "<option label>" [--nth K]`: choose an option of a **native `<select>` list** (also one inside an open shadow root: OVHcloud's `ods-select` over a
  tom-select, set through its API with `change`/`input`/`odsChange` fired; an `ods-combobox`, by the item's visible text; `--css` clicks
  and `--fields` reach shadow roots too) (LinkedIn's
  « Add project »: Start date Month / Year, « Associated with »), which jev answers BLOCKED on inside a scrolling modal
  and `admin type` cannot reach. No model. The field is found as for `type`: its aria-label, the text of its
  `<label>`, the caption written above it, its placeholder option (« Month »), or `#K` = the K-th field of
  `bin/admin page N --fields`, which now lists the lists too (`tag: select`, the current option as `value`, `options`
  = the first 12 labels, `options_total` when there are more) in the same numbering as `type --field "#K"`: a number
  read before is stale as soon as a list appears or goes. The option is its visible label, case and spaces ignored:
  the exact label first, then the one option that starts with it (`Mar` is March, `Ma` is refused: March or May). It
  is set through the native `HTMLSelectElement` setters with bubbling `input` and `change`, so a React-controlled list
  takes it, and read back 0.5 s later: `selected` is what the page holds. A label naming several lists (the start and
  the end date's `Month`) is refused with their `#K`: add `--nth K` (page order) or give the caption that tells them
  apart (`"Start date" "March"` picks the list that holds March). No option with that label (a disabled one never
  counts), or a page that put the old one back: JSON with `selected`, `options` and `error`, exit 1. It prints
  `{field, n, name, caption, selected, shot, ms}`. Choosing an option is never a final click and it leaves the text of
  `admin type` (checked by `a_valider`) alone. After the date lists, `admin page N --fields` to check them all, then
  `admin click` « Save » stays the user's (`a_valider`). Demo page: `browser_agents/tests/pages/select-modal.html`.
- `bin/admin drag N "<item>" "<target>" [--after] [--css] [--dry-run]`: move an item of a list by **drag and drop** (a `:::`
  handle, a draggable card), no model. It goes just before the target item, just after with `--after`, to the Kth place with `"#K"`
  (`"#1"` = the top), or onto any other element named by its text (a board's column). Off-screen rows are fine: the list is
  scrolled with the item in hand. Prints `{dragged, from, to, of, order, how, shot, ms}`, `order` = the first 12 names read back; exit 1
  when the item is not where asked (`opened`: the list offered another place, nothing was dropped). Rows with no text: `--css` with two
  selectors. **Many lists save on drop, there is no « Save » to leave to the user**: drop only for an order the user asked for;
  otherwise `--dry-run` (the whole gesture, the item put back; `gap_seen: true` = it would land there). Several items to the
  top: in the order wanted, to `"#1"`, `"#2"`, `"#3"`…
  LinkedIn skills (checked 2026-12-13, tasks 2102 and 2114, 75 rows, 5 s; saves on drop, only « Dismiss » in the dialog, kept after a reload): `admin jev N
  https://www.linkedin.com/in/<profile>/details/skills/reorder/ "wait for the list, click nothing" --keep`, then `admin drag N "AI
  Agents" "#1"`, and read `/details/skills/` again with `admin read`.
