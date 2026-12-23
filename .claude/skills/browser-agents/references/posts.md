# Preparing a post: LinkedIn, Reddit, editing an X post

- LinkedIn, checked 2026-10-09: `admin jev N https://www.linkedin.com/feed/?shareActive=true "<the composer is open>"
  --keep`, `admin type N "<the post, one paragraph per line, in double quotes>"`, `admin upload N post.png --click
  "Media"`, `admin click N "Next"`, then `a_valider`.
- Reddit, checked 2026-10-09: `admin jev N https://www.reddit.com/r/<sub>/submit/?type=TEXT "<the composer is
  open>" --keep`, `admin type N "<title>" --field "Title"`, `admin type N "<body, one paragraph per line>" --field
  "Post body text field"`, `admin upload N post.png --click "image"` (the image goes on top of the post), then
  `a_valider`: the flair (required) and Post are the user's.
- Editing an X post (open its "Edit post"): a "Heads up" modal (button "Got it") sits over the editor and holds the focus,
  so `admin type` now refuses and names it: `admin click N "Got it"` first. Replace the text with a DOM selection plus a
  real Backspace (`--replace`), never Escape (it closes the edit and the next composer's button "Post" would publish a
  NEW post). Re-read: header "Edit post", button "Update"; only then the user clicks `[data-testid=tweetButton]`
  (`admin click --final` refuses a "Post" button on a page opened as an edit, #176).
