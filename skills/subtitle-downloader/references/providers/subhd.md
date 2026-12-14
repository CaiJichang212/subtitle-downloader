# Provider Adapter: SubHD (v1.1.0)

SubHD is a major Chinese subtitle platform with fast updates for CJK dramas, Western TV series, and movies (including official streaming subtitles and bilingual fansubs).

---

## 1. Provider Profile (7-Dimension Spec)

| Dimension | Specification |
| :--- | :--- |
| **Provider ID** | `subhd` |
| **Domains & Mirrors** | Primary: `https://subhd.tv`<br>Mirrors: `https://subhd.me`, `https://subhd.one` |
| **Transport Mode** | `browser` (`invoke_subagent`, `TypeName: "browser"`, `Model: "flash"`) |
| **Auth & Anti-Bot** | No login required for normal downloads (logged-in sessions also work smoothly). May occasionally trigger a human-verification gate; never attempt to bypass it. **CRITICAL**: Never include trigger words (`captcha`, `turnstile`, `recaptcha`, `hcaptcha`, `cloudflare`, `bot`) in browser script code or comments — doing so trips static script rejection (`BOT_CHECK_DETECTED` with `has_screenshot: false`) even when no gate exists. |
| **Search Strategy** | Search URL: `https://subhd.tv/search/<URL-encoded-query>`.<br>1. **Western / English TV series**: Search `<English Title> S0X` **first** (e.g., `Game of Thrones S03`). SubHD sorts newest-first, so Chinese queries for classic shows are often buried by spin-offs (e.g., `权力的游戏 第二季` → `龙之家族`).<br>2. **CJK / Chinese shows & movies**: Search Chinese title first, with English/original alias fallback if <2 relevant rows match the show title + season/year.<br>3. Optionally navigate to the show's Douban detail page `/d/<douban_id>` when a search result links to it for clean season browsing. |
| **Download Mechanics** | Deterministic 2-step XHR flow per `<sid>` (runs inside **ONE** Playwright script turn):<br>1. Navigate to `https://subhd.tv/a/<sid>`.<br>2. Wrap clicking `.subtitle-prepare-download` with `page.waitForResponse(r => r.url().includes('/api/sub/prepare-download'))`. Clicking opens an async popup that Playwright's `waitForEvent('popup')` often misses, while the XHR reliably returns JSON `{"success": true, "url": "/down/<sid>"}`.<br>3. Navigate directly to `new URL(data.url, page.url()).href` (`/down/<sid>`).<br>4. Wrap clicking the download button (`下载字幕文件`) with `page.waitForEvent('download')` and capture `await dl.path()` (NEVER use `suggestedFilename`, which loses CJK chars when persisted). |
| **Packaging Habits** | Season packs and official streaming rips are usually `.zip` / `.rar` / `.7z`. Fansub bilingual packs often name files `*.zh.ass` with UTF-8 BOM + CRLF; `subtitle-dl install` automatically detects bilingual content, fixes CP936 ZIP Chinese names, unpacks nested archives, and normalizes to clean UTF-8 LF. |
| **Rate Limit & Concurrency** | Sequential downloads inside one browser session with a 1.5s polite delay between items. Never spawn parallel browser subagents against SubHD. |

---

## 2. Deterministic 2-Turn Browser Playbook (~25–45s Total)

### Turn 1 — Search & Extract Compact Candidate JSON

Instruct the `browser` subagent to run **ONE** script that searches and returns ONLY compact structured rows (never dump `body.innerText` or raw `networkRequests()`):

```javascript
// Clean script: zero trigger words in code or comments
const BASE = "https://subhd.tv"; // Fallback mirrors: https://subhd.me, https://subhd.one
const query = encodeURIComponent("<English Title S0X or Chinese Title>");
await page.goto(`${BASE}/search/${query}`, { waitUntil: "domcontentloaded" });
await page.waitForSelector('a[href^="/a/"]', { timeout: 10000 }).catch(() => {});

const rows = await page.evaluate(() => {
  const seen = new Set();
  const out = [];
  for (const a of document.querySelectorAll('a[href^="/a/"]')) {
    const href = a.getAttribute("href") || "";
    const m = href.match(/^\/a\/([A-Za-z0-9]+)/);
    if (!m || seen.has(m[1])) continue;
    seen.add(m[1]);
    const card = a.closest(".bg-white, .box, tr, .row") || a.parentElement?.parentElement;
    const text = (card ? card.innerText : a.innerText || "").replace(/\s+/g, " ").trim();
    out.push({
      sid: m[1],
      title: (a.innerText || "").trim(),
      snippet: text.slice(0, 260),
      href
    });
    if (out.length >= 30) break;
  }
  return out;
});
return { url: page.url(), count: rows.length, rows };
```

**Candidate Selection Rules**:
1. Filter `rows` to those matching the exact show title & season (reject spin-offs or unrelated shows).
2. If `len(missing_targets) >= 3`, strongly prefer **full-season packs** (title/snippet has `全X集`, `合集`, `Complete`, or `S0X` without `Exx` + archive size `>= 150K`).
3. Rank by: **(a)** requested format (`ASS`/`SRT`) → **(b)** exact language match (`简体`/`双语`) → **(c)** official/trusted fansub group (`官方字幕`, `精校`, `衣柜字幕组`, `人人`, `破烂熊`, `深影`) → **(d)** `log10(downloads)` (prefer 11k-download trusted pack over 300-download repack when both cover the full season).

### Turn 2 — Deterministic Prepare-Response + Download Script (Single Turn)

In **ONE** script call, loop over the selected `<sid>` list:

```javascript
const BASE = "https://subhd.tv"; // Fallback mirrors: https://subhd.me, https://subhd.one
const sids = ["<sid1>"]; // 1 sid for a season pack, or list of sids for single episodes
const downloaded = [];

for (const sid of sids) {
  await page.goto(`${BASE}/a/${sid}`, { waitUntil: "domcontentloaded" });
  const prepBtn = page.locator(".subtitle-prepare-download").first();
  await prepBtn.waitFor({ state: "visible", timeout: 10000 });

  const [prepResp] = await Promise.all([
    page.waitForResponse(r => r.url().includes("/api/sub/prepare-download") && r.request().method() === "POST", { timeout: 15000 }),
    prepBtn.click()
  ]);
  const prepJson = await prepResp.json().catch(() => ({}));
  if (!prepJson.success || !prepJson.url) {
    return { status: "NEED_CHECK", sid, url: page.url(), prepStatus: prepResp.status(), prepJson, downloaded };
  }

  const downUrl = new URL(prepJson.url, page.url()).href;
  await page.goto(downUrl, { waitUntil: "domcontentloaded" });

  const dlBtn = page.locator('button:has-text("下载字幕文件"), a:has-text("下载字幕文件")').first();
  await dlBtn.waitFor({ state: "visible", timeout: 10000 });
  const [dl] = await Promise.all([
    page.waitForEvent("download", { timeout: 30000 }),
    dlBtn.click()
  ]);
  const savePath = await dl.path();
  downloaded.push({ sid, downUrl, savePath, suggested: dl.suggestedFilename() });

  if (sids.length > 1) await page.waitForTimeout(1500);
}
return { status: "OK", downloaded };
```

---

## 3. Prompt Template for `browser` Subagent

Pass concrete values from `subtitle-dl scan`:

```text
Task: Download subtitles from SubHD (https://subhd.tv; mirrors: https://subhd.me, https://subhd.one).
- Show / Aliases: <title> (<english_title>)
- Needed Episodes: <missing_targets>
- Target Language: <language>
- Preferred Release Tokens: <release_tokens>
- Preferred Format: <format>

MANDATORY RULES:
1. SCRIPT HYGIENE: Keep scripts strictly clean. Do NOT write words like "captcha", "turnstile", "recaptcha", "hcaptcha", "cloudflare", or "bot" anywhere in JS code, comments, or selectors.
2. Turn 1 (Search): For Western series, search "<english_title> S0X" first on /search/<query>. Return compact JSON rows (sid, title, snippet) — no bodyPreview dumps. When >=3 episodes are missing, prefer full-season packs ranked by format, language, trusted fansub/official tag, and download count.
3. Turn 2 (Download): For each chosen sid, go to /a/<sid>, wrap .subtitle-prepare-download click with page.waitForResponse(r => r.url().includes('/api/sub/prepare-download')), parse json.url, page.goto(new URL(json.url, page.url()).href), then Promise.all([page.waitForEvent('download'), dlBtn.click()]). Wait 1.5s between multiple sids.
4. COMPACT REPLY: Return a <=5-line JSON summary with sid, savePath (from await dl.path(), NEVER suggestedFilename), release string, and episode coverage.
```

---

## 4. Post-Download Installation

Feed the returned `savePath` directly into `subtitle-dl install`:

```bash
subtitle-dl install \
  --inputs "<savePath>" \
  --target-dir "<target_dir>" \
  --lang "<language>" \
  --format "<format>" \
  --release-hint "<selected_release_string>" \
  --only-matched
```

---

## 5. Mirror & Fallback Rules

- **Primary domain unreachable / timeout**: Retry with `https://subhd.me` then `https://subhd.one`.
- **Resume after genuine human verification**: Resume the **same** browser subagent via `send_message` (never spawn a new one) so the verified session cookie is reused.
- **Partial episode coverage**: Install whatever SubHD provides via `subtitle-dl install`, inspect `still_missing_videos`, and clearly report any remaining gaps.
