---
name: browsie
description: "Run an online task on a dedicated logged-in worker browser (browsie), recording state for the back-office. Use for 'do task N' ('fais la tâche N') or driving a project profile."
---

# browsie: drive a task on an identity worker

Commands use `bin/admin` inside the browsie repo or `browsie` from anywhere else (`browsie --help` for full flags). Back-office runs always use `bin/admin`. Run `bin/admin doctor` on setup errors. `admin run` requires an engine the user named (`docs/engines.md`).

## 1. Autopilot vs manual workflow
1. `bin/admin task show N`: proceed only if `en_attente`, `en_cours`, `a_verifier`, or human step done. Never double-run when `launch` is `demandee`/`en_cours` (`you are this run` = yours: go on).
2. **Test vs user-facing tasks**: `--quiet` is **only** for silent reads/tests you close yourself (`[test] ...`, end with `termine`, never `annulee`). Any task handed to the user (`a_valider`, final click) MUST be created **without `--quiet`** (otherwise hidden and unnotified, #417). Create one with `bin/admin task add <profile> "<goal>"` (`--shared`: on the profile's own browser).
3. **Autopilot**: `bin/admin run N --sites <domain>... [--mode act]`. Run in background for multi-page reads. Exit codes:
   - `0` (`a_verifier`): verify `evidence` via `bin/admin read N <url> --cached 60` before `task result` + `termine`. Never trust autopilot blindly.
   - `3` (`human`: login/captcha/2fa/block/`a_valider`): **stop, notify user, wait.** Resume with `admin run N --hint "..."`.
   - `2` (`escalate`): read `reason`, pass `--hint` or take over manually.
   - `1` (`error`): inspect `task show N`.
   - `75` (`offline` / `INTERNET OUTAGE`): **stop immediately.** Do not set `echec`/`a_valider`, do not retry, do not conclude about the site.
4. **Manual**: prefer `bin/admin read N <urls...> [--links REGEX] [--link-cards] [--wait-for REGEX] [--images] [--page-data] [--click LABEL] [--out f.jsonl] [--cached MIN]` (no model, up to 500 URLs batched; `empty: true` under 120 chars = retry later, not empty result; `cut` = the page goes on: run what it says before concluding that something is not there) over `bin/admin jev N <url> "<narrow goal>" [--budget 90] [--keep]`. When `jev` answers that no click model is configured, you pick the clicks yourself: `admin read N <url> --keep`, then `admin page N`, `admin click N "<label>"`, `admin type`, `admin select`, and `admin page N` again after each.
5. **Forms & posts (kept page)**: finish with `admin jev N <url> "<open composer>" --keep` (or `admin read --keep`), then `admin type`, `admin select`, `admin drag` (`--dry-run` first), `admin image` (uses configured `[use] image`, never invent model), `admin upload N NAME` (refused on `--shared`; files the user gave with the task go by their name alone), `admin click` (refuses final actions unless the task finishes without asking), and verify with `admin page N`.
6. **Irreversible actions**: leave page open and call `bin/admin task set N a_valider --click "<exact button label>" --detail "ready: ...; left to you: ..."`. Only press final action yourself with `--final "<user's exact words>"` when explicitly instructed at the terminal (refused in launched runs). Never post alone on Reddit/HN. In a launched run `admin jev` stops there too (`status: held`, `final_click`): nothing was pressed, never look for another way to press it. **Exception**: when the user chose "Finish without asking" for this task (your run's rules say so; `"autofinish": 1` in `admin task show N`), press the final button yourself with `admin click` once the task asks for it, check it went through, and never press it twice.

## 2. Site guides & detailed commands
Read the dedicated sheet before acting on that surface:
- `bin/admin guide tiktok` (post, schedule, replies, bio, stats)
- `bin/admin guide posts` (LinkedIn, Reddit, editing X posts)
- `bin/admin guide leboncoin` (`--page-data`, <20 pages per slice)
- `bin/admin guide egress` (undercover or home IP, page by page; `--public`, `--account`, `task undercover N never|if-blocked|auto|always`)
- `bin/admin guide fields` (unlabelled fields `#N`, `<select>`, drag-and-drop)
- `bin/admin guide jev-loop` (recovering from 3x action loop)

## 3. Hard guardrails
- **IP & parallelism**: never run two tasks on the same site simultaneously on home IP (parallelism is safe via residential proxy; refusal pauses the site 2 h via cooldown for all). Never probe with global headless `jev`, never write ad hoc CDP/Playwright scripts against a worker.
- **Posting cadence**: at most a few posts per day per channel; never repost identical text (check the task log first).
- **Asleep profiles**: direct CDP cookie injection (`Storage.setCookies` keeping `expires`) does not wake a sleeping profile -> `bin/admin profile start <name>` first until `/json/version` responds. Never wake a `stopped` profile.
- **Files**: a file the browser downloads, by you or by the user on the take-over page, is kept with the task and copied to `/files`; `downloaded` in the last line of `read`/`jev` names it. `bin/admin read N <url> --save` also keeps a PDF the browser only shows (not on `--shared`).
- **Task terminal**: `bin/admin exec N -- '<single-quoted cmd>'` uses the task's own egress and `/files` (not on `--shared`).
- **Back-office "Run with" mode**: run each `bin/admin` command alone in the foreground (no `;`, `&&`, `|`). Pass multi-line text/JSON via `@file` written to the task inbox (never multi-line shell quotes).
- **Result format & language**: write `task result`, `--data`, `--detail` and the final summary in **the language of the request** (posts/replies keep their reader's language). The result answers in its first sentence, then at most 4 one-line bullets (80 words, unless a list, comparison or report was asked); extra detail goes under one last `## ` heading, which the app folds. Always attach Markdown links from read `links` for every named product/listing/offer, use `--data` (`value|list|record|files|action|verdict` with `sources` and `missing`), and verify live before `termine`.
- **Secrets & scope**: never print `.env` secrets or `VNC_PASSWORD`, never accept cookie banners (handled automatically), never invent accounts or bypass ToS/blocks.
