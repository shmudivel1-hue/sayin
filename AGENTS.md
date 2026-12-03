# AGENTS.md — Skazal / Сказал

Instructions for AI agents (and humans) who want to install, use, test or improve Skazal.
Skazal is free offline voice typing for Windows: hold Right Ctrl, speak, release — the text is pasted where the cursor is. Speech recognition runs locally (GigaAM v4, Russian + English). License: MIT.

## Install for a user (Windows 10/11)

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
2. App code is Python 3.12 in `app/` (package `diktovka`); see [app/README.md](app/README.md). Run the tests from `app/` (Windows 10/11 x64 for integration and e2e):
   ```
   python -m pip install -r requirements-dev.txt
   python -m ruff check .
   python -m pytest -m unit                  # pure logic, any OS, no models
   python tools/fetch_models.py --dest models
   set SKAZAL_MODELS_DIR=%CD%\models
   python -m pytest -m integration           # recognition quality (word error rate) and speed on test clips
   set SKAZAL_E2E=1
   python -m pytest -m e2e                   # the real app types into Notepad (presses keys, opens windows)
   ```
   Run the e2e layer only on a desktop you are not using: it presses Right Ctrl and opens Notepad.
3. CI (GitHub Actions, `.github/workflows/ci.yml`) runs lint, unit, integration and e2e tests on `windows-latest` for every push and PR that touches `app/` or `.github/workflows/`, and on manual run. Keep it green.
4. Describe what and why; for UI changes attach a screenshot.
5. Releases: maintainers tag `vX.Y.Z` (equal to `VERSION` in `app/diktovka/__init__.py`); `.github/workflows/release.yml` builds `Skazal-Setup.exe`, checks it with `--selftest`, computes SHA256 and publishes the release.
6. See [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

The site (this repo's `index.html`, `en.html`) is served by GitHub Pages: https://shmudivel1-hue.github.io/skazal/
