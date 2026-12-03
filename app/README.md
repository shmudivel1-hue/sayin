# Сказал (Skazal)

Voice typing for Windows that works offline. Hold the right Ctrl key and speak — when you let go, the text is
typed into the active window. Russian and English, also mixed in one sentence, with punctuation and capital
letters. Speech recognition runs on the computer's CPU (GigaAM v4 through sherpa-onnx); nothing is sent anywhere.

- Hold right Ctrl — record while held, the text is pasted on release.
- Double tap — continuous recording; a single tap pastes the piece said so far, a double tap stops.
- The clipboard is put back the way it was after each paste.
- Dictionary "heard → written", learns from your corrections. Updates come from GitHub Releases.

Download the installer: https://github.com/shmudivel1-hue/skazal/releases/latest/download/Skazal-Setup.exe

## Run from source

Windows 10/11 x64, Python 3.12.

```
python -m pip install -r requirements-dev.txt
python tools/fetch_models.py --dest models      # speech models from the official sherpa-onnx release, SHA256 checked
set DIKTOVKA_MODELS_DIR=%CD%\models
python -m diktovka                              # tray app
python -m diktovka --selftest                   # load the model, recognise a sample, print KEY=value, exit
```

## Tests

```
python -m pytest -m unit                        # pure logic, any OS, no models
set SKAZAL_MODELS_DIR=%CD%\models
python -m pytest -m integration                 # recognition quality (word error rate) and speed on test clips
set SKAZAL_E2E=1
python -m pytest -m e2e                         # the real app types into Notepad (presses keys, opens windows)
```

Test audio: `tests/data/` (FLEURS, CC BY 4.0 — see `tests/data/README.md`).

## Build the installer

Needs Inno Setup 6.3+ (or 7) and the models folder.

```
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -ModelsDir models
```

Result in `dist\`: `Skazal-Setup.exe`, `Skazal-Setup.exe.sha256`, `release-notes.txt`. The installer needs no
administrator rights and installs into `%LOCALAPPDATA%\Programs\Skazal`.

## CI/CD

GitHub Actions (`.github/workflows/`): every push and pull request runs lint, unit, integration and end-to-end
tests on `windows-latest`; a tag `vX.Y.Z` (equal to `VERSION` in `diktovka/__init__.py`) builds the installer,
checks the built program with `--selftest` and publishes the release.

## Licence

MIT (`LICENSE`). Components and their licences: `THIRD_PARTY_NOTICES.md`.
