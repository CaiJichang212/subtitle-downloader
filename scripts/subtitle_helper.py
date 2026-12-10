#!/usr/bin/env python3
"""
subtitle_helper.py — Platform-agnostic local CLI helper for subtitle-downloader skill.

Subcommands:
  scan     Inspect target directory videos & existing subtitles, output missing targets JSON.
  rank     Score and rank normalized subtitle candidates from any provider.
  install  Extract archives, filter by language, validate & normalize UTF-8, and auto-rename into target_dir.

Zero external dependencies (Python 3.9+ stdlib + optional host unrar/unar/7z/bsdtar for .rar/.7z).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".ts", ".m4v", ".webm", ".flv", ".rmvb", ".wmv"}
SUB_EXTS = {".srt", ".ass", ".ssa", ".vtt"}
ARCHIVE_EXTS = {".rar", ".zip", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz"}

LANG_ALIASES = {
    "zh-hans": "zh-Hans",
    "zh_hans": "zh-Hans",
    "zh-cn": "zh-Hans",
    "zh_cn": "zh-Hans",
    "chs": "zh-Hans",
    "sc": "zh-Hans",
    "gb": "zh-Hans",
    "hans": "zh-Hans",
    "简体": "zh-Hans",
    "简体中文": "zh-Hans",
    "简中": "zh-Hans",
    "中文": "zh-Hans",
    "zh": "zh-Hans",
    "zh-hant": "zh-Hant",
    "zh_hant": "zh-Hant",
    "zh-tw": "zh-Hant",
    "zh-hk": "zh-Hant",
    "cht": "zh-Hant",
    "tc": "zh-Hant",
    "big5": "zh-Hant",
    "hant": "zh-Hant",
    "hk": "zh-Hant",
    "tw": "zh-Hant",
    "繁体": "zh-Hant",
    "繁体中文": "zh-Hant",
    "繁中": "zh-Hant",
    "bilingual": "bilingual",
    "双语": "bilingual",
    "中英": "bilingual",
    "中英双语": "bilingual",
    "中韩": "bilingual",
    "中韩双语": "bilingual",
    "中日": "bilingual",
    "简英": "bilingual",
    "繁英": "bilingual",
    "en": "en",
    "eng": "en",
    "english": "en",
    "英文": "en",
    "英语": "en",
    "ko": "ko",
    "kor": "ko",
    "kr": "ko",
    "korean": "ko",
    "韩文": "ko",
    "韩语": "ko",
    "ja": "ja",
    "jp": "ja",
    "jpn": "ja",
    "japanese": "ja",
    "日文": "ja",
    "日语": "ja",
    "any": "any",
    "all": "any",
}

LANG_FILE_SUFFIX = {
    "zh-Hans": "chs",
    "zh-Hant": "cht",
    "bilingual": "bilingual",
    "en": "eng",
    "ko": "kor",
    "ja": "jpn",
}

SIMPLIFIED_CHARS = set(
    "这个们为说对时会发后里来没还从经现实让点电话车门问关头开听觉应该样边过进给难离证视屏号体么吗干谁"
    "国学长东车义乐书买乱争产亲亿仅仆仪价众优伙伟传伤伦伪伫体余佣佩侣侦侧侨侩俩俭债倾假伟偏做停健偶"
    "偷偿储儿兑党兰兴养兽内冈册写军农冠冬冯冰冲决况冷净凄准凉凌减凑凛几凤凭凯击凿划刘则刚创初删判别"
    "利刮到制刷券刹刺刻剂剃削前剐剑剔剖剥剧剩剪副割劝办功加务劣动助努励劲劳势勋匀包匆汇匮区医华协单"
    "卖卢卫却卷厂厅历厉压厌厕厘厚原厢厦厨厩去县参双发变叙叠只叶号叹叽吁吃合吊同后向吓吕吗君吝吞吟否"
)
TRADITIONAL_CHARS = set(
    "這個們為說對時會發後裡來沒還從經現實讓點電話車門問關頭開聽覺應該樣邊過進給難離證視頻號體麼嗎幹誰"
    "國學長東車義樂書買亂爭產親億僅僕儀價眾優夥偉傳傷倫偽佇體餘傭佩侶偵側僑儈倆儉債傾假偉偏做停健偶"
    "偷償儲兒兌黨蘭興養獸內岡冊寫軍農冠冬馮冰沖決況冷淨淒準涼凌減湊凜幾鳳憑凱擊鑿劃劉則剛創初刪判別"
    "利刮到製刷券剎刺刻劑剃削前剮劍剔剖剝劇剩剪副割勸辦功加務劣動助努勵勁勞勢勳勻包匆匯匱區醫華協單"
    "賣盧衛卻捲廠廳歷厲壓厭廁厘厚原廂廈廚廄去縣參雙發變敘疊隻葉號嘆嘰籲吃合弔同後向嚇呂嗎君吝吞吟否"
)
# Keep strictly disjoint sets for accurate discrimination
_SIMP_ONLY = SIMPLIFIED_CHARS - TRADITIONAL_CHARS
_TRAD_ONLY = TRADITIONAL_CHARS - SIMPLIFIED_CHARS


def normalize_lang(raw: str) -> str:
    key = raw.strip().lower()
    if key in LANG_ALIASES:
        return LANG_ALIASES[key]
    for k, v in LANG_ALIASES.items():
        if k in key:
            return v
    return raw.strip()


def parse_episode_key(name: str) -> Optional[str]:
    """Extract canonical episode key like S02E01 or E01 from a filename or release string."""
    # Pattern 1: S02E01 / s2e1 / S02.E01 / S02_E01
    m = re.search(r"(?<![a-zA-Z0-9])S(\d{1,2})[.\-_ ]?E(\d{1,3})(?![0-9])", name, re.IGNORECASE)
    if m:
        return f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}"
    # Pattern 2: 2x01
    m = re.search(r"(?<![a-zA-Z0-9])(\d{1,2})x(\d{1,3})(?![0-9])", name, re.IGNORECASE)
    if m:
        return f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}"
    # Pattern 3: EP01 / E01
    m = re.search(r"(?<![a-zA-Z0-9])EP?(\d{1,3})(?![0-9])", name, re.IGNORECASE)
    if m:
        return f"E{int(m.group(1)):02d}"
    # Pattern 4: 第01集 / 第1话
    m = re.search(r"第\s*(\d{1,3})\s*[集话話期]", name)
    if m:
        return f"E{int(m.group(1)):02d}"
    return None


def parse_release_group(name: str) -> Optional[str]:
    """Extract trailing release group token after '-' (e.g. MapoTofu, ARiC, SiN)."""
    stem = Path(name).stem
    # Strip trailing language tags like .chs / .cht / .eng before checking group
    stem = re.sub(
        r"(?:\.(?:chs|cht|sc|tc|eng|en|kor|ko|jpn|ja|hk|tw|gb|big5|bilingual|zh-hans|zh-hant|zh-cn|zh-tw))+$",
        "",
        stem,
        flags=re.IGNORECASE,
    )
    m_grp = re.search(r"-([A-Za-z0-9_]{2,24})$", stem)
    if m_grp:
        grp = m_grp.group(1)
        if grp.lower() not in {"dl", "rip", "chs", "cht", "eng", "kor", "jpn", "hk", "tw", "h264", "h265", "x264", "x265"}:
            return grp
    return None


def parse_release_tokens(name: str) -> List[str]:
    """Extract informative release tokens (resolution, source, codec, release group)."""
    tokens: List[str] = []
    stem = Path(name).stem
    for pat in [
        r"\b(2160p|4k|1080p|720p|480p)\b",
        r"\b(WEB-DL|WEBRip|BluRay|BDRip|HDTV|REMUX|HDRip)\b",
        r"\b(HMAX|TVING|NF|Netflix|DSNP|AMZN|ATVP|Viu|iQIYI|Baha)\b",
        r"\b(H\.?265|x265|HEVC|H\.?264|x264|AV1)\b",
    ]:
        for m in re.finditer(pat, stem, re.IGNORECASE):
            val = m.group(1)
            if val.lower() not in [t.lower() for t in tokens]:
                tokens.append(val)
    grp = parse_release_group(name)
    if grp and grp.lower() not in [t.lower() for t in tokens]:
        tokens.append(grp)
    return tokens


def classify_filename_lang(filename: str) -> Optional[str]:
    """Classify subtitle language from filename tags."""
    low = filename.lower()
    # Bilingual patterns first (most specific)
    bilingual_patterns = [
        r"双语", r"双字", r"中英", r"简英", r"繁英", r"中韩", r"中日", r"bilingual",
        r"chs[&._\-+ ]+(eng|en|kor|kr|jpn|jp)",
        r"(eng|en|kor|kr|jpn|jp)[&._\-+ ]+chs",
        r"cht[&._\-+ ]+(eng|en|kor|kr|jpn|jp)",
        r"(eng|en|kor|kr|jpn|jp)[&._\-+ ]+cht",
        r"sc[&._\-+ ]+(en|eng)",
        r"tc[&._\-+ ]+(en|eng)",
    ]
    for pat in bilingual_patterns:
        if re.search(pat, low):
            return "bilingual"

    # Traditional Chinese
    trad_patterns = [
        r"(?:^|[.\-_ \[\(])(cht|tc|big5|hant|zh[-_]hant|zh[-_]tw|zh[-_]hk|hk|tw)(?:[.\-_ \]\)]|$)",
        r"繁体", r"繁中", r"繁字", r"港版", r"台版", r"粵語", r"粤语",
    ]
    # Simplified Chinese
    simp_patterns = [
        r"(?:^|[.\-_ \[\(])(chs|sc|gb|hans|zh[-_]hans|zh[-_]cn|cn)(?:[.\-_ \]\)]|$)",
        r"简体", r"简中", r"简字",
    ]
    is_trad = any(re.search(p, low) for p in trad_patterns)
    is_simp = any(re.search(p, low) for p in simp_patterns)
    if is_simp and not is_trad:
        return "zh-Hans"
    if is_trad and not is_simp:
        return "zh-Hant"

    # English / Korean / Japanese
    if re.search(r"(?:^|[.\-_ \[\(])(eng|en|en[-_]us|en[-_]gb)(?:[.\-_ \]\)]|$)|英文|英语", low):
        return "en"
    if re.search(r"(?:^|[.\-_ \[\(])(kor|ko|kr)(?:[.\-_ \]\)]|$)|韩文|韩语", low):
        return "ko"
    if re.search(r"(?:^|[.\-_ \[\(])(jpn|ja|jp)(?:[.\-_ \]\)]|$)|日文|日语", low):
        return "ja"
    return None


def decode_text(raw: bytes) -> Tuple[str, str]:
    """Decode subtitle bytes into (text, detected_encoding)."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16"), "utf-16"
    for enc in ("utf-8", "gb18030", "big5", "utf-16", "cp1252"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace"), "utf-8-lossy"


def extract_dialogue_sample(text: str, ext: str) -> Tuple[int, str]:
    """Validate subtitle structure and return (cue_count, sample_dialogue_text)."""
    ext = ext.lower()
    lines = text.splitlines()
    if ext in (".srt", ".vtt"):
        cues = 0
        dialogue_parts: List[str] = []
        time_re = re.compile(r"\d{1,2}:\d{2}:\d{2}[,.]\d{3}\s*-->\s*\d{1,2}:\d{2}:\d{2}[,.]\d{3}")
        for ln in lines:
            s = ln.strip()
            if time_re.search(s):
                cues += 1
            elif s and not s.isdigit() and not s.startswith("WEBVTT"):
                cleaned = re.sub(r"<[^>]+>", "", s)
                cleaned = re.sub(r"\{[^}]+\}", "", cleaned)
                if cleaned:
                    dialogue_parts.append(cleaned)
        return cues, "\n".join(dialogue_parts[:300])

    if ext in (".ass", ".ssa"):
        cues = 0
        dialogue_parts = []
        for ln in lines:
            if ln.startswith("Dialogue:"):
                cues += 1
                parts = ln.split(",", 9)
                if len(parts) == 10:
                    cleaned = re.sub(r"\{[^}]*\}", "", parts[9]).replace("\\N", " ").replace("\\n", " ").strip()
                    if cleaned:
                        dialogue_parts.append(cleaned)
        return cues, "\n".join(dialogue_parts[:300])

    return 0, ""


def classify_content_lang(sample: str) -> str:
    """Heuristic language classification from subtitle dialogue text."""
    if not sample:
        return "unknown"
    hanzi = sum(1 for ch in sample if "\u4e00" <= ch <= "\u9fff")
    hangul = sum(1 for ch in sample if "\uac00" <= ch <= "\ud7a3")
    kana = sum(1 for ch in sample if ("\u3040" <= ch <= "\u30ff"))
    latin = sum(1 for ch in sample if ("A" <= ch <= "Z" or "a" <= ch <= "z"))
    total = max(hanzi + hangul + kana + latin, 1)

    if hanzi / total >= 0.25:
        # Check if bilingual (substantial non-Chinese alongside Chinese)
        if latin / total >= 0.35 or hangul / total >= 0.20 or kana / total >= 0.20:
            return "bilingual"
        simp_hits = sum(1 for ch in sample if ch in _SIMP_ONLY)
        trad_hits = sum(1 for ch in sample if ch in _TRAD_ONLY)
        if trad_hits > simp_hits * 1.5 and trad_hits >= 5:
            return "zh-Hant"
        return "zh-Hans"

    if hangul / total >= 0.30:
        return "ko"
    if kana / total >= 0.15:
        return "ja"
    if latin / total >= 0.50:
        return "en"
    return "unknown"


def detect_extractors() -> Dict[str, Optional[str]]:
    return {tool: shutil.which(tool) for tool in ("unrar", "unar", "7z", "bsdtar", "unzip")}


def extract_archive(archive_path: Path, out_dir: Path) -> None:
    """Extract a single archive into out_dir."""
    ext = archive_path.suffix.lower()
    out_dir.mkdir(parents=True, exist_ok=True)

    if ext == ".zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            zf.extractall(out_dir)
        return

    if ext in (".tar", ".tgz", ".gz", ".bz2", ".xz") and tarfile.is_tarfile(archive_path):
        with tarfile.open(archive_path, "r:*") as tf:
            tf.extractall(out_dir)
        return

    extractors = detect_extractors()
    if ext == ".rar":
        if extractors["unrar"]:
            cmd = [extractors["unrar"], "x", "-o+", "-idq", str(archive_path), str(out_dir) + os.sep]
        elif extractors["unar"]:
            cmd = [extractors["unar"], "-f", "-q", "-o", str(out_dir), str(archive_path)]
        elif extractors["7z"]:
            cmd = [extractors["7z"], "x", "-y", f"-o{out_dir}", str(archive_path)]
        elif extractors["bsdtar"]:
            cmd = [extractors["bsdtar"], "-xf", str(archive_path), "-C", str(out_dir)]
        else:
            raise RuntimeError(f"No extractor available for .rar file: {archive_path.name} (install unrar or unar)")
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return

    if ext == ".7z":
        if extractors["7z"]:
            cmd = [extractors["7z"], "x", "-y", f"-o{out_dir}", str(archive_path)]
        elif extractors["unar"]:
            cmd = [extractors["unar"], "-f", "-q", "-o", str(out_dir), str(archive_path)]
        elif extractors["bsdtar"]:
            cmd = [extractors["bsdtar"], "-xf", str(archive_path), "-C", str(out_dir)]
        else:
            raise RuntimeError(f"No extractor available for .7z file: {archive_path.name} (install p7zip or unar)")
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return

    raise RuntimeError(f"Unsupported archive format: {archive_path}")


# ---------------------------------------------------------------------------
# Subcommand: scan
# ---------------------------------------------------------------------------
def cmd_scan(args: argparse.Namespace) -> int:
    target_dir = Path(args.target_dir).expanduser()
    target_lang = normalize_lang(args.lang)

    result: Dict[str, Any] = {
        "target_dir": str(target_dir),
        "exists": target_dir.exists(),
        "requested_lang": target_lang,
        "extractors": detect_extractors(),
        "videos": [],
        "existing_subtitles": [],
        "missing_targets": [],
        "inferred_release_tokens": [],
    }

    if not target_dir.exists():
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    videos: List[Path] = []
    subs: List[Path] = []
    for p in sorted(target_dir.iterdir()):
        if not p.is_file() or p.name.startswith("."):
            continue
        ext = p.suffix.lower()
        if ext in VIDEO_EXTS:
            videos.append(p)
        elif ext in SUB_EXTS:
            subs.append(p)

    sub_entries = []
    for s in subs:
        ep = parse_episode_key(s.name)
        flang = classify_filename_lang(s.name) or "unknown"
        sub_entries.append({
            "filename": s.name,
            "episode": ep,
            "detected_lang": flang,
            "size_bytes": s.stat().st_size,
        })
    result["existing_subtitles"] = sub_entries

    token_counts: Dict[str, int] = {}
    for v in videos:
        ep = parse_episode_key(v.name)
        tokens = parse_release_tokens(v.name)
        for t in tokens:
            token_counts[t] = token_counts.get(t, 0) + 1

        # Check if an existing subtitle matches this video and requested language
        matched_subs = []
        for s in sub_entries:
            same_stem = s["filename"].startswith(v.stem)
            same_ep = (ep is not None and s["episode"] == ep)
            if same_stem or same_ep:
                if target_lang == "any" or s["detected_lang"] == target_lang or (s["detected_lang"] == "unknown" and same_stem):
                    matched_subs.append(s["filename"])

        has_sub = len(matched_subs) > 0
        result["videos"].append({
            "filename": v.name,
            "stem": v.stem,
            "episode": ep,
            "release_tokens": tokens,
            "has_requested_sub": has_sub,
            "matched_subtitles": matched_subs,
        })
        if not has_sub:
            result["missing_targets"].append(ep if ep else v.stem)

    result["inferred_release_tokens"] = [
        k for k, _ in sorted(token_counts.items(), key=lambda kv: (-kv[1], kv[0]))
    ]
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# Subcommand: rank
# ---------------------------------------------------------------------------
def score_candidate(
    cand: Dict[str, Any],
    target_episode: Optional[str],
    target_lang: str,
    release_tokens: Sequence[str],
    pref_format: str,
) -> Tuple[int, List[str]]:
    score = 0
    reasons: List[str] = []

    eps = [str(e).upper() for e in cand.get("episodes", [])]
    if target_episode:
        te = target_episode.upper()
        if te in eps:
            score += 100
            reasons.append(f"exact_episode:{te}")
        elif cand.get("is_season_pack"):
            score += 80
            reasons.append("season_pack")
        elif any(te.endswith(e) or e.endswith(te) for e in eps if e):
            score += 60
            reasons.append("partial_episode_match")
        else:
            score -= 50

    langs = [normalize_lang(str(l)) for l in cand.get("languages", [])]
    if target_lang == "any":
        score += 20
    elif target_lang in langs:
        score += 60
        reasons.append(f"lang:{target_lang}")
    elif target_lang == "zh-Hans" and "bilingual" in langs:
        score += 35
        reasons.append("lang:bilingual_fallback")
    else:
        score -= 40

    rel_str = f"{cand.get('release', '')} {cand.get('title', '')}".lower()
    matched_tokens = [t for t in release_tokens if t.lower() in rel_str]
    if matched_tokens:
        score += 15 * len(matched_tokens)
        reasons.append("release_tokens:" + ",".join(matched_tokens))

    source_type = str(cand.get("source_type", "")).lower()
    if any(k in source_type for k in ("official", "官方", "精校")):
        score += 25
        reasons.append("official_or_proofread")

    fmts = [str(f).lower().lstrip(".") for f in cand.get("formats", [])]
    if pref_format != "any" and pref_format.lower() in fmts:
        score += 15
        reasons.append(f"format:{pref_format}")
    elif "srt" in fmts:
        score += 8
    elif "ass" in fmts:
        score += 6

    downloads = int(cand.get("downloads", 0) or 0)
    score += min(downloads // 20, 15)
    return score, reasons


def cmd_rank(args: argparse.Namespace) -> int:
    if args.candidates == "-":
        data = json.load(sys.stdin)
    else:
        data = json.loads(Path(args.candidates).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Candidates JSON must be a list of candidate objects")

    target_lang = normalize_lang(args.lang)
    release_tokens = [t.strip() for t in (args.release_tokens or "").split(",") if t.strip()]

    ranked = []
    for c in data:
        sc, reasons = score_candidate(c, args.target_episode, target_lang, release_tokens, args.format)
        item = dict(c)
        item["_score"] = sc
        item["_reasons"] = reasons
        ranked.append(item)
    ranked.sort(key=lambda x: -x["_score"])
    print(json.dumps(ranked, ensure_ascii=False, indent=2))
    return 0


# ---------------------------------------------------------------------------
# Subcommand: install
# ---------------------------------------------------------------------------
@dataclass
class ExtractedSub:
    src_path: Path
    source_input: str
    rel_name: str
    ext: str
    episode: Optional[str]
    filename_lang: Optional[str]
    content_lang: str
    final_lang: str
    encoding: str
    cue_count: int
    valid: bool
    text: str = field(repr=False)


def collect_input_files(inputs: Sequence[str]) -> List[Path]:
    files: List[Path] = []
    for raw in inputs:
        p = Path(raw).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"Input path not found: {p}")
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and not child.name.startswith("."):
                    if child.suffix.lower() in (ARCHIVE_EXTS | SUB_EXTS):
                        files.append(child)
        else:
            files.append(p)
    return files


def episode_compatible(ep_a: Optional[str], ep_b: Optional[str]) -> bool:
    if not ep_a or not ep_b:
        return False
    a, b = ep_a.upper(), ep_b.upper()
    if a == b:
        return True
    # Match E01 with S02E01 when season is omitted in subtitle filename
    if re.fullmatch(r"E\d+", a) and b.endswith(a):
        return True
    if re.fullmatch(r"E\d+", b) and a.endswith(b):
        return True
    return False


def cmd_install(args: argparse.Namespace) -> int:
    target_dir = Path(args.target_dir).expanduser()
    target_lang = normalize_lang(args.lang)
    pref_fmt = args.format.lower().lstrip(".")
    input_files = collect_input_files(args.inputs)

    if not input_files:
        print(json.dumps({"ok": False, "error": "No valid subtitle or archive input files found"}, ensure_ascii=False, indent=2))
        return 1

    # Scan target_dir for videos to support auto-renaming
    videos: List[Dict[str, Any]] = []
    if target_dir.exists():
        for p in sorted(target_dir.iterdir()):
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in VIDEO_EXTS:
                videos.append({
                    "path": p,
                    "stem": p.stem,
                    "episode": parse_episode_key(p.name),
                    "tokens": parse_release_tokens(p.name),
                })

    extracted: List[ExtractedSub] = []
    warnings: List[str] = []

    with tempfile.TemporaryDirectory(prefix="subtitle_dl_") as tmp_root:
        tmp_path = Path(tmp_root)
        for idx, inp in enumerate(input_files):
            ext = inp.suffix.lower()
            candidates_paths: List[Path] = []
            if ext in SUB_EXTS:
                candidates_paths.append(inp)
            elif ext in ARCHIVE_EXTS:
                sub_out = tmp_path / f"arc_{idx}_{inp.stem}"
                extract_archive(inp, sub_out)
                for root, dirs, fnames in os.walk(sub_out):
                    dirs[:] = [d for d in dirs if d != "__MACOSX" and not d.startswith(".")]
                    for fn in sorted(fnames):
                        if fn.startswith(".") or fn.startswith("._"):
                            continue
                        fp = Path(root) / fn
                        if fp.suffix.lower() in SUB_EXTS:
                            candidates_paths.append(fp)
            else:
                warnings.append(f"Skipped unsupported input: {inp.name}")
                continue

            for fp in candidates_paths:
                raw_bytes = fp.read_bytes()
                text, enc = decode_text(raw_bytes)
                cues, sample = extract_dialogue_sample(text, fp.suffix)
                flang = classify_filename_lang(fp.name)
                clang = classify_content_lang(sample)
                final_lang = flang or clang
                ep = parse_episode_key(fp.name) or parse_episode_key(inp.name)
                extracted.append(
                    ExtractedSub(
                        src_path=fp,
                        source_input=inp.name,
                        rel_name=fp.name,
                        ext=fp.suffix.lower(),
                        episode=ep,
                        filename_lang=flang,
                        content_lang=clang,
                        final_lang=final_lang,
                        encoding=enc,
                        cue_count=cues,
                        valid=(cues > 0),
                        text=text,
                    )
                )

    # Filter by validity, language, and format
    filtered: List[ExtractedSub] = []
    skipped_lang: List[Dict[str, Any]] = []
    for item in extracted:
        if not item.valid:
            warnings.append(f"Invalid/empty subtitle skipped: {item.rel_name} (cues={item.cue_count})")
            continue
        if pref_fmt != "any" and item.ext.lstrip(".") != pref_fmt:
            skipped_lang.append({"file": item.rel_name, "reason": f"format_mismatch:{item.ext}"})
            continue
        if not args.keep_all_langs and target_lang != "any":
            if item.final_lang != target_lang:
                skipped_lang.append({"file": item.rel_name, "reason": f"lang_mismatch:{item.final_lang}!= {target_lang}"})
                continue
        filtered.append(item)

    if not filtered:
        report = {
            "ok": False,
            "error": f"No valid subtitle matched requested lang={target_lang}, format={pref_fmt}",
            "total_extracted": len(extracted),
            "skipped": skipped_lang,
            "warnings": warnings,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    # Deduplicate per episode/group (prefer explicit filename lang tag, then .srt > .ass > .ssa > .vtt)
    fmt_rank = {".srt": 4, ".ass": 3, ".ssa": 2, ".vtt": 1}
    grouped: Dict[str, List[ExtractedSub]] = {}
    for item in filtered:
        key = item.episode if item.episode else item.source_input
        if args.keep_all_langs:
            key = f"{key}::{item.final_lang}"
        grouped.setdefault(key, []).append(item)

    selected: List[ExtractedSub] = []
    for _, items in grouped.items():
        items.sort(
            key=lambda x: (
                1 if x.filename_lang == target_lang else 0,
                fmt_rank.get(x.ext, 0),
                x.cue_count,
            ),
            reverse=True,
        )
        selected.append(items[0])

    if not args.dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    installed: List[Dict[str, Any]] = []
    for item in selected:
        matched_video = None
        if args.rename_mode in ("auto", "match-video") and videos:
            if item.episode:
                for v in videos:
                    if episode_compatible(item.episode, v["episode"]):
                        matched_video = v
                        break
            elif len(videos) == 1:
                matched_video = videos[0]

        lang_tag = LANG_FILE_SUFFIX.get(item.final_lang, "")
        if matched_video:
            suffix = f".{lang_tag}" if lang_tag else ""
            dest_name = f"{matched_video['stem']}{suffix}{item.ext}"
        else:
            dest_name = item.rel_name

        dest_path = target_dir / dest_name
        status = "dry_run" if args.dry_run else "installed"
        if dest_path.exists() and not args.overwrite:
            status = "skipped_exists"
        elif not args.dry_run:
            # Write clean UTF-8 (with BOM stripped, normalized LF/CRLF preserved cleanly as UTF-8)
            dest_path.write_text(item.text, encoding="utf-8")

        # Release mismatch note if video exists
        release_note = None
        if matched_video:
            vid_grp = parse_release_group(matched_video["path"].name)
            sub_grp = parse_release_group(item.rel_name)
            if vid_grp and sub_grp and vid_grp.lower() != sub_grp.lower():
                release_note = f"Release group differs (video={vid_grp}, subtitle={sub_grp}); minor sync delay adjustment may be needed."

        installed.append({
            "status": status,
            "episode": item.episode,
            "lang": item.final_lang,
            "source_file": item.rel_name,
            "source_archive": item.source_input,
            "dest_path": str(dest_path),
            "encoding_detected": item.encoding,
            "cue_count": item.cue_count,
            "valid": item.valid,
            "matched_video": matched_video["path"].name if matched_video else None,
            "release_note": release_note,
        })

    report = {
        "ok": True,
        "dry_run": args.dry_run,
        "target_dir": str(target_dir),
        "requested_lang": target_lang,
        "installed_count": sum(1 for x in installed if x["status"] in ("installed", "dry_run")),
        "installed": installed,
        "skipped_count": len(skipped_lang),
        "warnings": warnings,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Subtitle Downloader local helper CLI")
    sub = p.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Scan target_dir for videos and missing subtitles")
    p_scan.add_argument("--target-dir", required=True, help="Target movie/show directory")
    p_scan.add_argument("--lang", default="zh-Hans", help="Target subtitle language")
    p_scan.set_defaults(func=cmd_scan)

    p_rank = sub.add_parser("rank", help="Rank normalized subtitle candidates JSON")
    p_rank.add_argument("--candidates", required=True, help="Path to JSON list or '-' for stdin")
    p_rank.add_argument("--target-episode", default=None, help="Target episode key e.g. S02E01")
    p_rank.add_argument("--lang", default="zh-Hans", help="Target subtitle language")
    p_rank.add_argument("--release-tokens", default="", help="Comma-separated preferred release tokens")
    p_rank.add_argument("--format", default="any", help="Preferred format: any|srt|ass")
    p_rank.set_defaults(func=cmd_rank)

    p_inst = sub.add_parser("install", help="Extract, filter, validate, and install subtitles")
    p_inst.add_argument("--inputs", nargs="+", required=True, help="Downloaded subtitle files, archives, or directories")
    p_inst.add_argument("--target-dir", required=True, help="Destination directory")
    p_inst.add_argument("--lang", default="zh-Hans", help="Target subtitle language")
    p_inst.add_argument("--format", default="any", help="Preferred subtitle format: any|srt|ass")
    p_inst.add_argument("--rename-mode", choices=("auto", "match-video", "keep"), default="auto")
    p_inst.add_argument("--overwrite", action="store_true", help="Overwrite existing subtitle files")
    p_inst.add_argument("--keep-all-langs", action="store_true", help="Keep all languages instead of filtering")
    p_inst.add_argument("--dry-run", action="store_true", help="Simulate install without writing files")
    p_inst.set_defaults(func=cmd_install)

    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
