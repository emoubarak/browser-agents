# Third-party notices

browser-agents is distributed under the MIT license (see `LICENSE`). It builds on or bundles the following
components; their licenses apply to them.

| Component | Use | License / terms |
|---|---|---|
| [jev-ultrafast](https://github.com/browser-use/jev-ultrafast) (Browser Use) | click-decision agent, pinned in `bin/browser-attach` | MIT |
| [Neko](https://github.com/m1k1o/neko) (`ghcr.io/m1k1o/neko/google-chrome:3.1.5`) | worker image: browser streamed over WebRTC | Apache-2.0 |
| Google Chrome | installed in the worker image at build time from Google's apt repository (`worker/Containerfile`) | Google Chrome Terms of Service; not redistributed by this repository |
| [Inter](https://rsms.me/inter/) (`browser_agents/browser_agents/static/vendor/fonts/Inter.woff2`) | back-office typeface | SIL Open Font License 1.1 |
| Python packages (`browser_agents/uv.lock`, `bin/browser-attach.lock`) | FastAPI, Uvicorn, httpx, pytest… | their respective open-source licenses |

Optional integrations are not bundled and follow their own terms: OpenRouter, TypeSafe (Jev Decisions), Telegram,
ntfy, Claude Code, opencode, pi, llama-swap, and any proxy provider you configure.
