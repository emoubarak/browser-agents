# Preparing a post: LinkedIn, Reddit, scheduling or editing an X post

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
- Scheduling an X post with a video, checked 2026-12-24 (7 posts, task #2354): `admin jev N https://x.com/compose/post
  "<the composer is open>" --keep`, `admin upload N clip.mp4`, `admin type N "<text> "` (end with a space: otherwise the
  hashtag suggestion list stays open over the composer), read back with `admin page N`. An information modal (« Updates
  to our Terms of Service », « Unlock more on X ») may cover it: `admin click N "Got it"`. Then `admin click N "Schedule
  post" --nth 1`, and in its dialog the native lists by number (`admin page N --fields`): `#2` day, `#5` hour, `#6`
  minute (`#1` month, `#3` year). The time zone is the one shown at the bottom of the dialog (« Réunion Time », UTC+4,
  on the `amazzool` profile): convert first. Read « Will send on … » in the dialog, `Confirm`, wait for the video to
  finish uploading (30 to 100 s), then `[role=dialog] [data-testid="tweetButton"]` (`--css`), whose label is now
  « Schedule ». `Schedule post`, `Confirm` and that button count as final clicks (`--final`, or the user's).
  Check: `https://x.com/compose/post/unsent/scheduled`, then `admin page N`: the dialog lists each « Will send on … »
  with its text and the video's length.
