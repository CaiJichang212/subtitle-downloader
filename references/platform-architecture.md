# Multi-Platform Subtitle Architecture (Commonality & Variability)

This document defines the shared core vs. provider-specific adapter boundaries for `subtitle-downloader`. When adding a new subtitle platform beyond v0.1 (`subhd`), follow this contract so the core workflow and `scripts/subtitle_helper.py` remain unchanged.

---

## 1. Commonality (Shared Core Across All Platforms)

Every subtitle platform shares the same domain lifecycle and data structures. These live in `SKILL.md` and `scripts/subtitle_helper.py`:

1. **Normalized Request Model**
   - `title`: Primary title + optional aliases (Chinese / English / original language / year)
   - `media_type`: `tv` | `movie` | `auto`
   - `targets`: List of needed episodes (`S02E01`, `S02E02`, ...) or `["MOVIE"]`, auto-derived from `target_dir` videos via `subtitle_helper.py scan`
   - `language`: Canonical language code (`zh-Hans`, `zh-Hant`, `bilingual`, `en`, `ko`, `ja`, `any`)
   - `preferred_release`: Tokens extracted from local video filenames (group, source, resolution, codec)
   - `format`: `any` | `srt` | `ass`

2. **Normalized Candidate Schema**
   Every provider adapter maps its raw search rows into this uniform JSON shape (consumable by `subtitle_helper.py rank`):
   ```json
   {
     "provider": "subhd",
     "id": "Ora9QJ",
     "title": "第二个信号",
     "release": "Signal.S02E01.1080p.HMAX.WEB-DL.DDP2.0.H.264-ARiC",
     "episodes": ["S02E01"],
     "is_season_pack": false,
     "languages": ["zh-Hans", "zh-Hant"],
     "formats": ["srt"],
     "source_type": "official",
     "downloads": 120,
     "detail_url": "https://subhd.tv/a/Ora9QJ"
   }
   ```

3. **Shared Ranking & Matching Logic**
   - Exact episode or season-pack match > language match > release group/source similarity > official/proofread (`官方`/`精校`) > format match > download popularity.
   - Multi-provider fallback: If Provider #1 only covers 2 of 3 episodes (or has no matching language), pass only the remaining `missing_targets` to Provider #2.

4. **Shared Local Post-Processing (`subtitle_helper.py install`)**
   - Archive extraction (`.rar`, `.zip`, `.7z`, `.tar.*`, or raw subtitle files)
   - Language classification (filename tags + Simplified/Traditional Hanzi heuristic)
   - Encoding detection & UTF-8 normalization (`utf-8-sig`, `utf-8`, `utf-16`, `gb18030`, `big5`)
   - Structural validation (SRT timestamp cues / ASS `[Events]` `Dialogue:` lines)
   - Auto-renaming to align with video filenames in `target_dir` (`<video_stem>.<lang>.<ext>`)

---

## 2. Variability Matrix (Provider-Specific Characteristics)

Different subtitle platforms vary across **7 dimensions**. Each provider adapter (`references/providers/<name>.md`) must declare its profile across all 7 dimensions:

| Dimension | `subhd` (v0.1, Active) | `zimuku` (Planned) | `assrt` / 伪射手 (Planned) | `opensubtitles` (Planned) | `subdl` (Planned) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Domains & Mirrors** | `subhd.tv` (mirrors: `subhd.me`, `subhd.one`) | Rotating mirrors (`zimuku.org`, `srtku.com`, etc.) | `assrt.net` / `api.assrt.net` | `api.opensubtitles.com` | `api.subdl.com` |
| **2. Transport Mode** | `browser` (JS + prepare API + Blob download) | `browser` or `http` (redirect chain) | `api` (REST JSON + direct file URL) | `api` (REST JSON + token) | `api` (REST JSON + ZIP) |
| **3. Auth & Anti-Bot** | Session-level human verification (pass once per session; no login required) | Frequent CF/anti-bot checks; mirror changes | API Token (free registration) | API Key + optional user login (daily quota) | API Key (free tier) |
| **4. Search Strategy** | Chinese or English title (`/search/<query>`); good CJK drama coverage | Chinese title, Douban/IMDb ID; strong movie/US-UK/CJK coverage | Chinese/English title or exact release name via API | English title, IMDb/TMDB ID, or OpenSubtitles file hash | English title, IMDb/TMDB ID, season/episode params |
| **5. Download Mechanics** | Detail `/a/<id>` → `.subtitle-prepare-download` → `/down/<id>` → `blob:` archive | Detail page → interstitial download page → multi-mirror direct links | API `detail` returns `file.url` → direct HTTP GET | API `/download` returns temporary signed link | Direct ZIP download URL from search response |
| **6. Packaging Habits** | Single-episode or pack `.rar`/`.zip`; official packs often bundle `.chs` + `.cht` + `.hk` together | Mixed `.zip`/`.rar`/`.7z`/`.srt`/`.ass`; frequent nested folders & bilingual `.ass` | Single `.srt`/`.ass` or `.zip`/`.rar` | Usually single raw `.srt` per language | Usually `.zip` containing one or more `.srt` files |
| **7. Rate Limit / Concurrency** | Sequential inside single browser session, 1–2s polite delay | Sequential, conservative delay | API QPS limit (e.g., 1–2 req/s) | Strict daily quota (e.g., 5–20/day free) | API rate limit; batch ZIP friendly |

---

## 3. Multi-Provider Orchestration Strategy (v0.2+)

When multiple providers are configured (e.g. `providers: ["assrt", "subhd", "zimuku", "opensubtitles"]`):

1. **Fast-Path First**: Always prefer `api`/`http` providers (zero browser overhead, ~3–5s total) before `browser` providers, unless the user explicitly names a platform or the target is a brand-new CJK drama where SubHD/Zimuku update fastest.
2. **Episode-Level Fallback**: Track `remaining_targets` after each provider. Stop as soon as `remaining_targets` is empty.
3. **Human Verification Isolation**: Only trigger browser-based providers when fast-path providers miss targets, and never open multiple browser subagents concurrently for the same site.

---

## 4. Checklist for Adding a New Provider

To add provider `<name>` (e.g., `zimuku`, `assrt`, `opensubtitles`):

1. Create `references/providers/<name>.md` documenting all 7 dimensions above:
   - Base URLs / mirrors & reachability fallback
   - Transport (`api` / `http` / `browser`) & required env vars (if API key needed; never hardcode secrets)
   - Search URL/API template & query construction rules
   - Parsing rules to map results to the Normalized Candidate Schema
   - Download procedure (including batching script template if `browser`, or CLI script if `api`)
   - Known pitfalls (anti-bot, rate limits, filename quirks)
2. If `transport == "api"` or `"http"`, optionally add a provider fetcher module under `scripts/providers/<name>.py` that downloads raw files into a staging dir and feeds them directly into `scripts/subtitle_helper.py install`.
3. Register `<name>` in `SKILL.md` under Supported Providers.
