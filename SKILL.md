---
name: subtitle-downloader
description: >-
  Search, download, extract, language-filter, validate, and auto-rename subtitles
  for TV shows and movies from subtitle platforms into a target directory.
  v0.1 supports SubHD with an extensible provider-adapter architecture for adding
  other platforms (Zimuku, ASSRT, OpenSubtitles, Subdl, etc.). Use when the user
  asks to download subtitles (下载字幕 / 找字幕 / 匹配中文字幕 / 下载外挂字幕)
  by specifying a show/movie title, subtitle language, and target path.
---

# Subtitle Downloader Skill (v0.1)

An extensible, fast, end-to-end workflow to search, download, extract, filter, validate, and install external subtitles (`.srt` / `.ass` / `.ssa` / `.vtt`) for movies and TV series.

- **Current providers (v0.1)**: `subhd` (SubHD — see [references/providers/subhd.md](./references/providers/subhd.md))
- **Extensibility**: Multi-platform commonality/variability architecture and adapter spec in [references/platform-architecture.md](./references/platform-architecture.md)
- **Local helper CLI**: [scripts/subtitle_helper.py](./scripts/subtitle_helper.py) (zero external Python dependencies)

---

## 1. Inputs & Defaults

Parse these inputs from the user request:

| Field | Required | Examples / Defaults |
| :--- | :--- | :--- |
| `title` | Yes | Show/movie name (`第二个信号`, `Signal`, `Oppenheimer`). Keep both Chinese and original/English aliases if known. |
| `language` | Yes | Normalized code: `zh-Hans` (简体中文, default if user says "中文字幕"), `zh-Hant` (繁体中文), `bilingual` (双语/中英/中韩), `en`, `ko`, `ja`, `any`. |
| `target_dir` | Yes | Absolute directory path (e.g., `/Users/lzc/Movies/第二个信号`). |
| `episodes` | Optional | Auto-inferred by scanning videos in `target_dir`; otherwise user-specified (e.g., `S02E01-E03`, `E01`, or `movie`). |
| `preferred_release` | Optional | Auto-inferred from video filenames (e.g., `MapoTofu`, `HMAX`, `WEB-DL`, `1080p`, `BluRay`) or user-specified. |
| `format` | Optional | `any` (default, prefers `.srt` then `.ass`), `srt`, `ass`. |
| `providers` | Optional | Ordered provider list. v0.1 default: `["subhd"]`. |

If `title` or `target_dir` is missing, ask the user concisely before starting.

---

## 2. Standard 5-Stage Pipeline

Follow this unified workflow across all platforms. Keep agent turns minimal and deterministic.

### Stage 0 — Scan Target Directory (Single Command)

Run the bundled helper script to inspect `target_dir` (use `BypassSandbox: true` if `target_dir` is outside the workspace):

```bash
python3 /Users/lzc/.agents/skills/subtitle-downloader/scripts/subtitle_helper.py scan \
  --target-dir "<target_dir>" \
  --lang "<language>"
```

What this returns (JSON):
- All video files found, parsed `season` / `episode` (`SxxExx`), inferred `release_tokens` (group, resolution, source), and existing subtitles.
- `missing_targets`: exact list of episodes (or movie) that still need subtitles.
- `extractors`: available archive extractors on the host (`unrar`, `unar`, `7z`, `bsdtar`, `unzip`).

If `target_dir` does not exist yet or has no video files, rely on the user's explicit `title` + `episodes` (or treat as movie / full-pack download) and create `target_dir` at install time.

### Stage 1 — Select Provider & Load Adapter

1. Iterate through `providers` in priority order (v0.1: `["subhd"]`).
2. Read the active provider's adapter spec in `references/providers/<provider>.md` (for v0.1, read [references/providers/subhd.md](./references/providers/subhd.md)).
3. Check the provider's `transport` mode:
   - `api` / `http`: execute via CLI/script directly (fast path, no browser needed).
   - `browser`: delegate to the `browser` subagent using the **Low-Latency Batching Rules** in Section 3 below.

### Stage 2 — Search & Rank Candidates

1. Build search keywords per the provider's search strategy (e.g., Chinese title first, then English/original title or `SxxExx` if results are sparse).
2. Normalize search results into the standard candidate fields (`id`, `title`, `release`, `languages`, `formats`, `source_type`, `episodes`, `detail_url`).
3. Prefer candidates in this order (can also score programmatically via `subtitle_helper.py rank`):
   1. **Exact episode/pack coverage** matching `missing_targets`
   2. **Target language match** (e.g., explicit `简体` / `chs` for `zh-Hans`; avoid Traditional-only unless user asked for `zh-Hant`)
   3. **Release group / source match** (`MapoTofu`, `HMAX`, `NF`, `TVING`, `WEB-DL`, `BluRay`, `1080p`)
   4. **Quality markers** (`官方字幕`, `精校`, `双语` when requested)
   5. **Format preference** (`.srt` / `.ass`)

### Stage 3 — Download Subtitle Files (With Human Verification Handoff)

- Execute downloads according to the provider adapter's download mechanics.
- **Anti-bot / CAPTCHA Rule**: Never attempt to solve, click through, or bypass any CAPTCHA, Cloudflare Turnstile, or human-verification gate. If triggered, pause immediately, tell the user the exact page/tab needing verification, and wait for the user to confirm. Once confirmed, resume the **same** browser subagent (`send_message`) so the verified session cookie is preserved.
- Collect all downloaded archive/subtitle file paths.

### Stage 4 — Extract, Filter, Validate & Install (Single Command)

Run **one** command to handle extraction, language filtering, encoding normalization, SRT/ASS validation, and automatic video-matched renaming:

```bash
python3 /Users/lzc/.agents/skills/subtitle-downloader/scripts/subtitle_helper.py install \
  --inputs "<downloaded_file_or_dir_1>" "<downloaded_file_or_dir_2>" \
  --target-dir "<target_dir>" \
  --lang "<language>" \
  --format "<format>" \
  --rename-mode auto
```

Key behaviors of `install`:
- Automatically unpacks `.rar`, `.zip`, `.7z`, `.tar.*`, or accepts raw `.srt`/`.ass`/`.ssa`/`.vtt`.
- Filters strictly for the requested `language` using both filename tags (`.chs`, `.sc`, `.zh-cn`, `.cht`, `.hk`, `.tw`, `.双语`, etc.) and content heuristics (Simplified vs. Traditional Hanzi disambiguation when filenames lack language tags).
- Detects source encoding (`utf-8-sig`, `utf-8`, `utf-16`, `gb18030`, `big5`) and writes clean UTF-8 output.
- Validates subtitle structure (non-empty cues & valid timestamps).
- `--rename-mode auto`: if matching video files exist in `target_dir`, renames subtitles to `<video_stem>.<lang_tag>.<ext>` (e.g. `Signal.S02E01.2026.1080p.H265-MapoTofu.chs.srt`) so players (IINA, Infuse, VLC, Plex) auto-load them; otherwise preserves clean normalized filenames.

---

## 3. Performance & Latency Rules (Mandatory)

To prevent multi-minute hangs during browser-based downloads:

1. **Use Lightweight Model for Browser Subagent**: Always pass `Model: "flash"` when invoking `browser` subagent (unless the user explicitly requests otherwise).
2. **Batch Inside Single Browser Script**: Never spend 2–3 separate LLM turns per episode. Instruct the `browser` subagent to:
   - Turn 1: Search and extract **all** candidate IDs/URLs for all missing episodes in one script.
   - Turn 2: Loop through all selected episode IDs in **one** script to trigger downloads sequentially (with 1–2s polite delay between downloads).
   - If human verification interrupts on item #1, pause once; after user confirms, download all remaining items in **one** batched script turn.
3. **Single-Command Local Processing**: Always use `subtitle_helper.py scan` (1 command) and `subtitle_helper.py install` (1 command) instead of chaining ad-hoc `ls`, `unrar`, `head`, `cp` across multiple turns.
4. **Skip Already-Present Subtitles**: By default, skip episodes that already have a valid subtitle of the requested language in `target_dir` (unless the user explicitly asks to re-download/overwrite, in which case pass `--overwrite`).

---

## 4. Verification & Final Report

Before replying to the user:
1. Confirm `subtitle_helper.py install` exited with code `0` and reported `"installed"` entries for every requested episode (or clearly identify any missing episodes).
2. Verify each installed file has `valid: true`, non-zero cue count, and matches the requested language.
3. Report to the user with:
   - Clickable `file://` links to each installed subtitle file
   - Source provider and release version (e.g., `SubHD / 1080p.HMAX.WEB-DL-ARiC`)
   - Note if the downloaded subtitle's release group differs from the local video's release group (remind user to adjust subtitle delay if minor timing offset occurs).
