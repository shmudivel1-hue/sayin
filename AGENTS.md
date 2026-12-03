# AGENTS.md — Skazal / Сказал

Instructions for AI agents (and humans) who want to install, use, test or improve Skazal.
Skazal is free offline voice typing for Windows: hold Right Ctrl, speak, release — the text is pasted where the cursor is. Speech recognition runs locally (GigaAM v4, Russian + English). License: MIT.

## Install for a user (Windows 10/11)

Status: the first public release is being prepared; until it is published the download link below returns 404.

1. Download the latest installer: https://github.com/shmudivel1-hue/skazal/releases/latest/download/Skazal-Setup.exe
2. Check the SHA256 against the one in the release notes of the latest release: https://github.com/shmudivel1-hue/skazal/releases/latest
3. Run it. No admin rights needed. Windows SmartScreen may show a blue window once: «More info» → «Run anyway».
4. Unattended install (Inno Setup standard flags, not yet verified on this installer): `Skazal-Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`
5. Windows must allow microphone access for desktop apps: Settings → Privacy & security → Microphone.
6. Updates: the app checks the latest GitHub release at start and every 6 hours and offers «Обновить» in the tray.

Ask the user before installing anything on their machine. Never type passwords or tokens on their behalf.

## How it works (for agents helping a user)

- Hold Right Ctrl → speak → release: text is pasted into the active window.
- Double-press Right Ctrl: continuous recording starts. Single press: the chunk spoken so far is pasted, recording continues. Double-press again: recording stops and the whole session text is pasted.
- Recognition is fully offline: neither your voice nor your text leaves the computer. The only network call is the update check to GitHub.
- Tray icon: shows recording state, autostart, «Обновить».

## Give feedback

- Bug: open an issue with the «Bug / Ошибка» template — what happened, steps, Skazal and Windows versions: https://github.com/shmudivel1-hue/skazal/issues/new/choose
- Idea: open an «Idea / Идея» issue or a thread in Discussions → Ideas: https://github.com/shmudivel1-hue/skazal/discussions
- Quick question, or you can't use GitHub / can't open a PR: write to the support bot in Telegram https://t.me/skazal_support_bot (text or voice) — describe the problem or paste your proposed change.
- Security problems: do not open a public issue — see [SECURITY.md](SECURITY.md).
- Agents are welcome to file well-described issues and ideas on behalf of their users. Include what the user was trying to do and what they expected. Do not include personal data or recordings without the user's consent.

## Improve it (pull requests)

1. Fork, branch from `main`, keep one change per PR.
2. App code (Python, in `app/`) and its tests are being published now. Planned CI on `windows-latest` for every PR: unit tests, recognition on sample WAVs, end-to-end paste into Notepad. Until then, PRs to the site and docs are welcome.
3. Describe what and why; for UI changes attach a screenshot.
4. Releases (planned): maintainers tag `vX.Y.Z`; CI builds `Skazal-Setup.exe`, computes SHA256 and publishes the release.
5. See [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

The site (this repo's `index.html`, `en.html`) is served by GitHub Pages: https://shmudivel1-hue.github.io/skazal/
