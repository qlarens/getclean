# GetClean

[![Release](https://img.shields.io/github/v/release/qlarens/scleaner?style=for-the-badge&label=release)](https://github.com/qlarens/scleaner/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/qlarens/scleaner/total?style=for-the-badge)](https://github.com/qlarens/scleaner/releases)
[![License](https://img.shields.io/badge/license-CC%20BY--NC--ND%204.0-lightgrey?style=for-the-badge)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](pyproject.toml)
[![Windows](https://img.shields.io/badge/Windows-10%2F11_x64-0078D4?style=for-the-badge)](https://github.com/qlarens/scleaner/releases)

A Windows cleanup utility (formerly SCleaner). It works locally, with no telemetry. The interface is in Russian.

## Usage

Download `GetClean.exe` from [Releases](https://github.com/qlarens/scleaner/releases) and run it: no installation is needed, but you will be asked to confirm UAC.

GetClean clears the caches of 20+ browsers and dozens of applications (including automatically detected Electron/CEF apps), Temp, temporary folders of Store apps, Prefetch, dumps, error reports, and shader and Windows Update caches. It finds large files, folders of uninstalled programs, empty folders and leftover registry entries. Program folders are offered only after being checked against the list of installed software, shortcuts, Store packages, Steam/Epic games and running processes, and are deleted only after explicit confirmation. Files are deleted permanently; registry entries are backed up first. App data lives in `%LOCALAPPDATA%\GetClean` (data from an earlier `%LOCALAPPDATA%\SCleaner` folder is moved there on first launch).

## Rule databases

In addition to its built-in catalog, GetClean reads cleaning rules in the [winapp2.ini](https://github.com/MoscaDotTo/Winapp2) format (the "Rule databases" category):

| File | Source | Enabled by default |
|---|---|---|
| `winapp2.ini` | Bundled: the community Winapp2 database, about 3,700 applications | yes |
| `winsys.ini` | Imported by you: system rules under the file name CCleaner uses | yes, once imported |
| `winsys2.ini` | Imported by you: your own additional system rules | yes, once imported |
| `winapp3.ini` | Imported by you: Winapp2's aggressive rules, which its authors mark as dangerous | no |

Import a file in **Settings → Rule databases**; it is stored in `%LOCALAPPDATA%\GetClean\databases` and replaces the bundled copy of the same name. Findings from databases are never preselected, and they pass the same checks as the built-in catalog. Passwords, cookies, bookmarks and browser sessions are never offered, whatever a rule says. Imported files may only reach folders inside your user profile; rules for ProgramData, Program Files and Windows are taken only from the bundled file, which is verified by its hash. Registry rules (`RegKey`) are not applied yet.

To update the bundled database, take `Non-CCleaner/Winapp2.ini` from the Winapp2 repository and run `python tools/update_winapp2.py path\to\Winapp2.ini`.

## Development

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe run.py                          # run
.\.venv\Scripts\python.exe -m unittest discover -s tests   # tests
.\build.ps1                                                # build\GetClean.exe
```

## License

[CC BY-NC-ND 4.0](LICENSE). Dependencies and the bundled Winapp2 database (CC BY-SA 4.0) are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md). [Report a bug](https://github.com/qlarens/scleaner/issues).
