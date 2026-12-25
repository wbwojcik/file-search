# file-search

Desktop app that searches keywords across many file types at once and shows exactly where every hit
is: line number, Excel sheet + row + cell, PDF page + line, DOCX paragraph or table row, slide, and
so on. It also looks inside archives. Runs on Windows, Linux and macOS.

- **Many formats:** text and code, CSV/TSV, Excel, Word, PDF, PowerPoint, email, zip/tar/7z
- **Private:** works offline and never changes the files it searches
- **Window or command line:** the same search in both
- **Export:** CSV or a Markdown table

![Search results](docs/screenshot-results.png)

![Start screen](docs/screenshot-start.png)

## Install

Pick your system and follow the steps. You don't need Python: a small free tool called
[uv](https://docs.astral.sh/uv/) sets up everything. You need an internet connection to install, but
not to use the app.

**[Windows](#windows) · [macOS](#macos) · [Linux](#linux)**

### Windows

1. Open the **Start** menu, type `PowerShell` and press Enter.
2. Paste this line and press Enter. It installs uv:

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

3. **Close PowerShell and open it again**, so that it finds uv.
4. Paste this line and press Enter. It installs File Search:

   ```powershell
   uv tool install --python 3.12 https://github.com/wbwojcik/file-search/archive/refs/heads/main.zip
   ```

5. Start the app:

   ```powershell
   file-search
   ```

Next time, only step 5 is needed. Keep the PowerShell window open while you use the app.

### macOS

1. Press **Cmd + Space**, type `Terminal` and press Enter.
2. Paste this line and press Enter. It installs uv:

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

3. **Close Terminal (Cmd + Q) and open it again**, so that it finds uv.
4. Paste this line and press Enter. It installs File Search:

   ```bash
   uv tool install --python 3.12 https://github.com/wbwojcik/file-search/archive/refs/heads/main.zip
   ```

5. Start the app:

   ```bash
   file-search
   ```

Next time, only step 5 is needed. Keep the Terminal window open while you use the app.

### Linux

1. Open a terminal.
2. Paste this line and press Enter. It installs uv (if `curl` is missing on Ubuntu or Debian, first
   run `sudo apt install curl`):

   ```bash
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

3. **Close the terminal and open it again**, so that it finds uv.
4. Paste this line and press Enter. It installs File Search:

   ```bash
   uv tool install --python 3.12 https://github.com/wbwojcik/file-search/archive/refs/heads/main.zip
   ```

5. Start the app:

   ```bash
   file-search
   ```

Next time, only step 5 is needed.

**Want an icon in the app menu?** Do this instead of step 4 (needs `git`), then open "File Search"
from the menu:

```bash
git clone https://github.com/wbwojcik/file-search.git
cd file-search
sh scripts/install-linux.sh
```

To remove this version, run `sh scripts/uninstall-linux.sh` in the same folder.

### Update or uninstall

The same on every system. Update to the newest version:

```bash
uv tool install --reinstall --python 3.12 https://github.com/wbwojcik/file-search/archive/refs/heads/main.zip
```

Uninstall:

```bash
uv tool uninstall file-search
```

### Something went wrong?

| Problem | Fix |
|---|---|
| `uv` is not found | Close the terminal and open it again. If that doesn't help, repeat step 2. |
| `file-search` is not found | Run `uv tool update-shell`, then close the terminal and open it again. |
| Linux: error about the "xcb" platform plugin | Install the Qt libraries listed under [Docker / Debian](#docker--debian). |

To build a standalone app (`.exe`, `.dmg`), see [INSTALL.md](INSTALL.md).

## First search

1. Click **Browse...** and choose a folder.
2. Type a keyword and press Enter. Add more if you like.
3. Click **Search**.
4. Click a result to see the full text, or double-click it to open the file.

## Run from source

```bash
uv sync
uv run file-search            # opens the window
uv run file-search ~/some/dir # window with the folder pre-filled
```

The window is dark blue (Qt, Fusion style + stylesheet; scales on HiDPI). Pick a folder, then type a keyword and press Enter
(or "Add"): it becomes a removable chip (click the x). Commas split into several chips,
`"quotes"` keep a phrase together, duplicates are ignored, "Clear all" empties the list. Press
"Search" (or Ctrl+Enter, or Enter on an empty entry) to run; text still in the entry is added
first. Choose "Match ANY keyword" (a file hits if any keyword occurs) or "Match ALL keywords"
(a file qualifies only if every keyword occurs somewhere in it; all hits are then listed).
Results show file, type, location and the matching keywords. **One row per location**: a line,
row or sentence that matches several keywords is one row, with all of them in the Keyword column
(chip order, joined `, `). Select a row to see its full text with the keywords highlighted,
double-click to open the file, "Copy path" / "Open folder" for its location (for a hit inside an
archive these act on the archive itself). "Open file" and "Open folder" use the real path; "Copy
path" copies the short path shown (see Paths below).

**Paths:** the full path of the searched folder is never shown or written. Every path (table,
detail pane, CLI, CSV, MD, skipped list) starts at the chosen folder's name: searching
`/home/me/docs/reports` shows `/reports/sub/file.csv`, and a hit in an archive
`/reports/x.zip › inner/a.txt`. Always forward slashes, also on Windows.

**Search in:** one checkbox per file type (see below) plus All / None. Unchecked types are not
opened at all; they are counted as "filtered out" in the status line, not as skipped.

**Sort by** (next to "Filter results..."): Search order, File, File type, Keyword or Location.
Ties fall back to type, then file, then location in natural order (`line 2` before `line 10`,
`part2.txt` before `part10.txt`); sorting by Location breaks ties by type, then file.
Clicking a column header works too. Type in "Filter results..." to narrow the rows.

"Export CSV" and "Export MD" (a Markdown table) write exactly the rows
shown, in the order and filter shown, with the columns File, Type, Location, Keyword, Match. Match
in the exports is the **full text** of the line/row/sentence (capped at 5,000 characters, then
`…`); the table and the CLI show a shortened snippet (about 300 characters). "Skipped files..."
lists what could not be read and why.

Esc stops a running search. Options: case sensitive, whole word, regex, include hidden files and folders.

### Docker / Debian

The GUI needs a display (X11 or Wayland socket passed into the container) and these libs
(Debian 12/13 names; `libgl1` and `libegl1` are the important ones):

```bash
apt-get install -y libgl1 libegl1 libxkbcommon0 libxkbcommon-x11-0 libfontconfig1 libdbus-1-3 \
    libglib2.0-0 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
    libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 \
    fonts-dejavu-core
```

Without a display use `--cli`, or `QT_QPA_PLATFORM=offscreen` for tests and screenshots.

## App icons

`file_search/assets/icon.svg` is the source; `uv run python scripts/make_icons.py`
regenerates the PNGs, `icon.ico` (Windows) and `icon.icns` (macOS) in `file_search/assets/icons/`.

## Building for macOS / Windows

Standalone, unsigned desktop builds with PyInstaller (one-folder mode). A build has to be made
on the OS it targets (no cross-compiling). Android is not supported by this Qt stack.

Prerequisites: [uv](https://docs.astral.sh/uv/); Windows: optionally
[Inno Setup](https://jrsoftware.org/isinfo.php) (`iscc` on PATH) for an installer.

```bash
sh packaging/build-macos.sh          # macOS: dist/File Search.app + dist/FileSearch-<arch>.dmg (zip if no hdiutil)
sh packaging/build-linux.sh          # Linux: dist/FileSearch/ + dist/file-search-linux.tar.gz
```

```powershell
powershell -File packaging\build-windows.ps1   # dist\FileSearch\, dist\FileSearch-windows.zip,
                                               # dist\FileSearch-Setup.exe if iscc is on PATH
```

The scripts run `uv sync --group build` (PyInstaller is a build-only dependency) and
`uv run pyinstaller packaging/file-search.spec`. The spec is shared by all OSes; the macOS bundle
id is `local.filesearch.app`. The installer (`packaging/windows-installer.iss`) installs per user,
no admin rights, with a Start-menu shortcut.

The folder holds two executables: `FileSearch` (windowed GUI, no console) and `file-search-cli`
(console exe that always runs the headless search, e.g. `file-search-cli C:\data keyword`),
because a windowed exe on Windows has no stdout. On macOS the CLI is inside the bundle:
`"File Search.app/Contents/MacOS/file-search-cli"`.

Unsigned apps are warned about by the OS:
- macOS: right-click the app, Open; or `xattr -dr com.apple.quarantine "File Search.app"`.
- Windows SmartScreen: More info, then Run anyway.

CI: `.github/workflows/build.yml` builds macOS (arm64 + Intel), Windows and Linux, runs the tests
first and uploads the artifacts. Trigger it from the GitHub Actions tab ("build", Run workflow) or
by pushing a tag `v*`. No secrets, no signing (notes for notarization/signing are at the end of
the file).

## File types ("Search in:" and `--types`)

| Key | Label | Files |
|---|---|---|
| `text` | Text & code | txt, log, md, json, xml, html, yaml, py, js, sh, sql, ... (list in `file_search/filetypes.py`) |
| `csv` | CSV/TSV | csv, tsv |
| `excel` | Excel | xlsx, xlsm, xls |
| `word` | Word | docx |
| `pdf` | PDF | pdf |
| `powerpoint` | PowerPoint | pptx |
| `email` | Email | eml |
| `archive` | Archives | zip, tar, tar.gz/tgz, tar.bz2/tbz2, tar.xz/txz, gz, bz2, xz, 7z, rar |
| `other` | Other text | any other file that looks like text |

The categories are defined once, in `file_search/filetypes.py`. The Type column shows the
extension (`xlsx`, `pdf`), or `zip › csv` for a member of an archive.

## Archives

Zip, tar (plain, gz, bz2, xz), single compressed files (`.csv.gz`, `.txt.xz`, ...) and 7z
(`py7zr`) are searched member by member. A member is searched with the extractor for its own
extension, and only if its type is checked (an Excel file inside a zip needs "Excel" ticked;
the archive itself needs "Archives"). The File column shows
`/folder-name/backup.zip › folder/inner.xlsx` with the usual location (sheet, row, cell, line, page).
Archives inside archives are opened up to 2 levels deep (zip in zip); a third level is skipped.
`.rar` is not supported (it needs an external binary) and is listed as skipped
("rar not supported").

Safety: members are read **in memory only**. Nothing is extracted to disk and member names are
only labels, so `../evil` names cannot write anywhere. Tar symlinks, hard links, devices and
directories are ignored. Encrypted zip/7z members are skipped ("encrypted"); passwords are never
asked. Limits (constants in `file_search/archives.py`; sizes are counted while reading, header
values are not trusted):

| Limit | Value |
|---|---|
| One member, uncompressed | the "max size" setting (`--max-size-mb`, default 50 MB); the archive file itself is not limited |
| All members of one top-level archive, uncompressed | 500 MB (then the rest of that archive is skipped) |
| Members per archive (nested ones included) | 10,000 |
| Zip compression ratio (members over 1 MB) | 1000:1 |
| Nesting depth | 2 |

A broken or unreadable member or archive is listed under "Skipped files..." as
`backup.zip › x.xlsx: reason` and never stops the rest. Stop also interrupts inside an archive.

## Headless CLI

```bash
uv run file-search --cli <folder> <keyword> [<keyword>...] \
    [--case-sensitive] [--whole-word] [--regex] [--all-keywords] \
    [--include-hidden] [--max-size-mb 50] [--types excel,csv,pdf,...]
```

`--types` takes a comma-separated list of the keys in the table above (default: all; add
`archive` to look inside archives). Hits go to stdout as
`path<TAB>location<TAB>[keyword1, keyword2]<TAB>snippet`, one line per location; the counters
and skipped files go to stderr. Exit code 0 = hits, 1 = no hits, 2 = bad input.

## Supported formats

| Type | Location shown |
|---|---|
| Any text (txt, log, md, json, xml, html, yaml, code, ...) | `line N` |
| `.csv` `.tsv` | `row N, cell B7` (row shown joined with ` | `) |
| `.xlsx` `.xlsm` `.xls` | `Sheet 'X', row N, cell B7` (row shown joined with ` | `) |
| `.docx` | `paragraph N`, `table T, row R` |
| `.pdf` | `page P, line L` (text PDFs only, no OCR; encrypted PDFs are skipped) |
| `.pptx` | `slide N`, `slide N notes` |
| `.eml` | `header Subject`, `body line N` (attachments not searched) |

Not searched: `.doc`/`.ppt`/`.odt`, `.rar`, images, any file
that looks binary (NUL bytes in the first 8 KB). Text is read as UTF-8 (BOM handled; invalid bytes
replaced) or UTF-16 with BOM.

Snippets are the line or sentence containing the first match, cut to about 300 characters around
it; the full text is kept (max 5,000 characters, a window around the first match with `…` at
the cut ends) for the detail pane and the exports. Repeated keywords count once.
Symlinks are not followed. Files over the size limit (default 50 MB) and files that fail to
parse are skipped and counted, never fatal. Plain text and CSV/TSV files on disk have no size
limit: they are read line by line, never whole into memory (the limit still applies to them
inside archives). A run stops at 100,000 hits.

## Safety notes

- Office files (`.xlsx` `.xlsm` `.docx` `.pptx`, also inside archives) are zips whose parts the
  libraries read whole, so each part's real size is counted first: a part over 300 MB, a document
  over 600 MB in total or a ratio over 1000:1 is skipped ("document expands to more than 600 MB").
  Limits: `OOXML_MAX_*` in `extractors.py`.
- 7z archives are checked against the 500 MB total from their headers, and every member
  (wanted or not) is counted and Stop-checked while it is decompressed.
- The Markdown export defuses untrusted text: `<` `>` become `&lt;` `&gt;`, `![`
  becomes `\![`, `{{` becomes `{&#123;`. Plain links and URLs stay clickable. The CSV export
  also prefixes cells starting with a tab or carriage return.
- "Open file" (and double-click) asks first for `.html .htm .xhtml .svg .xlsm .xlsb .docm .pptm
  .eml .js .hta .lnk .desktop .sh` (default answer: No). List: `RISKY_SUFFIXES` in `gui.py`.

## Known limits

There is no per-file time limit: a crafted PDF (pypdf) or legacy `.xls` (xlrd) can make a search
slow or memory hungry. Stop works between files, not inside one parser call. A sandboxed child
process is not implemented.

## Development

```bash
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
```

GUI tests run headless (`QT_QPA_PLATFORM=offscreen`). `scripts/screenshot.py FIXTURE_DIR PREFIX`
renders the window to `PREFIX.png` (sorted by file type) and `PREFIX-idle.png` for a visual
check; put a zip and an xlsx in the fixture folder to see archive and Excel rows.

Tests build their fixtures (xlsx, docx, pdf, pptx, eml, zip, tar, 7z) in `tmp_path`; nothing is read from
outside the test folder. The CSV export prefixes cells starting with `= + - @` with `'` so a hit
is not run as a formula when opened in a spreadsheet. Python cannot write encrypted zips, so
the encrypted-zip test sets the "encrypted" flag bit in the headers by hand.

## License

[MIT](LICENSE). The libraries it uses keep their own licenses.
