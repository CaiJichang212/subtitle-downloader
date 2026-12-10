# Provider Adapter: SubHD (v0.1)

SubHD is a major Chinese subtitle platform with fast updates for CJK dramas, Western TV series, and movies (including official streaming subtitles and bilingual fansubs).

---

## 1. Provider Profile (7-Dimension Spec)

| Dimension | Specification |
| :--- | :--- |
| **Provider ID** | `subhd` |
| **Domains & Mirrors** | Primary: `https://subhd.tv`<br>Mirrors (displayed on site header): `https://subhd.me`, `https://subhd.one` |
| **Transport Mode** | `browser` (`invoke_subagent`, `TypeName: "browser"`, `Model: "flash"`) |
| **Auth & Anti-Bot** | No login required for normal downloads. May trigger a human-verification gate on first download in a session; once the user passes verification in the browser tab, subsequent downloads in the **same session** typically proceed smoothly. Never attempt to bypass or auto-solve verification. |
| **Search Strategy** | Search URL: `https://subhd.tv/search/<URL-encoded-query>` (or use the page search bar).<br>1. Try Chinese title first (e.g., `第二个信号`).<br>2. If sparse or multi-season ambiguity exists, search English/original title or `Title S02` (e.g., `Signal`).<br>3. Note: SubHD search results show show title, release string (e.g., `Signal.S02E01.1080p.HMAX.WEB-DL.DDP2.0.H.264-ARiC`), source tag (`官方字幕` / `双语`), language tags (`简体` / `繁体` / `英语`), format (`SRT` / `ASS`), size, downloads, and link `/a/<sid>`. |
| **Download Mechanics** | Two-step flow per subtitle ID `<sid>`:<br>1. Detail page `https://subhd.tv/a/<sid>` has button `.btn.btn-danger.down.subtitle-prepare-download` (`下载字幕文件`).<br>2. Clicking it invokes a prepare-download request returning JSON `{"success": true, "url": "/down/<sid>"}` (or triggers human verification).<br>3. On `https://subhd.tv/down/<sid>`, clicking the download button (`下载字幕文件`) triggers a `blob:https://subhd.tv/...` file download (`.rar`, `.zip`, `.7z`, `.srt`, or `.ass`). |
| **Packaging Habits** | Official streaming packs (e.g., HMAX / Netflix / Disney+ rips) are usually `.rar` or `.zip` archives containing multiple language variants together: `*.chs.srt`, `*.cht.srt`, `*.hk.srt` (or `.sc`/`.tc`). Always let `subtitle_helper.py install` extract and filter strictly for the requested language. |
| **Rate Limit & Concurrency** | Sequential downloads inside one browser session with a 1.5–2.5 second pause between items. Do not spawn parallel browser subagents against SubHD. |

---

## 2. Low-Latency Execution Playbook (2–3 Browser Turns Max)

To avoid the 10+ minute slowdown caused by per-episode LLM round-trips, always instruct the `browser` subagent to **batch** search extraction and multi-episode downloading inside `webview_browser` `script` steps.

### Prompt Template for `browser` Subagent (Phase 1: Search + Batch Download)

Pass the concrete values from Stage 0 (`scan`):

```text
Task: Download subtitles from SubHD (https://subhd.tv, fallback mirrors: https://subhd.me, https://subhd.one).
- Title / Aliases: <title> (<aliases>)
- Needed Episodes: <missing_targets, e.g., S02E01, S02E02, S02E03>
- Target Language: <language, e.g., 简体中文 (zh-Hans)>
- Preferred Release Tokens: <release_tokens, e.g., MapoTofu, 1080p, WEB-DL>
- Preferred Format: <format, e.g., SRT or ASS>

CRITICAL EFFICIENCY RULES (minimize LLM turns):
1. Step 1 (Single Script): Navigate directly to https://subhd.tv/search/<encoded_query> (try English alias if Chinese query has <1 relevant hit). Extract ALL matching result rows from the page DOM (title, release text, language tags, format tags, source tags like 官方字幕, and detail href /a/<sid>) in ONE script call.
2. Select the best single candidate per needed episode (or a season pack covering all needed episodes):
   - Must match target episode and include target language (e.g., 简体 for zh-Hans).
   - Prefer matching release group > WEB-DL/1080p official subtitle (官方字幕) > SRT/ASS.
3. Step 2 (Single Batched Download Script): In ONE script call, loop sequentially through every selected <sid>:
   - Navigate to https://subhd.tv/a/<sid>
   - Click the prepare-download button (.subtitle-prepare-download) and wait for navigation or prepare response to /down/<sid> (if redirected or if a human verification / CAPTCHA appears, STOP immediately and report the exact URL and verification prompt to the caller).
   - On https://subhd.tv/down/<sid>, click the download button (下载字幕文件) and wait for the download to complete.
   - Wait 1.5s before proceeding to the next <sid>.
4. Report exact downloaded file paths, filenames, source /a/<sid> URLs, release names, and episode coverage.
```

### Handling Human Verification Pause & Resume

If the browser subagent pauses on human verification (e.g., on `https://subhd.tv/a/Ora9QJ`):
1. Immediately inform the user in plain text which tab/URL requires verification and ask them to reply once verified.
2. When the user confirms ("已验证" / "好了"), resume the **exact same** browser subagent via `send_message` (never spawn a new subagent, which would lose the verified session cookies):
   ```text
   The user completed human verification in the open tab. Resume in the SAME tab/session:
   In ONE batched script call, finish downloading the current episode and loop through all remaining selected <sid>s (<list of /a/<sid> or /down/<sid>>), waiting 1.5s between downloads. Return all downloaded file paths, filenames, and episode coverage.
   ```

---

## 3. Mirror & Error Fallbacks

- **Primary domain unreachable / timeout**: Automatically retry with `https://subhd.me` and `https://subhd.one`.
- **No exact release-group match** (e.g., local video is `MapoTofu` but SubHD only has `HMAX.WEB-DL-ARiC` or `TVING.WEB-DL-SiN`):
  - Select the highest-quality official WEB-DL subtitle matching the same episode and language (`官方字幕` + `简体` + `SRT`).
  - Pass `--release-hint` / note the release difference in the final report so the user knows to check sync offset if needed.
- **Episode still missing on SubHD**: Return partial downloads for available episodes and clearly report missing episodes (in v0.2+, hand off remaining `missing_targets` to the next provider in `providers`).
