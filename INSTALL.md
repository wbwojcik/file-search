# File Search: install and build guide

What to do on each operating system, from "I just want to use it" to "I want to build it".
**Just want to use it? Follow the short steps in the [README](README.md#install).** This page covers
more options and standalone builds.

| I am on... | Easiest way to get it | Build it myself |
|---|---|---|
| Linux (Ubuntu, Debian, ...) | [Install from source into the app menu](#linux) | `sh packaging/build-linux.sh` |
| Windows 10/11 | Download `FileSearch-Setup.exe` from GitHub Actions ([below](#windows)) | `packaging\build-windows.ps1` |
| macOS (Apple Silicon or Intel) | Download the `.dmg` from GitHub Actions ([below](#macos)) | `sh packaging/build-macos.sh` |
| Server / Docker, no screen | Use the command-line search (`--cli`) | see [Docker](#docker--headless) |

Builds only work on the OS they are for: a Windows installer is made on Windows, a Mac app on a
Mac. GitHub Actions has Windows and Mac machines, so it can build all of them for you
([GitHub](#github-actions-builds)).

---

## Linux

### Option A: install from source (recommended)

Needs only [uv](https://docs.astral.sh/uv/), which also downloads the right Python.

```bash
# 1. uv (once)
curl -LsSf https://astral.sh/uv/install.sh | sh
# open a new terminal afterwards

# 2. get the code
git clone https://github.com/wbwojcik/file-search.git
cd file-search

# 3. install: `file-search` command + "File Search" in the app menu with icon (no sudo)
sh scripts/install-linux.sh
```

Open **File Search** from the app menu, or type `file-search` in a terminal.

- **Update** after `git pull` or any change: run `sh scripts/install-linux.sh` again.
- **Uninstall:** `sh scripts/uninstall-linux.sh`.
- **Run without installing:** `uv sync` then `uv run file-search`.
- **Icon not updated in the dock?** Close the app and open it again from the menu; if it is
  pinned, unpin and pin it again. (The installer gives every new icon a new name, so GNOME
  can't keep showing the old one.)

On a minimal system the window may fail with an error about the "xcb" platform plugin. Install
the Qt libraries:

```bash
sudo apt-get install -y libgl1 libegl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 \
    libdbus-1-3 libglib2.0-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
    libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 fonts-dejavu-core
```

### Option B: standalone build (no Python or uv on the target PC)

```bash
sh packaging/build-linux.sh
```

The result is `dist/FileSearch/` (start `dist/FileSearch/FileSearch`) and
`dist/file-search-linux.tar.gz` to copy to another Linux PC. It is about 220 MB.

---

## Windows

### Use it: install from the GitHub build

1. Download the `file-search-windows` artifact from GitHub Actions
   ([how](#download-the-apps)) and unzip it.
2. Double-click **`FileSearch-Setup.exe`**.
   - It installs for your user only and needs **no admin rights**.
   - It adds **File Search** to the Start menu, optionally with a desktop shortcut.
   - Uninstall it from *Settings → Apps* like any other program.
3. The first time, Windows SmartScreen says *"Windows protected your PC"*, because the app is not
   signed. Click **More info → Run anyway**.

**Portable instead:** the same artifact has `FileSearch-windows.zip`. Unzip it anywhere (also a
USB stick) and run `FileSearch\FileSearch.exe`.

**Command line:** `file-search-cli.exe` is next to `FileSearch.exe`:

```powershell
& "$env:LOCALAPPDATA\Programs\File Search\file-search-cli.exe" C:\data invoice --whole-word
```

(The path is where the installer puts it by default; for the zip use the unzipped folder.)

### Install from source

Install uv (step 1 [below](#build-it-yourself-on-windows)), open a new PowerShell window, then in the
`file-search` folder:

```powershell
uv tool install .
file-search
```

If `file-search` is not found, run `uv tool update-shell` and open a new window. After a code change
run `uv tool install --reinstall .`; remove it with `uv tool uninstall file-search`.

### Build it yourself on Windows

1. Install uv in PowerShell:
   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```
2. Optional, for `Setup.exe`: install [Inno Setup 6](https://jrsoftware.org/isinfo.php) and make
   sure `iscc` is on PATH (usually `C:\Program Files (x86)\Inno Setup 6`).
3. In the `file-search` folder:
   ```powershell
   powershell -ExecutionPolicy ByPass -File packaging\build-windows.ps1
   ```
4. Output is in `dist\`: `FileSearch\` (the app), `FileSearch-windows.zip` and, with Inno Setup,
   `FileSearch-Setup.exe`.

---

## macOS

### Use it: install from the GitHub build

1. Download the right artifact from GitHub Actions ([how](#download-the-apps)) and unzip it:
   - **`file-search-macos-arm64`** for Apple Silicon (M1, M2, M3, M4)
   - **`file-search-macos-intel`** for older Intel Macs (Apple menu → *About This Mac* shows which one you have)
2. Open the **`.dmg`** and drag **File Search** into **Applications**.
3. The first time, macOS blocks it because it is not signed:
   - **Right-click** the app in Applications → **Open** → **Open**; or
   - in *System Settings → Privacy & Security*, click **Open Anyway**; or, in Terminal:
     ```bash
     xattr -dr com.apple.quarantine "/Applications/File Search.app"
     ```
   After that it starts normally from Launchpad and the Dock.

**Command line:** the CLI is inside the app:

```bash
"/Applications/File Search.app/Contents/MacOS/file-search-cli" ~/Downloads invoice
```

### Build it yourself on a Mac

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh     # once, then open a new terminal
cd file-search
sh packaging/build-macos.sh
```

The output is `dist/File Search.app` and `dist/FileSearch-<arch>.dmg`. The build is for the Mac's
own chip (arm64 or Intel).

---

## Docker / headless

There is no window without a screen. In a container or over SSH, use the command-line search:

```bash
uv run file-search --cli /data invoice contract --whole-word --types excel,csv,archive
```

`--types` keys: `text`, `csv`, `excel`, `word`, `pdf`, `powerpoint`, `email`, `archive`, `other`.
For the window inside Docker on a Linux desktop, see "Docker / Debian" in the README.

---

## GitHub Actions builds

### Run the build

Needs write access, so fork the repository first if it is not yours.

- On GitHub: **Actions** → **build** → **Run workflow**; or
- tag a version and push the tag (also bump `version` in `pyproject.toml`):
  ```bash
  git tag v0.1.0 && git push origin v0.1.0
  ```

The workflow runs the tests, then builds macOS (arm64 and Intel), Windows and Linux in parallel.
It takes about 10 to 15 minutes. GitHub supports its last Intel Mac machine (`macos-15-intel`) until
August 2027; after that, delete that entry from `.github/workflows/build.yml`.

### Download the apps

You must be signed in to GitHub to download artifacts.

**Actions** → the finished run → **Artifacts** at the bottom:

| Artifact | Contains |
|---|---|
| `file-search-windows` | `FileSearch-Setup.exe`, `FileSearch-windows.zip` |
| `file-search-macos-arm64` | `FileSearch-arm64.dmg` |
| `file-search-macos-intel` | `FileSearch-x86_64.dmg` |
| `file-search-linux` | `file-search-linux.tar.gz` |

GitHub wraps every artifact in a `.zip`, so unzip it first. Artifacts are kept for 90 days.

---

## Good to know

- **Unsigned apps:** the warnings on Windows and macOS only go away with paid certificates (a
  Windows code-signing certificate, an Apple Developer account plus notarization). Notes are at
  the end of `.github/workflows/build.yml`.
- **Exports stay local:** CSV and MD exports are saved wherever you choose. Don't save them inside
  the repo folder, or they could be committed by mistake.
