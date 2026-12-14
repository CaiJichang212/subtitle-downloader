<div align="center">
  <img src="assets/logo.svg" alt="Subtitle Downloader Logo" width="108" />
  <h1>Subtitle Downloader</h1>
  <p>
    <strong>End-to-end external subtitle downloader, content validator &amp; video-matched installer for Antigravity</strong>
  </p>
  <p>
    <em>Deterministic 2-turn SubHD browser downloads, zero-false-positive script hygiene, CP936/nested archive unpacking, and zero-dependency Python CLI.</em>
  </p>

  <p>
    <a href="./README.md">简体中文</a> | <strong>English</strong>
  </p>

  <p>
    <a href="https://github.com/CaiJichang212/subtitle-downloader/releases"><img src="https://img.shields.io/badge/Version-v1.1.0-blue?style=flat-square" alt="Version" /></a>
    <a href="./LICENSE"><img src="https://img.shields.io/badge/License-MIT-green?style=flat-square" alt="License" /></a>
    <a href="https://github.com/CaiJichang212/subtitle-downloader/stargazers"><img src="https://img.shields.io/github/stars/CaiJichang212/subtitle-downloader?style=flat-square&logo=github" alt="GitHub Stars" /></a>
    <a href="https://github.com/CaiJichang212/subtitle-downloader/network/members"><img src="https://img.shields.io/github/forks/CaiJichang212/subtitle-downloader?style=flat-square&logo=git" alt="GitHub Forks" /></a>
    <img src="https://img.shields.io/badge/Python-3.9%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python" />
    <img src="https://img.shields.io/badge/Dependencies-Zero-0F766E?style=flat-square" alt="Zero Dependencies" />
  </p>

  <p>
    <a href="#features">Features</a> •
    <a href="#architecture">Architecture</a> •
    <a href="#benchmarks">Benchmarks</a> •
    <a href="#quick-start">Quick Start</a> •
    <a href="#cli-reference">CLI Reference</a> •
    <a href="#releases">Releases</a> •
    <a href="#ecosystem">Ecosystem</a> •
    <a href="#license">License</a>
  </p>
</div>

---

> **One-line pitch**: Give `<show/movie title + target language + media directory>` → scan missing episodes, run a deterministic 2-turn browser download, unpack & content-verify subtitles → install clean `<video_stem>.<lang>.<ext>` files automatically.

<a id="features"></a>
## ✨ Key Features

- **Deterministic 2-Turn SubHD Browser Recipe**: Turn 1 uses English-first `<English Title> S0X` queries for Western series (avoiding newest-first spin-off pollution) with weighted season-pack ranking (`format`, `lang`, `trusted_group`, `log10(downloads)`). Turn 2 intercepts `POST /api/sub/prepare-download` directly via `page.waitForResponse` and collects `await dl.path()` in a single script call (**collapsing 6 exploratory turns into 1**).
- **Zero-False-Positive Script Hygiene**: Eliminates static anti-bot keyword triggers inside browser scripts that previously caused 43%–50% wasted wall-clock time on false human-verification pauses.
- **Content-First Bilingual & Script Classification**: Distinguishes `bilingual-hans`, `bilingual-hant`, `zh-Hans`, and `zh-Hant`; skips ASS `{\p1}` vector drawings and OP/ED styles; samples evenly across start/middle/end; accurately detects Western EN-ZH bilingual dramas with 15%–23% Hanzi ratios.
- **Hardened Encoding & Archive Engine (Zero Python Dependencies)**:
  - Safe UTF-32 / UTF-16 / UTF-8 BOM handling, quality-scored Big5 vs GB18030 detection (preventing silent Big5 mojibake), normalized BOM-less UTF-8 LF output.
  - Automatic Windows CP936/GBK ZIP Chinese filename decoding, depth-2 nested archive unpacking, standalone `.gz` extraction, zip-slip path traversal guard, and HTML error-page isolation.
- **Sandboxed CLI & Coverage Reporting**: Pure Python 3.9+ stdlib `subtitle-dl` runs 100% sandboxed inside workspaces with zero approval prompts, returning `coverage`, `still_missing_videos`, low-cue warnings, and automatic `release_note` when local video filenames lack release tags.

---

<a id="architecture"></a>
## 📐 Architecture & Pipeline

```mermaid
flowchart LR
    S0["Stage 0 Scan\nsubtitle-dl scan"] --> S1["Stage 1-2 Search & Rank\nEnglish-first + Pack Score"]
    S1 --> S2["Stage 3 Download\nprepare-download -> dl.path()"]
    S2 --> S3["Stage 4 Unpack & Verify\nsubtitle-dl install"]
    S3 -.->|Provider Fallback| S1
    S3 --> S4["Aligned Output\nvideo_stem.lang.ext"]
```

---

<a id="benchmarks"></a>
## ⚡ Real-World Benchmarks

Measured from full *Game of Thrones* Season 2 (10 eps) and Season 3 (10 eps) production runs:

| Metric | v0.1 Actual (S2 · 10 eps) | v0.1 Actual (S3 · 10 eps) | v1.0 Target |
| :--- | ---: | ---: | ---: |
| **End-to-End Wall Time** | 627s (10m 27s) | 312s (5m 12s) | **~45–75s (5–10× faster)** |
| **False CAPTCHA Human Wait** | 273s (43.5%) | 156s (50.0%) | **0s (zero trigger words)** |
| **Browser Script Calls** | 8 calls (13 LLM turns) | 8 calls (13 LLM turns) | **2 calls (2–3 LLM turns)** |
| **Sandbox Blocks / Prompts** | Fell back to ad-hoc script | 2 approval prompts (24s) | **0 (runs in sandbox)** |
| **Language & Encoding Accuracy** | `.zh.ass` & Big5 edge bugs | Silent `release_note: null` | **21 offline regression tests** |

---

<a id="quick-start"></a>
## 🚀 Quick Start

### 1. Prerequisites
- Python **3.9+** (zero third-party Python packages required)
- Optional host extractors: `unrar` / `unar` / `7z` / `bsdtar` (only for `.rar`/`.7z`; `.zip`/`.tar.*`/`.gz` are built-in)

### 2. Install (Antigravity Plugin + Global CLI Symlink)
```bash
git clone https://github.com/CaiJichang212/subtitle-downloader.git
cd subtitle-downloader

# Register as an Antigravity plugin
ln -s "$(pwd)" ~/.gemini/config/plugins/subtitle-downloader

# Register global CLI (ensure ~/.local/bin is in PATH)
mkdir -p ~/.local/bin
ln -sf "$(pwd)/bin/subtitle-dl" ~/.local/bin/subtitle-dl
```

### 3. Minimal Usage Example
```bash
# 1. Scan directory for missing episodes and verify existing subtitles
subtitle-dl scan --target-dir "/path/to/Game.of.Thrones/Season03" --lang bilingual

# 2. Extract, language-filter, validate, normalize UTF-8 LF, and auto-rename
subtitle-dl install \
  --inputs "/path/to/Game.of.Thrones.S03.zip" \
  --target-dir "/path/to/Game.of.Thrones/Season03" \
  --lang bilingual \
  --format ass \
  --lang-suffix bilingual \
  --only-matched
```

---

<a id="cli-reference"></a>
## 🔧 CLI Reference & Repository Layout

<details>
<summary><strong>Click to expand: All CLI subcommands &amp; directory tree</strong></summary>

| Subcommand | Key Flags | Purpose |
| :--- | :--- | :--- |
| `subtitle-dl scan` | `--target-dir`, `--lang`, `--recursive`, `--allow-bilingual-fallback` | Scan videos & content-verified subtitles; output `missing_targets` and host extractors |
| `subtitle-dl rank` | `--candidates`, `--target-episode`, `--missing-episodes`, `--target-count`, `--lang`, `--release-tokens`, `--format` | Score candidates with season-pack priority (`>=3` missing) and `log10(downloads)` |
| `subtitle-dl install` | `--inputs`, `--target-dir`, `--lang`, `--format`, `--rename-mode`, `--episodes`, `--only-matched`, `--lang-suffix`, `--allow-bilingual-fallback`, `--release-hint`, `--min-cues`, `--overwrite`, `--keep-all-langs`, `--dry-run` | Extract (CP936 ZIP / nested / `.gz` / zip-slip guard), verify content language, normalize UTF-8 LF, and install with `coverage` & `still_missing_videos` |

```text
subtitle-downloader/
├── plugin.json                                     # Antigravity plugin manifest
├── assets/logo.svg                                 # Vector plugin badge
├── bin/subtitle-dl                                 # Symlink-resolving CLI launcher
├── skills/subtitle-downloader/
│   ├── SKILL.md                                    # Agent orchestration & 5-stage spec
│   ├── scripts/subtitle_helper.py                  # Zero-dependency CLI engine
│   └── references/
│       ├── providers/subhd.md                      # Deterministic 2-turn SubHD recipe
│       ├── platform-architecture.md                # Multi-platform adapter architecture
│       └── error-playbook.md                       # E1–E9 failure mode playbook
└── tests/test_subtitle_helper.py                   # Offline stdlib regression tests
```

</details>

---

<a id="releases"></a>
## 📈 Releases

| Version | Highlights |
| :--- | :--- |
| **`v1.1`** | Fixed ASS `{\fsp}` false drawing drops, pure Japanese vs ZH-JA bilingual misclassification, WebVTT `STYLE`/`NOTE` pollution, and CP1252 curly-apostrophe GB18030 corruption; added archive magic-byte sniffing, cross-version symlink guards, non-interactive extractor timeouts/fallbacks, and nested archive error isolation; fixed `rank` cross-season pack scoring, token boundary matching, season-dir video context, and `keep`-mode filename collisions; expanded suite to 21 offline tests |
| **`v1.0`** | Packaged as a standalone Antigravity plugin with `subtitle-dl` CLI; deterministic 2-turn SubHD XHR download recipe & zero-false-positive script hygiene; fixed 20+ language, Big5, CP936 ZIP, nested archive, and episode-matching bugs; added 14 offline unit tests & E1–E9 error playbook |
| **`v0.1`** | Initial standalone skill prototype with basic SubHD workflow and `subtitle_helper.py` |

---

<a id="ecosystem"></a>
## 🤝 Ecosystem & Contributing

- **[github-readme-writer](https://github.com/CaiJichang212/github-readme-writer)**: 4-turn high-star bilingual GitHub README & atomic publish plugin
- **[douban-character-kit](https://github.com/CaiJichang212/douban-character-kit)**: High-speed Douban actor-character stills & Chinese poster toolkit

Run the offline test suite:
```bash
python3 -m unittest discover -s tests -v
```

If this plugin saves you time hunting subtitles and fixing encodings, consider giving it a **Star ⭐**!

[![Star History Chart](https://api.star-history.com/svg?repos=CaiJichang212/subtitle-downloader&type=Date)](https://star-history.com/#CaiJichang212/subtitle-downloader&Date)

---

<a id="license"></a>
## 📄 License

Licensed under the [MIT License](./LICENSE).
