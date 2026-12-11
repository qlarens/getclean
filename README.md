# GetClean

[![Release](https://img.shields.io/github/v/release/qlarens/getclean?style=for-the-badge&label=release)](https://github.com/qlarens/getclean/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/qlarens/getclean/total?style=for-the-badge)](https://github.com/qlarens/getclean/releases)
[![License](https://img.shields.io/badge/license-CC%20BY--NC--ND%204.0-lightgrey?style=for-the-badge)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
[![Windows](https://img.shields.io/badge/Windows-10%2F11_x64-0078D4?style=for-the-badge)](https://github.com/qlarens/getclean/releases)

A Windows 10/11 cleaner with a WinUI 3 (Fluent) design. Free, with every feature included. Local only, no telemetry. English and Russian interface. Formerly SCleaner.

<p align="center"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/home-dark.webp"><img src="docs/screenshots/home-light.webp" alt="Home"></picture></p>

<table>
  <tr>
    <td width="33%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/cleanup-dark.webp"><img src="docs/screenshots/cleanup-light.webp" alt="Cleanup"></picture></td>
    <td width="33%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/leftovers-dark.webp"><img src="docs/screenshots/leftovers-light.webp" alt="Leftovers"></picture></td>
    <td width="33%"><picture><source media="(prefers-color-scheme: dark)" srcset="docs/screenshots/settings-dark.webp"><img src="docs/screenshots/settings-light.webp" alt="Settings"></picture></td>
  </tr>
  <tr>
    <td align="center">Cleanup</td>
    <td align="center">Program leftovers</td>
    <td align="center">Settings</td>
  </tr>
</table>

## Features

- **Cleanup**: caches of 20+ browsers and dozens of apps (Electron/CEF apps are detected automatically), Temp, Prefetch, crash dumps, shader and Windows Update caches.
- **Program leftovers**: folders of uninstalled programs, empty folders and registry traces, checked against installed software, shortcuts, Store packages, Steam/Epic games and running processes.
- **Disk analysis**: the largest files in any folder.
- **History**: every cleanup, with registry backups you can restore.
- **Safe**: passwords, cookies, bookmarks and sessions are never touched; leftovers are never preselected; the registry is backed up before changes. Files are deleted permanently.
- **Fluent design**: light and dark themes, the Windows accent color, acrylic translucency on Windows 11 22H2+.
- **Language**: English or Russian, following Windows by default (Settings → Language).

## Usage

Download `GetClean.exe` from [Releases](https://github.com/qlarens/getclean/releases) and run it. No installation; UAC asks for administrator rights. Data is kept in `%LOCALAPPDATA%\GetClean`.

## Rule databases

Besides its own catalog, GetClean reads [winapp2.ini](https://github.com/MoscaDotTo/Winapp2)-format rules:

| File | Source | Enabled by default |
|---|---|---|
| `winapp2.ini` | Bundled: community Winapp2, ~3,700 apps | yes |
| `winsys.ini` | Your import: system rules (CCleaner file name) | yes, once imported |
| `winsys2.ini` | Your import: extra system rules | yes, once imported |
| `winapp3.ini` | Your import: Winapp2's aggressive rules | no |

Import files in **Settings → Rule databases**. Their findings are never preselected and pass the same safety checks; imported rules reach only your user profile. Registry rules (`RegKey`) are not applied yet.

## Development

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe run.py                          # run
.\.venv\Scripts\python.exe -m unittest discover -s tests   # tests
.\.venv\Scripts\python.exe tools\render_screenshots.py     # README screenshots
.\.venv\Scripts\python.exe tools\update_winapp2.py Winapp2.ini  # update the bundled database
.\build.ps1                                                # build\GetClean.exe
```

## License

[CC BY-NC-ND 4.0](LICENSE). Dependencies, Fluent UI System Icons (MIT) and the bundled Winapp2 database (CC BY-SA 4.0) are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). [Report a bug](https://github.com/qlarens/getclean/issues).
