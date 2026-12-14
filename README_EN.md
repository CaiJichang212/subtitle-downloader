# Subtitle Downloader (`subtitle-downloader`)

[中文文档](./README.md)

High-speed, extensible external subtitle downloader plugin for Antigravity (v1.0.0). Automates **directory scanning → candidate search & season-pack ranking → deterministic 2-turn browser download → archive extraction / encoding & bilingual verification → video-matched auto-renaming** with a zero-dependency Python 3.9+ CLI (`subtitle-dl`).

---

## Key Features

- **Deterministic 2-Turn SubHD Recipe**: English-first search for Western series + season-pack scoring in Turn 1, followed by a single-script `waitForResponse('/api/sub/prepare-download')` → `page.goto` → `waitForEvent('download')` loop in Turn 2. Eliminates 6-turn XHR debugging and false-positive `BOT_CHECK_DETECTED` script rejections.
- **Zero-Approval Sandboxed CLI (`subtitle-dl`)**: Pure Python stdlib (`scan`, `rank`, `install`) running inside workspace sandbox without unnecessary permission prompts.
- **Content-First Bilingual & Script Classification**: Distinguishes `bilingual-hans`, `bilingual-hant`, `zh-Hans`, and `zh-Hant`; skips ASS `{\p1}` vector drawings and OP/ED styles; samples evenly across start/middle/end; accurately detects EN-ZH bilingual dramas with 15%–23% Hanzi ratios.
- **Hardened Encoding & Archive Engine**:
  - Safe UTF-32 / UTF-16 / UTF-8 BOM handling, quality-scored Big5 vs GB18030 detection (no silent Big5 mojibake), normalized clean UTF-8 LF output.
  - CP936/GBK ZIP Chinese filename decoding, depth-2 nested archive unpacking, standalone `.gz` extraction, zip-slip protection, and HTML error-page rejection.
- **Rich Episode Parsing & Coverage Reporting**: Handles `S03.EP01`, `Season 3 Episode 1`, `第三季第01集`, `S03/01.srt`, `--episodes`, `--only-matched`, `--lang-suffix`, `--allow-bilingual-fallback`, `--release-hint`, `--min-cues`, plus `coverage`, `still_missing_videos`, and automatic `release_note`.

---

## Pipeline

```mermaid
flowchart LR
    A["Stage 0: subtitle-dl scan<br/>Videos & existing subs"] --> B["Stage 1-2: Search & Rank<br/>English-first + season-pack score"]
    B --> C["Stage 3: Deterministic Download<br/>prepare-download XHR -> dl.path()"]
    C --> D["Stage 4: subtitle-dl install<br/>CP936/nested unpack + content verify"]
    D --> E["Installed Subtitles<br/>video_stem.lang.ext + coverage"]
```

---

## Installation (Symlink)

```bash
ln -s /Users/lzc/TNTprojectZ/AprojectZ/plugins/subtitle-downloader \
  ~/.gemini/config/plugins/subtitle-downloader

ln -sf /Users/lzc/TNTprojectZ/AprojectZ/plugins/subtitle-downloader/bin/subtitle-dl \
  ~/.local/bin/subtitle-dl
```

---

## Running Unit Tests

```bash
python3 -m unittest discover -s tests -v
```
