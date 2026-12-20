# Memories Rescue 0.1

Restore photos and videos from your own official Snapchat My Data export into dated folders on Windows or in a modern browser. Keep your original export until you have checked your copies and backed them up.

**100% local.** No uploads, accounts, analytics or network calls. The program never signs in to Snapchat or follows download links. It reads the export in place and writes copies only after confirmation. Choose local folders outside cloud sync and network drives. Your photos can include GPS coordinates, and the report can contain filenames and local paths.

## Why use this?

Snapchat capped free Memories storage at 5GB and now charges for more. You can download your data for free, but what Snapchat gives you is a mess:

- A pile of split ZIP files you have to unzip yourself
- Thousands of files with meaningless timestamp names
- Every photo shows the download date in your gallery, not the day it was taken — years of memories all appear as "today"
- Captions and stickers arrive as separate transparent overlay files, so the Snap looks blank or wrong without them
- Duplicates spread across the split ZIPs
- No organisation, just one giant dump

Memories Rescue turns that export into a library you can actually keep:

- Drop the ZIPs in and it does the rest
- Captions merged back onto your photos
- Real dates restored, so 2021 Snaps sit in 2021 in your gallery
- Duplicates removed
- Sorted into year/month folders with clean filenames
- A report showing exactly what was saved, skipped and deduplicated
- Plain-English steps to get everything onto your phone

Snapchat gives you your data back in the most useless format possible, probably so paying feels easier. This is the bit that makes the free route actually work: download your export, run this once, keep everything forever. No uploads, no account, no subscription — it all runs locally on your computer.

## Request your files

1. In Snapchat open Settings → Privacy Controls → My Data.
2. Turn on **Export your Memories**. Choose **Request Only Memories**, then **All Time**. Include JSON if offered.
3. Submit your request. The download link expires. Download **every ZIP part** while it works. If the export only contains links, request another export that includes the media.

## Run in a browser

The web app is a single file at [web/index.html](web/index.html). Download the file and open it in a current desktop browser, or load it from a trusted HTTPS site. The GitHub source viewer displays code. On iPhone or iPad use Safari with an HTTPS copy of the page. Files may only preview a saved HTML file.

Loading a hosted copy requires a connection. After loading, the web app makes no network calls. It has no analytics, accounts, external fonts or uploads. Keep the tab open and the screen awake. No media is sent to the host.

1. Select all ZIP parts together from Files or Downloads. An extracted folder also works in browsers with a folder picker.
2. Check the review screen, then choose ZIP output or a separate local output folder if offered. Direct folder access is mainly available in desktop Chrome and Edge. Repeating a folder restore reuses byte-identical output. The browser cannot set filesystem modification times on direct writes.
3. Save each ZIP before requesting the next. Batches aim for 48 MiB. A single larger file gets its own ZIP. The final part contains report.txt. Download runs cannot resume after closing the tab. On iPhone tap each ZIP in Files to extract it, then follow the phone instructions below.

Use a current browser with native deflate streams, Web Crypto and worker canvas support. Web processing handles one Memory at a time, with a 128 MiB per-file limit and a 32 MiB limit per history. Large images and movies may exceed a phone’s memory before reaching these limits. For very large exports use the Windows app. The browser uses the dates embedded in media and ZIP entries. The desktop instructions about .rescue.sqlite, file times and the 64 MiB history limit apply only to Windows.

### Restore options on web and Windows

Review shows the whole export. Check any missing files or gaps in numbered ZIPs before you continue. A missing part may be undetectable without a history or a gap in the numbers. Select every part together.

- **Photo captions** defaults to With captions. Clean photos only leaves off the overlay. Both saves one extra photo ending in `_clean.jpg` beside each merged photo. Photos without overlays are saved once. Video captions cannot be merged yet.
- **Media type** starts with photos and videos. Choose either to restore just that type.
- **Date range** starts at All time. Pick a year or choose From and To, including both days in UTC. On Windows enter YYYY-MM-DD. Out-of-range dates are limited to the export. Reverse dates or an empty selection prevent restore.
- **Keep duplicates** is off by default. Within your selection the earliest matching copy wins. Enable this to save all occurrences with separate names.
- **Include undated items** is off by default. When enabled, available files without a reliable date go in `Undated/` regardless of date range. No capture date is added. A ZIP or filesystem may still display a file creation or modification time.

The estimate counts output photos (including extra clean copies) and videos. It uses source sizes, so merging, conversion, metadata and ZIP overhead can change the final size. Each exclusion is counted once, checking unavailable files first, then type, date range, duplicates and undated items. The report records the choices and exclusions. Restored totals count Memories with extra clean files listed separately. Existing files on resume and unreadable files can reduce the number newly written.

### Web development

From the web folder run `npm ci` then `npm run build` to regenerate index.html. Only development requires Node and package installation. Serve the web folder locally with `python -m http.server 3000 --bind 127.0.0.1`. For browser tests install the Python requirements and Playwright 1.62.0 in a test environment, install Chromium and WebKit with Playwright and run `python -m tests.browser` from the repository root while the server is running. Run `python -m tests.restore_options` for the ZIP and folder selection checks.

## Run on Windows

Install the free 64-bit Python **3.12** from python.org for your user account. Include Tcl/Tk, pip and the Python launcher. Put the complete project in a writable local folder. If you downloaded the project as a ZIP, extract that ZIP first.

Double-click **run.cmd**, or run this one command in PowerShell from the project folder.

```powershell
.\run.cmd
```

The launcher creates a private .venv folder and installs the pinned packages from wheels with the package index disabled. No admin rights or separate video tools are needed. The bundled wheels target Windows x64. Their upstream licenses are inside the wheels and checksums are in wheels/SHA256SUMS.

## Restore

1. Drop all the export ZIPs together or choose a folder containing the extracted parts. Use the original independent ZIPs as downloaded.
2. Wait for the scan to read each file. Check the date range, missing entries and duplicates. If parts are missing, start over with the full set. Review the restore options and estimated file counts.
3. Choose a separate, preferably empty output folder. Allow space for the library, optional clean copies and the largest working file and overlay. Confirm to start.
4. Check report.txt and a few photos and videos. Later runs get numbered reports. Files look like `2023/2023-06/2023-06-14_153022.jpg`. Files in the same second get numbered suffixes.
5. Cancel if necessary. Run again with the same inputs and output folder to resume. Leave .rescue.sqlite and restored files in place. The scan repeats to check hashes. Resume checks the saved filename and size. Moving files, changing history or removing the database can lead to extra copies. Use one window per destination.

## Get it on your phone

- **iPhone** — Move a small batch into Files, select it and use Share → Save Images or Save Videos. You can also AirDrop from a Mac or import the media into iCloud Photos yourself.
- **Android** — Unlock your phone, connect over USB, choose File transfer and copy the year folders into Pictures or DCIM. Give the gallery time to refresh.

Transfer full files to preserve metadata. Check the date taken view. Some galleries show date added, apply local time zones or ignore metadata.

## Limits

- The reader prefers Memories JSON, then common HTML tables. It matches filenames, IDs and unique timestamps. It cannot fetch missing media. Without history, use the original Memories folder or a recognizable export layout. Ambiguous matches may appear as missing alongside a separate file. Check the report. A single history file is limited to 64 MiB.
- Dates use UTC. Filename dates are a fallback. A date with no time uses midnight. Entries without a usable date are skipped by default. No download date is substituted.
- JPEG and PNG photos become JPEG. Transparent photo overlays are scaled to the oriented image. Conversion and merging recompress pixels. Other original EXIF fields may be discarded. GPS comes from the history. Images over 40 megapixels are skipped.
- MP4 and MOV copies get movie, track and media header timestamps without re-encoding. Other embedded tags may disagree. Video overlays remain in the export. Playback depends on the phone’s codec support.
- SHA-256 comparisons keep the earliest selected dated copy of identical media with the same overlay. Different overlays remain distinct. Clean copies are counted separately. Output bytes include completed files reused on resume.
- Use ordinary independent ZIPs or an extracted folder. Encrypted or spanned archives are unsupported. Cancellation waits for the current processing step. A forced exit can leave a temporary working folder. A full disk may prevent saving the report.

## Tests

After running the launcher, close the window. From PowerShell run `.\.venv\Scripts\python.exe -m unittest -v` for synthetic fixtures and `.\.venv\Scripts\python.exe -m tests.window` for the desktop smoke test. Tests create temporary data only. The default video fixture tests container headers. Set TEST_CLIP to a generated MP4 with standard 32-bit headers to exercise playable video.
