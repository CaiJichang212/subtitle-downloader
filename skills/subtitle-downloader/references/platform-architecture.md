# Multi-Platform Subtitle Architecture (Commonality & Variability — v1.0.0)

This document defines the shared core vs. provider-specific adapter boundaries for `subtitle-downloader`. When adding new subtitle platforms beyond `subhd`, follow this contract so the core workflow and `scripts/subtitle_helper.py` remain unchanged.

---

## 1. Commonality (Shared Core Across All Platforms)

Every subtitle platform shares the same domain lifecycle and data structures. These live in `SKILL.md` and `scripts/subtitle_helper.py` (invoked via `subtitle-dl`):

1. **Normalized Request Model**
   - `title`: Primary title + optional aliases (Chinese / English / original language / year)
   - `media_type`: `tv` | `movie` | `auto`
   - `targets`: List of needed episodes (`S03E01`, `S03E02`, ...) or `["MOVIE"]`, auto-derived from `target_dir` videos via `subtitle-dl scan`
   - `language`: Canonical language code (`zh-Hans`, `zh-Hant`, `bilingual`, `bilingual-hans`, `bilingual-hant`, `en`, `ko`, `ja`, `any`)
   - `preferred_release`: Tokens extracted from local video filenames (group, source, resolution, codec, HDR)
   - `format`: `any` | `srt` | `ass`

2. **Normalized Candidate Schema**
   Every provider adapter maps its raw search rows into this uniform JSON shape (consumable by `subtitle-dl rank`):
   ```json
   {
     "provider": "subhd",
     "id": "Z3C8oM",
     "title": "权力的游戏 第三季",
     "release": "Game.of.Thrones.S03.2160p.BluRay.x265-衣柜字幕组",
     "episodes": ["S03E01", "S03E02", "S03E03"],
     "is_season_pack": true,
     "languages": ["bilingual-hans"],
     "formats": ["ass"],
     "source_type": "trusted_fansub",
     "group": "衣柜字幕组",
     "downloads": "11,821",
     "detail_url": "https://subhd.tv/a/Z3C8oM"
   }
   ```

3. **Shared Ranking & Matching Logic (`subtitle-dl rank`)**
   - When `missing_targets >= 3`, full-season packs outrank single episodes.
   - Exact language match (`bilingual-hans` preferred for generic `bilingual`) > release token affinity > official/trusted group (`官方`, `精校`, `衣柜`, `人人`, `破烂熊`, `深影`) > format preference > `log10(downloads)`.
   - Multi-provider fallback: If Provider #1 only covers part of `missing_targets`, pass only `still_missing_videos` to Provider #2.

4. **Shared Local Post-Processing (`subtitle-dl install`)**
   - Archive extraction (`.rar`, `.zip` with CP936 filename fix, `.7z`, `.tar.*`, standalone `.gz`, recursive nested archives up to depth 2, zip-slip & HTML-error-page protection)
   - Content-first language classification (skipping ASS `{\p1}` drawings & OP/ED styles, evenly sampled across start/mid/end, distinguishing `bilingual-hans` vs `bilingual-hant`)
   - Safe encoding detection (`utf-32`/`utf-16`/`utf-8-sig`/`utf-8`/scored `big5` vs `gb18030`/`cp1252`) & clean UTF-8 LF normalization
   - Structural validation (SRT/VTT short+long timestamps, ASS `Dialogue:` lines, `--min-cues` low-cue warning)
   - Video-matched auto-renaming (`<video_stem>.<lang>.<ext>`), `--lang-suffix`, `--only-matched`, `--episodes`, `--release-hint`, and structured `release_note` + `coverage` reporting

---

## 2. Variability Matrix (Provider-Specific Characteristics)

Different subtitle platforms vary across **7 dimensions**. Each provider adapter (`references/providers/<name>.md`) must declare its profile across all 7 dimensions:

| Dimension | `subhd` (v1.0.0, Active) | `zimuku` (Planned) | `assrt` / 伪射手 (Planned) | `opensubtitles` (Planned) | `subdl` (Planned) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Domains & Mirrors** | `subhd.tv` (mirrors: `subhd.me`, `subhd.one`) | Rotating mirrors (`zimuku.org`, `srtku.com`, etc.) | `assrt.net` / `api.assrt.net` | `api.opensubtitles.com` | `api.subdl.com` |
| **2. Transport Mode** | `browser` (2-turn Playwright + `prepare-download` XHR intercept) | `browser` or `http` (redirect chain) | `api` (REST JSON + direct file URL) | `api` (REST JSON + token) | `api` (REST JSON + ZIP) |
| **3. Auth & Anti-Bot** | No login required; strict script hygiene required to avoid false-positive static blocks | Frequent anti-bot checks; mirror rotation | API Token (free registration) | API Key + optional user login (daily quota) | API Key (free tier) |
| **4. Search Strategy** | English `Title S0X` first for Western series; Chinese first for CJK shows; `/d/<douban_id>` | Chinese title, Douban/IMDb ID | Chinese/English title or exact release name via API | English title, IMDb/TMDB ID, or file hash | English title, IMDb/TMDB ID, season/episode params |
| **5. Download Mechanics** | `/a/<id>` → intercept `POST /api/sub/prepare-download` → `goto /down/<id>` → `waitForEvent('download')` → `dl.path()` | Detail page → interstitial page → mirror links | API `detail` returns `file.url` → HTTP GET | API `/download` returns temporary signed link | Direct ZIP download URL |
| **6. Packaging Habits** | Season packs or single-ep `.zip`/`.rar`/`.7z`; bilingual `.zh.ass` with BOM+CRLF | Mixed archives; frequent nested folders & bilingual `.ass` | Single `.srt`/`.ass` or `.zip`/`.rar` | Usually single raw `.srt` per language | Usually `.zip` containing `.srt` files |
| **7. Rate Limit / Concurrency** | Sequential inside single browser session, 1.5s polite delay | Sequential, conservative delay | API QPS limit (1–2 req/s) | Strict daily quota (5–20/day free) | API rate limit; batch ZIP friendly |

---

## 3. Browser Transport Hygiene Contract

All `browser`-transport adapters MUST follow [error-playbook.md](./error-playbook.md):
1. Never put anti-bot trigger keywords in JS script code, comments, or CSS selectors.
2. Always intercept XHR/API responses or download events deterministically in 1 script turn rather than multi-turn DOM probing.
3. Always return `await dl.path()` (actual disk path) in a compact ≤5-line JSON summary.
