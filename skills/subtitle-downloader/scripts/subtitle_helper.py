#!/usr/bin/env python3
"""
subtitle_helper.py (v1.1.0) — Platform-agnostic local CLI helper for subtitle-downloader plugin.

Subcommands:
  scan     Inspect target directory videos & existing subtitles, output missing targets JSON.
  rank     Score and rank normalized subtitle candidates from any provider (single-ep & season packs).
  install  Extract archives (incl. CP936 ZIP, nested archives, zip-slip guard), filter by language,
           validate & normalize UTF-8 LF, and auto-rename into target_dir.

Zero external dependencies (Python 3.9+ stdlib + optional host unrar/unar/7z/bsdtar for .rar/.7z).
"""

from __future__ import annotations

import argparse
import gzip
import inspect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

VIDEO_EXTS = {".mp4", ".mkv", ".avi", ".mov", ".ts", ".m4v", ".webm", ".flv", ".rmvb", ".wmv"}
SUB_EXTS = {".srt", ".ass", ".ssa", ".vtt"}
ARCHIVE_EXTS = {".rar", ".zip", ".7z", ".tar", ".gz", ".tgz", ".bz2", ".xz"}

# Exact normalized lookup (checked before token/regex matching)
EXACT_LANG_ALIASES: Dict[str, str] = {
    "zh-hans": "zh-Hans",
    "zh_hans": "zh-Hans",
    "zh-cn": "zh-Hans",
    "zh_cn": "zh-Hans",
    "chs": "zh-Hans",
    "sc": "zh-Hans",
    "gb": "zh-Hans",
    "hans": "zh-Hans",
    "简体": "zh-Hans",
    "簡體": "zh-Hans",
    "简体中文": "zh-Hans",
    "簡體中文": "zh-Hans",
    "简中": "zh-Hans",
    "簡中": "zh-Hans",
    "中文": "zh-Hans",
    "zh": "zh-Hans",
    "zh-hant": "zh-Hant",
    "zh_hant": "zh-Hant",
    "zh-tw": "zh-Hant",
    "zh_tw": "zh-Hant",
    "zh-hk": "zh-Hant",
    "zh_hk": "zh-Hant",
    "cht": "zh-Hant",
    "tc": "zh-Hant",
    "big5": "zh-Hant",
    "hant": "zh-Hant",
    "hk": "zh-Hant",
    "tw": "zh-Hant",
    "繁体": "zh-Hant",
    "繁體": "zh-Hant",
    "繁体中文": "zh-Hant",
    "繁體中文": "zh-Hant",
    "繁中": "zh-Hant",
    "bilingual": "bilingual",
    "bilingual-hans": "bilingual-hans",
    "bilingual_hans": "bilingual-hans",
    "bilingual-hant": "bilingual-hant",
    "bilingual_hant": "bilingual-hant",
    "双语": "bilingual",
    "雙語": "bilingual",
    "双字": "bilingual",
    "雙字": "bilingual",
    "中英": "bilingual",
    "中英双语": "bilingual",
    "中英雙語": "bilingual",
    "中韩": "bilingual",
    "中韩双语": "bilingual",
    "中韓": "bilingual",
    "中日": "bilingual",
    "简英": "bilingual-hans",
    "簡英": "bilingual-hans",
    "简英双语": "bilingual-hans",
    "簡英雙語": "bilingual-hans",
    "chs&eng": "bilingual-hans",
    "chs+eng": "bilingual-hans",
    "sc&en": "bilingual-hans",
    "繁英": "bilingual-hant",
    "繁英双语": "bilingual-hant",
    "繁英雙語": "bilingual-hant",
    "繁體雙語": "bilingual-hant",
    "cht&eng": "bilingual-hant",
    "cht+eng": "bilingual-hant",
    "tc&en": "bilingual-hant",
    "en": "en",
    "en-us": "en",
    "en_us": "en",
    "en-gb": "en",
    "en_gb": "en",
    "eng": "en",
    "english": "en",
    "英文": "en",
    "英语": "en",
    "英語": "en",
    "ko": "ko",
    "kor": "ko",
    "kr": "ko",
    "korean": "ko",
    "韩文": "ko",
    "韩语": "ko",
    "韓文": "ko",
    "韓語": "ko",
    "ja": "ja",
    "jp": "ja",
    "jpn": "ja",
    "japanese": "ja",
    "日文": "ja",
    "日语": "ja",
    "日語": "ja",
    "any": "any",
    "all": "any",
}

LANG_FILE_SUFFIX: Dict[str, str] = {
    "zh-Hans": "chs",
    "zh-Hant": "cht",
    "bilingual": "bilingual",
    "bilingual-hans": "bilingual",
    "bilingual-hant": "bilingual",
    "en": "eng",
    "ko": "kor",
    "ja": "jpn",
}

# Strictly disjoint, unambiguous high-frequency Simplified vs Traditional character sets.
# Ambiguous chars like 只 (只有), 里 (公里), 干 (干戈) are intentionally EXCLUDED.
_SIMP_RAW = (
    "这个们为说对时会发过来没还从经现实让点电话车门问关头开听觉应该样边进给难离证视屏号体么谁"
    "国学长东义乐书买乱争产亲亿仅仆仪价众优伙伟传伤伦伪伫余佣佩侣侦侧侨侩俩俭债倾假偏停健偶"
    "偷偿储儿兑党兰兴养兽内冈册写军农冠冬冯冰冲决况冷净凄准凉凌减凑凛几凤凭凯击凿划刘则刚创"
    "删判别利刮制刷券刹刺刻剂剃削剐剑剔剖剥剧剩剪副割劝办功务劣动助努励劲劳势勋匀匆汇匮区医"
    "华协单卖卢卫却卷厂厅历厉压厌厕厘厚厢厦厨厩县参双变叙叠叶叹叽吁吊吓吕君吝吞吟无爱风见当"
    "远脑线终观认请谢钱错龙飞马鸟鱼鸡鸭麦黄黑齐齿龄龙龟战枪炮铁银铜铝锅钟针铃铅镜长门闭问闰"
    "闲间闷闸闹闻闽阀阁阅阉阎阐阔队阳阴阵阶阻阿际陆陈险随隐隶难雇雏雕虽霜雾露静响页顶项顺须"
    "顽顾顿颁颂预颅领颇颈颊颐频颗题额颜颠颤风飘飙飞食饥饭饮饰饱饲饶饺饼饵养饿馁馆馈馏马驭驯"
    "驰驱驳驴驶驷驸驹驻驼驾驿骂骄骆骇验骏骑骗骚骤骨体高鬓闹郁鬼魅魔鱼鲁鲜鲤鲸鳄鸟鸡鸣鸥鸦鸭"
    "鹅鸽鸿鹊鹏鹤鹰鹿麦麻黄齐齿龄龙龟选递途通速造逢连迟迹追退送适逃逆逊逍透逗逛逝逞逮远违遗遥遭遮迁迈"
)
_TRAD_RAW = (
    "這個們為說對時會發過來沒還從經現實讓點電話車門問關頭開聽覺應該樣邊進給難離證視頻號體麼誰"
    "國學長東義樂書買亂爭產親億僅僕儀價眾優夥偉傳傷倫偽佇餘傭佩侶偵側僑儈倆儉債傾假偏停健偶"
    "偷償儲兒兌黨蘭興養獸內岡冊寫軍農冠冬馮冰衝決況冷淨淒準涼凌減湊凜幾鳳憑凱擊鑿劃劉則剛創"
    "刪判別利刮製刷券剎刺刻劑剃削剮劍剔剖剝劇剩剪副割勸辦功務劣動助努勵勁勞勢勳勻匆匯匱區醫"
    "華協單賣盧衛卻捲廠廳歷厲壓厭廁釐厚廂廈廚廄縣參雙變敘疊葉嘆嘰籲弔嚇呂君吝吞吟無愛風見當"
    "遠腦線終觀認請謝錢錯龍飛馬鳥魚雞鴨麥黃黑齊齒齡龍龜戰槍砲鐵銀銅鋁鍋鐘針鈴鉛鏡長門閉問閏"
    "閒間悶閘鬧聞閩閥閣閱閹閻闡闊隊陽陰陣階阻阿際陸陳險隨隱隸難僱雛雕雖霜霧露靜響頁頂項順須"
    "頑顧頓頒頌預顱領頗頸頰頤頻顆題額顏顛顫風飄飆飛食飢飯飲飾飽飼饒餃餅餌養餓餒館饋餾馬馭馴"
    "馳驅駁驢駛駟駙駒駐駝駕驛罵驕駱駭驗駿騎騙騷驟骨體高鬢鬧鬱鬼魅魔魚魯鮮鯉鯨鱷鳥雞鳴鷗鴉鴨"
    "鵝鴿鴻鵲鵬鶴鷹鹿麥麻黃齊齒齡龍龜選遞途通速造逢連遲跡追退送適逃逆遜逍透逗逛逝逞逮遠違遺遙遭遮遷邁"
)
_SIMP_SET = set(_SIMP_RAW)
_TRAD_SET = set(_TRAD_RAW)
_AMBIGUOUS_HANZI = {"只", "里", "干", "后", "发", "面", "台", "表", "松", "系", "复", "准", "冲", "别", "制"}
_SIMP_ONLY = (_SIMP_SET - _TRAD_SET) - _AMBIGUOUS_HANZI
_TRAD_ONLY = (_TRAD_SET - _SIMP_SET) - _AMBIGUOUS_HANZI

_NON_GROUP_SUFFIXES = {
    "dl", "rip", "ray", "hd", "10bit", "8bit", "ddp", "ddp5", "ddp2", "aac", "ac3", "dts",
    "h264", "h265", "x264", "x265", "hevc", "avc", "av1", "hdr", "hdr10", "dv", "sdr",
    "chs", "cht", "eng", "en", "kor", "ko", "jpn", "ja", "hk", "tw", "sc", "tc", "gb",
    "big5", "zh", "chi", "bilingual", "proper", "repack", "web", "bluray", "bdrip", "hdtv",
    "1080p", "2160p", "720p", "480p", "4k",
}

_CN_NUM_MAP = {
    "零": 0, "〇": 0, "一": 1, "二": 2, "两": 2, "兩": 2, "三": 3, "四": 4,
    "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
}

_NON_DIALOGUE_ASS_STYLES = (
    "op", "ed", "staff", "credit", "logo", "title", "sign", "note", "karaoke", "romaji", "lyric", "screen"
)


def _cn_to_int(s: str) -> Optional[int]:
    s = s.strip()
    if s.isdigit():
        return int(s)
    if s in _CN_NUM_MAP:
        return _CN_NUM_MAP[s]
    if "十" in s:
        parts = s.split("十", 1)
        tens = 1 if parts[0] == "" else _CN_NUM_MAP.get(parts[0])
        ones = 0 if parts[1] == "" else _CN_NUM_MAP.get(parts[1])
        if tens is not None and ones is not None:
            return tens * 10 + ones
    return None


def normalize_lang(raw: str) -> str:
    """Normalize arbitrary language labels into canonical codes without substring collisions."""
    if not raw:
        return "unknown"
    key = raw.strip().lower()
    if key in EXACT_LANG_ALIASES:
        return EXACT_LANG_ALIASES[key]

    # 1. Explicit English locales first (prevent en-GB matching 'gb')
    if re.search(r"(?:^|[^a-z])en[-_](?:gb|us|au|ca)(?:[^a-z]|$)", key):
        return "en"

    # 2. Detect script/language components cleanly via word/token boundaries
    has_bilingual_word = bool(re.search(r"双语|雙語|双字|雙字|bilingual|中英|简英|簡英|繁英|中韩|中韓|中日", key))
    has_trad = bool(
        re.search(r"繁体|繁體|繁中|繁字|港版|台版|粵語|粤语", key)
        or re.search(r"(?:^|[^a-z])(?:zh[-_](?:hant|tw|hk)|cht|big5|hant|hk|tw)(?:[^a-z]|$)", key)
    )
    has_simp = bool(
        re.search(r"简体|簡體|简中|簡中|简字", key)
        or re.search(r"(?:^|[^a-z])(?:zh[-_](?:hans|cn)|chs|hans)(?:[^a-z]|$)", key)
    )
    has_zh_generic = has_trad or has_simp or bool(
        re.search(r"中文", key) or re.search(r"(?:^|[^a-z])zh(?:[^a-z]|$)", key)
    )
    has_en = bool(
        re.search(r"英文|英语|英語", key)
        or re.search(r"(?:^|[^a-z])(?:eng|en|english)(?:[^a-z]|$)", key)
    )
    has_ko = bool(
        re.search(r"韩文|韩语|韓文|韓語", key)
        or re.search(r"(?:^|[^a-z])(?:kor|ko|kr|korean)(?:[^a-z]|$)", key)
    )
    has_ja = bool(
        re.search(r"日文|日语|日語", key)
        or re.search(r"(?:^|[^a-z])(?:jpn|ja|jp|japanese)(?:[^a-z]|$)", key)
    )

    # Bilingual takes highest priority (e.g. "简体/英文", "中文字幕(双语)", "繁體雙語")
    if has_bilingual_word or (has_zh_generic and (has_en or has_ko or has_ja)):
        if has_trad and not has_simp:
            return "bilingual-hant"
        if has_simp and not has_trad:
            return "bilingual-hans"
        return "bilingual"

    if has_trad and not has_simp:
        return "zh-Hant"
    if has_simp:
        return "zh-Hans"
    if has_zh_generic:
        return "zh-Hans"
    if has_en:
        return "en"
    if has_ko:
        return "ko"
    if has_ja:
        return "ja"

    return raw.strip()


def lang_matches(item_lang: str, target_lang: str, allow_bilingual_fallback: bool = False) -> bool:
    """Check whether a detected subtitle language satisfies the requested target_lang."""
    if target_lang == "any":
        return True
    if item_lang == target_lang:
        return True
    if target_lang == "bilingual" and item_lang in ("bilingual", "bilingual-hans", "bilingual-hant"):
        return True
    if allow_bilingual_fallback:
        if target_lang == "zh-Hans" and item_lang in ("bilingual-hans", "bilingual"):
            return True
        if target_lang == "zh-Hant" and item_lang == "bilingual-hant":
            return True
    return False


def parse_season_num(text: str) -> Optional[int]:
    """Extract season number from filename, directory name, or archive name."""
    m = re.search(r"(?<![a-zA-Z0-9])S(\d{1,2})(?![0-9])", text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    m = re.search(r"(?<![a-zA-Z0-9])Season[.\-_ ]*(\d{1,2})(?![0-9])", text, re.IGNORECASE)
    if m:
        return int(m.group(1))
    m = re.search(r"第\s*([0-9一二两兩三四五六七八九十]{1,3})\s*季", text)
    if m:
        return _cn_to_int(m.group(1))
    return None


def is_season_pack_name(text: str) -> bool:
    """Detect whether a filename/archive name represents a multi-episode or full-season pack."""
    if re.search(r"S\d{1,2}E\d{1,3}\s*[-~至到]\s*E?\d{1,3}", text, re.IGNORECASE):
        return True
    if re.search(r"全\s*\d{1,3}\s*集|合集|全季|Complete|Season[.\-_ ]*\d{1,2}(?!.*Episode)", text, re.IGNORECASE):
        return True
    if re.search(r"(?<![a-zA-Z0-9])S\d{1,2}(?![.\-_ ]*E(?:P)?\d)", text, re.IGNORECASE) and not parse_episode_key(text):
        return True
    return False


def parse_episode_key(name: str, fallback_season: Optional[int] = None, allow_bare_num: bool = False) -> Optional[str]:
    """Extract canonical episode key like S03E01 or E01 from a filename or release string."""
    # Pattern 1: S03E01 / S03.EP01 / S03_E01 / S03 E01 / S03E01E02 / S03E01-E02
    m = re.search(r"(?<![a-zA-Z0-9])S(\d{1,2})[.\-_ ]*EP?(\d{1,3})(?![0-9])", name, re.IGNORECASE)
    if m:
        return f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}"

    # Pattern 2: Season 3 Episode 1 / Season.3.Ep.01
    m = re.search(
        r"(?<![a-zA-Z0-9])Season[.\-_ ]*(\d{1,2})[.\-_ ]*(?:Episode|Ep)[.\-_ ]*(\d{1,3})(?![0-9])",
        name,
        re.IGNORECASE,
    )
    if m:
        return f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}"

    # Pattern 3: 第三季第01集 / 第3季第1话
    m = re.search(r"第\s*([0-9一二两兩三四五六七八九十]{1,3})\s*季\s*第?\s*(\d{1,3})\s*[集话話期]", name)
    if m:
        s_num = _cn_to_int(m.group(1))
        if s_num is not None:
            return f"S{s_num:02d}E{int(m.group(2)):02d}"

    # Pattern 4: 2x01
    m = re.search(r"(?<![a-zA-Z0-9])(\d{1,2})x(\d{1,3})(?![0-9])", name, re.IGNORECASE)
    if m:
        return f"S{int(m.group(1)):02d}E{int(m.group(2)):02d}"

    # Pattern 5: EP01 / E01
    m = re.search(r"(?<![a-zA-Z0-9])EP?(\d{1,3})(?![0-9])", name, re.IGNORECASE)
    if m:
        ep_num = int(m.group(1))
        if fallback_season is not None:
            return f"S{fallback_season:02d}E{ep_num:02d}"
        return f"E{ep_num:02d}"

    # Pattern 6: 第01集 / 第1话
    m = re.search(r"第\s*(\d{1,3})\s*[集话話期]", name)
    if m:
        ep_num = int(m.group(1))
        season = parse_season_num(name) or fallback_season
        if season is not None:
            return f"S{season:02d}E{ep_num:02d}"
        return f"E{ep_num:02d}"

    # Pattern 7: Bare episode number inside a season folder/pack (e.g. "01.srt", "02.chs.ass", "10.srt")
    if allow_bare_num:
        stem = Path(name).stem
        m = re.match(r"^(\d{1,2})(?:$|[.\-_ \[\(])", stem)
        if m:
            ep_num = int(m.group(1))
            if 1 <= ep_num <= 99:
                if fallback_season is not None:
                    return f"S{fallback_season:02d}E{ep_num:02d}"
                return f"E{ep_num:02d}"

    return None


def parse_episode_from_path(rel_path: Path, archive_name: str = "") -> Optional[str]:
    """Parse episode from inner subtitle path without letting season-pack archive names overwrite inner episodes."""
    # Check season hint from parent directories first, then archive name
    parent_str = "/".join(rel_path.parts[:-1])
    season_hint = parse_season_num(parent_str) or parse_season_num(archive_name)
    in_season_context = (season_hint is not None) or is_season_pack_name(archive_name)

    ep = parse_episode_key(rel_path.name, fallback_season=season_hint, allow_bare_num=in_season_context)
    if ep:
        return ep

    # Only fall back to archive_name's episode if archive_name is a single-episode archive (NOT a pack)
    if archive_name and not is_season_pack_name(archive_name):
        return parse_episode_key(archive_name, fallback_season=season_hint)
    return None


def expand_episode_filter(raw: Optional[str]) -> Set[str]:
    """Expand --episodes filter like 'S03E01,S03E02' or 'S03E01-E05' into canonical uppercase keys."""
    if not raw:
        return set()
    out: Set[str] = set()
    for part in raw.split(","):
        tok = part.strip().upper()
        if not tok:
            continue
        m = re.fullmatch(r"S(\d{1,2})E(\d{1,3})\s*-\s*(?:S\d{1,2})?E?(\d{1,3})", tok)
        if m:
            s, start, end = int(m.group(1)), int(m.group(2)), int(m.group(3))
            for e in range(min(start, end), max(start, end) + 1):
                out.add(f"S{s:02d}E{e:02d}")
            continue
        m = re.fullmatch(r"E(\d{1,3})\s*-\s*E?(\d{1,3})", tok)
        if m:
            start, end = int(m.group(1)), int(m.group(2))
            for e in range(min(start, end), max(start, end) + 1):
                out.add(f"E{e:02d}")
            continue
        ep = parse_episode_key(tok)
        out.add(ep if ep else tok)
    return out


def parse_release_group(name: str) -> Optional[str]:
    """Extract trailing release group token after '-' while rejecting codecs/sources/lang suffixes."""
    stem = Path(name).stem
    # Strip trailing language tags including composite bilingual & Chinese tags
    lang_tail_re = (
        r"(?:\.(?:chs&eng|cht&eng|eng&chs|eng&cht|sc&en|tc&en|chs|cht|sc|tc|eng|en|"
        r"en[-_]us|en[-_]gb|kor|ko|jpn|ja|hk|tw|gb|big5|bilingual|zh-hans|zh-hant|"
        r"zh-cn|zh-tw|zh|chi|简体|繁体|簡體|繁體|双语|雙語|中英))+$"
    )
    stem = re.sub(lang_tail_re, "", stem, flags=re.IGNORECASE)
    m_grp = re.search(r"-([A-Za-z0-9_]{2,24})$", stem)
    if m_grp:
        grp = m_grp.group(1)
        if grp.lower() not in _NON_GROUP_SUFFIXES:
            return grp
    return None


def parse_release_tokens(name: str) -> List[str]:
    """Extract informative release tokens (resolution, source, codec, HDR, group), underscore-safe."""
    tokens: List[str] = []
    seen_low: Set[str] = set()
    stem = Path(name).stem

    def _add(val: str) -> None:
        if val.lower() not in seen_low:
            seen_low.add(val.lower())
            tokens.append(val)

    # Check multi-part tokens first (WEB-DL, Blu-Ray, H.265, H.264)
    for pat in (
        r"(?<![a-zA-Z0-9])(WEB[-.]?DL|Blu[-.]?Ray|H\.?265|H\.?264)(?![a-zA-Z0-9])",
    ):
        for m in re.finditer(pat, stem, re.IGNORECASE):
            _add(m.group(1))

    # Split on standard delimiters including underscores
    parts = [p for p in re.split(r"[.\s_\-\[\]\(\)]+", stem) if p]
    known_single = {
        "2160p", "4k", "1080p", "720p", "480p",
        "webrip", "bluray", "bdrip", "hdtv", "remux", "hdrip",
        "hmax", "hbo", "max", "tving", "nf", "netflix", "dsnp", "amzn", "atvp", "viu", "iqiyi", "baha",
        "x265", "hevc", "x264", "av1", "hdr", "hdr10", "dv", "proper", "repack",
    }
    for p in parts:
        if p.lower() in known_single:
            _add(p)

    grp = parse_release_group(name)
    if grp:
        _add(grp)
    return tokens


def classify_filename_lang(filename: str) -> Optional[str]:
    """Classify subtitle language from filename tags, avoiding en-GB and TeleCine TC collisions."""
    low = filename.lower()

    # 1. Bilingual patterns (most specific first)
    bilingual_hans_pats = [
        r"简英|簡英",
        r"简体[&._\-+/ ]+英[文语語]?|簡體[&._\-+/ ]+英[文语語]?",
        r"简[&._\-+/ ]+英",
        r"(?:^|[.\-_ \[\(])(?:chs|sc|zh[-_]?cn|zh[-_]?hans|hans)[&._\-+/ ]+(?:eng|en(?:[-_](?:us|gb|au|ca))?|kor|kr|jpn|jp)(?:[.\-_ \]\)]|$)",
        r"(?:^|[.\-_ \[\(])(?:eng|en(?:[-_](?:us|gb|au|ca))?|kor|kr|jpn|jp)[&._\-+/ ]+(?:chs|sc|zh[-_]?cn|zh[-_]?hans|hans)(?:[.\-_ \]\)]|$)",
    ]
    bilingual_hant_pats = [
        r"繁英",
        r"繁体[&._\-+/ ]+英[文语語]?|繁體[&._\-+/ ]+英[文语語]?",
        r"繁[&._\-+/ ]+英",
        r"繁體雙語|繁体双语",
        r"(?:^|[.\-_ \[\(])(?:cht|tc|zh[-_]?tw|zh[-_]?hk|zh[-_]?hant|hant)[&._\-+/ ]+(?:eng|en(?:[-_](?:us|gb|au|ca))?|kor|kr|jpn|jp)(?:[.\-_ \]\)]|$)",
        r"(?:^|[.\-_ \[\(])(?:eng|en(?:[-_](?:us|gb|au|ca))?|kor|kr|jpn|jp)[&._\-+/ ]+(?:cht|tc|zh[-_]?tw|zh[-_]?hk|zh[-_]?hant|hant)(?:[.\-_ \]\)]|$)",
    ]
    bilingual_generic_pats = [
        r"双语|雙語|双字|雙字|中英|中韩|中韓|中日|bilingual",
        r"(?:^|[.\-_ \[\(])chs[&._\-+/ ]+cht[&._\-+/ ]+(?:eng|en)(?:[.\-_ \]\)]|$)",
        r"(?:^|[.\-_ \[\(])cht[&._\-+/ ]+chs[&._\-+/ ]+(?:eng|en)(?:[.\-_ \]\)]|$)",
    ]

    is_bi_hans = any(re.search(p, low) for p in bilingual_hans_pats)
    is_bi_hant = any(re.search(p, low) for p in bilingual_hant_pats)
    is_bi_gen = any(re.search(p, low) for p in bilingual_generic_pats)

    if is_bi_gen or (is_bi_hans and is_bi_hant):
        # Refine generic bilingual only if exclusively simp or trad hint is present
        has_simp_hint = bool(re.search(r"简体|簡體|简中|簡中|(?:^|[.\-_ \[\(])(?:chs|zh[-_]hans|hans)(?:[.\-_ \]\)]|$)", low))
        has_trad_hint = bool(re.search(r"繁体|繁體|繁中|(?:^|[.\-_ \[\(])(?:cht|zh[-_]hant|hant)(?:[.\-_ \]\)]|$)", low))
        if has_simp_hint and not has_trad_hint:
            return "bilingual-hans"
        if has_trad_hint and not has_simp_hint:
            return "bilingual-hant"
        return "bilingual"
    if is_bi_hans and not is_bi_hant:
        return "bilingual-hans"
    if is_bi_hant and not is_bi_hans:
        return "bilingual-hant"

    # 2. Mask explicit English locale tags BEFORE Chinese short codes (fixes en-GB -> zh-Hans while keeping zh-Hans.en-US bilingual)
    en_locale_re = r"(?:^|[.\-_ \[\(])en[-_](?:gb|us|au|ca)(?:[.\-_ \]\)]|$)"
    has_en_locale = bool(re.search(en_locale_re, low))
    low_no_en_locale = re.sub(r"en[-_](?:gb|us|au|ca)", "enlocale", low)

    # 3. Traditional vs Simplified Chinese
    # Guard 'tc' against TeleCine (1080p.TC / 720p.TC / HDTC) by requiring trailing tag before ext
    stem_low = Path(low_no_en_locale).stem
    has_tc_lang = bool(re.search(r"(?:^|[.\-_ \[\(])tc$", stem_low)) and not bool(
        re.search(r"(?:1080p|720p|2160p|480p|hd)[.\-_ ]tc$", stem_low)
    )
    trad_patterns = [
        r"(?:^|[.\-_ \[\(])(?:cht|big5|hant|zh[-_]hant|zh[-_]tw|zh[-_]hk|hk|tw)(?:[.\-_ \]\)]|$)",
        r"繁体|繁體|繁中|繁字|港版|台版|粵語|粤语",
    ]
    simp_patterns = [
        r"(?:^|[.\-_ \[\(])(?:chs|sc|gb|hans|zh[-_]hans|zh[-_]cn|cn)(?:[.\-_ \]\)]|$)",
        r"简体|簡體|简中|簡中|简字",
    ]
    is_trad = has_tc_lang or any(re.search(p, low_no_en_locale) for p in trad_patterns)
    is_simp = any(re.search(p, low_no_en_locale) for p in simp_patterns)
    has_en_tag = has_en_locale or bool(re.search(r"(?:^|[.\-_ \[\(])(?:eng|en)(?:[.\-_ \]\)]|$)|英文|英语|英語", low))

    if (is_simp or is_trad) and has_en_tag:
        if is_simp and not is_trad:
            return "bilingual-hans"
        if is_trad and not is_simp:
            return "bilingual-hant"
        return "bilingual"

    if is_simp and not is_trad:
        return "zh-Hans"
    if is_trad and not is_simp:
        return "zh-Hant"
    if is_simp and is_trad:
        return "zh-Hans"

    # Generic .zh / .chi tag -> return None so content classifier determines zh-Hans vs zh-Hant vs bilingual
    if re.search(r"(?:^|[.\-_ \[\(])(?:zh|chi)(?:[.\-_ \]\)]|$)", low):
        return None

    # 4. Single non-Chinese languages
    if has_en_tag:
        return "en"
    if re.search(r"(?:^|[.\-_ \[\(])(?:kor|ko|kr)(?:[.\-_ \]\)]|$)|韩文|韩语|韓文|韓語", low):
        return "ko"
    if re.search(r"(?:^|[.\-_ \[\(])(?:jpn|ja|jp)(?:[.\-_ \]\)]|$)|日文|日语|日語", low):
        return "ja"
    return None


def _score_cjk_decoding(text: str, prefer_trad: bool) -> float:
    """Score decoded CJK text quality to distinguish GB18030 vs Big5 vs Western CP1252."""
    if not text:
        return -1e9
    sample = text[:8000]
    n = len(sample)
    good = 0
    bad = 0
    script_hits = 0
    hanzi_count = 0
    for ch in sample:
        code = ord(ch)
        if ch in "\n\r\t" or 0x20 <= code <= 0x7E:
            good += 1
        elif 0x4E00 <= code <= 0x9FFF:
            hanzi_count += 1
            good += 2
            if prefer_trad and ch in _TRAD_ONLY:
                script_hits += 4
            elif not prefer_trad and ch in _SIMP_ONLY:
                script_hits += 4
        elif 0x3000 <= code <= 0x303F or 0xFF00 <= code <= 0xFFEF:
            good += 1
        elif code == 0xFFFD or 0xE000 <= code <= 0xF8FF or code < 0x20:
            bad += 6
        elif 0x3400 <= code <= 0x4DBF or code > 0xFFFF:
            # Rare CJK Extension chars are a classic mojibake signature when Big5 is read as GB18030
            bad += 3
        else:
            bad += 1
    # Penalize isolated single Hanzi glued to ASCII words (classic CP1252 curly apostrophe mojibake like "It抯")
    isolated_glued = len(
        re.findall(r"(?:[A-Za-z][\u4e00-\u9fff](?![\u4e00-\u9fff])|(?<![\u4e00-\u9fff])[\u4e00-\u9fff][A-Za-z])", sample)
    )
    hanzi_runs = len(re.findall(r"[\u4e00-\u9fff]{2,}", sample))
    if isolated_glued > 0 and hanzi_runs == 0:
        bad += isolated_glued * 12
    elif isolated_glued > hanzi_runs * 2:
        bad += isolated_glued * 4
    if hanzi_count > 0 and hanzi_runs == 0 and script_hits == 0:
        bad += hanzi_count * 4
    return (good + script_hits - bad * 2) / max(n, 1)


_CP1252_COMMON_PUNCT = set("‘’“”–—…•€£¥©®™°±·«»¿¡")


def _score_cp1252_decoding(text: str) -> float:
    """Score decoded CP1252 Western text; heavily penalizes consecutive non-ASCII mojibake runs from CJK bytes."""
    if not text:
        return -1e9
    sample = text[:8000]
    n = len(sample)
    good = 0
    bad = 0
    for ch in sample:
        code = ord(ch)
        if ch in "\n\r\t" or 0x20 <= code <= 0x7E:
            good += 1
        elif ch in _CP1252_COMMON_PUNCT or (0xC0 <= code <= 0xFF and code not in (0xD7, 0xF7)):
            good += 1
        elif code < 0x20 or code == 0xFFFD:
            bad += 6
        else:
            bad += 2
    # Genuine CJK bytes decoded as CP1252 create runs of 2+ consecutive non-ASCII chars (e.g. "ÄãºÃÊÀ½ç")
    non_ascii_runs = re.findall(r"[^\x00-\x7f]{2,}", sample)
    for run in non_ascii_runs:
        bad += len(run) * 5
    return (good - bad * 2) / max(n, 1)


def decode_text(raw: bytes) -> Tuple[str, str]:
    """Safely decode subtitle bytes into (LF-normalized text, detected_encoding)."""
    # 1. Check 4-byte UTF-32 BOMs BEFORE 2-byte UTF-16 BOMs
    if raw.startswith((b"\xff\xfe\x00\x00", b"\x00\x00\xfe\xff")):
        try:
            return raw.decode("utf-32").replace("\r\n", "\n").replace("\r", "\n"), "utf-32"
        except UnicodeDecodeError:
            pass
    if raw.startswith(b"\xef\xbb\xbf"):
        try:
            return raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n"), "utf-8-sig"
        except UnicodeDecodeError:
            pass
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16").replace("\r\n", "\n").replace("\r", "\n"), "utf-16"
        except UnicodeDecodeError:
            pass

    # 2. Strict UTF-8
    try:
        return raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n"), "utf-8"
    except UnicodeDecodeError:
        pass

    # 3. Compare Big5, GB18030, and Western CP1252 via quality scoring
    # (prevents GB18030 silently mangling Big5 OR CP1252 curly apostrophes like "It's")
    candidates: List[Tuple[float, str, str]] = []
    for enc, prefer_trad in (("big5", True), ("gb18030", False)):
        try:
            decoded = raw.decode(enc)
            sc = _score_cjk_decoding(decoded, prefer_trad=prefer_trad)
            candidates.append((sc, enc, decoded))
        except UnicodeDecodeError:
            continue
    try:
        decoded_cp = raw.decode("cp1252")
        sc_cp = _score_cp1252_decoding(decoded_cp)
        candidates.append((sc_cp, "cp1252", decoded_cp))
    except UnicodeDecodeError:
        pass

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        _, best_enc, best_text = candidates[0]
        return best_text.replace("\r\n", "\n").replace("\r", "\n"), best_enc

    return raw.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n"), "utf-8-lossy"


def _even_sample(lines: List[str], max_lines: int = 360) -> str:
    """Sample lines evenly from beginning, middle, and end to avoid OP/ED skew."""
    n = len(lines)
    if n <= max_lines:
        return "\n".join(lines)
    third = max_lines // 3
    mid_start = max((n - third) // 2, third)
    end_start = max(n - third, mid_start + third)
    sampled = lines[:third] + lines[mid_start : mid_start + third] + lines[end_start:]
    return "\n".join(sampled)


def extract_dialogue_sample(text: str, ext: str) -> Tuple[int, str]:
    """Validate subtitle structure and return (cue_count, evenly_sampled_dialogue_text)."""
    ext = ext.lower()
    lines = text.splitlines()

    if ext in (".srt", ".vtt"):
        cues = 0
        dialogue_parts: List[str] = []
        # Support both HH:MM:SS.mmm and WebVTT short MM:SS.mmm
        time_re = re.compile(
            r"(?:\d{1,2}:)?\d{2}:\d{2}[,.]\d{3}\s*-->\s*(?:\d{1,2}:)?\d{2}:\d{2}[,.]\d{3}"
        )
        in_cue = False
        for ln in lines:
            s = ln.strip()
            if time_re.search(s):
                cues += 1
                in_cue = True
            elif not s:
                in_cue = False
            elif in_cue:
                cleaned = re.sub(r"<[^>]+>", "", s)
                cleaned = re.sub(r"\{[^}]+\}", "", cleaned).strip()
                if cleaned:
                    dialogue_parts.append(cleaned)
        return cues, _even_sample(dialogue_parts)

    if ext in (".ass", ".ssa"):
        cues = 0
        dialogue_main: List[str] = []
        dialogue_all: List[str] = []
        in_events = False
        style_idx = 3
        text_idx = 9
        for ln in lines:
            stripped = ln.lstrip()
            low_stripped = stripped.lower()
            if low_stripped.startswith("["):
                in_events = low_stripped.startswith("[events]")
                continue
            if in_events and low_stripped.startswith("format:"):
                cols = [c.strip().lower() for c in stripped.split(":", 1)[1].split(",")]
                if "style" in cols:
                    style_idx = cols.index("style")
                if "text" in cols:
                    text_idx = cols.index("text")
                continue
            if not stripped.startswith("Dialogue:"):
                continue
            parts = stripped.split(",", text_idx)
            if len(parts) <= text_idx:
                continue
            raw_text = parts[text_idx]
            # Skip ASS vector drawing cues ({\p1}..{\p9}), without false-matching {\fsp2} font spacing
            if re.search(r"\{[^}]*\\p[1-9]\d*(?=[\\}])", raw_text):
                continue
            cues += 1
            style = parts[style_idx].strip().lower() if style_idx < len(parts) else ""
            cleaned = re.sub(r"\{[^}]*\}", "", raw_text)
            cleaned = cleaned.replace("\\N", " ").replace("\\n", " ").replace("\\h", " ").strip()
            if not cleaned:
                continue
            dialogue_all.append(cleaned)
            if not any(tok in style for tok in _NON_DIALOGUE_ASS_STYLES):
                dialogue_main.append(cleaned)
        chosen = dialogue_main if len(dialogue_main) >= 5 else dialogue_all
        return cues, _even_sample(chosen)

    return 0, ""


def classify_content_lang(sample: str) -> str:
    """Classify subtitle language from dialogue sample, distinguishing bilingual-hans/hant and pure Japanese accurately."""
    if not sample:
        return "unknown"

    hanzi = sum(1 for ch in sample if "\u4e00" <= ch <= "\u9fff")
    hangul = sum(1 for ch in sample if "\uac00" <= ch <= "\ud7a3")
    kana = sum(1 for ch in sample if "\u3040" <= ch <= "\u30ff")
    latin = sum(1 for ch in sample if ("A" <= ch <= "Z" or "a" <= ch <= "z"))
    total = max(hanzi + hangul + kana + latin, 1)

    simp_hits = sum(1 for ch in sample if ch in _SIMP_ONLY)
    trad_hits = sum(1 for ch in sample if ch in _TRAD_ONLY)
    is_trad = trad_hits > simp_hits * 1.5 and trad_hits >= 5

    # Per-line co-occurrence for accurate EN-ZH & JA-ZH bilingual detection
    lines = [ln for ln in sample.splitlines() if ln.strip()]
    lines_with_hanzi = 0
    lines_with_latin = 0
    lines_with_kana = 0
    lines_with_hanzi_no_kana = 0
    bilingual_lines = 0
    for ln in lines:
        has_h = any("\u4e00" <= ch <= "\u9fff" for ch in ln)
        has_l = sum(1 for ch in ln if ("A" <= ch <= "Z" or "a" <= ch <= "z")) >= 3
        has_k = any("\u3040" <= ch <= "\u30ff" for ch in ln)
        if has_h:
            lines_with_hanzi += 1
            if not has_k:
                lines_with_hanzi_no_kana += 1
        if has_l:
            lines_with_latin += 1
        if has_k:
            lines_with_kana += 1
        if has_h and has_l:
            bilingual_lines += 1

    hanzi_ratio = hanzi / total
    latin_ratio = latin / total
    kana_ratio = kana / total
    hangul_ratio = hangul / total

    # Pure Japanese naturally mixes 30-45% Kanji + 55-70% Kana on the same lines;
    # only classify as ZH-JA bilingual when substantial pure-Chinese (Hanzi without Kana) lines exist.
    if kana_ratio >= 0.12:
        has_distinct_zh_lines = (
            hanzi >= 20
            and hanzi_ratio >= 0.08
            and lines_with_hanzi_no_kana >= 4
            and (lines_with_hanzi_no_kana / max(lines_with_hanzi, 1)) >= 0.25
        )
        if has_distinct_zh_lines and lines_with_kana >= 4:
            return "bilingual-hant" if is_trad else "bilingual-hans"
        return "ja"

    # Bilingual check (Western dramas often have ~15%-23% Hanzi + ~75%-85% Latin; KO-ZH has Hangul + Hanzi)
    if hanzi >= 20 and hanzi_ratio >= 0.08:
        is_en_zh_bilingual = (
            latin >= 50
            and latin_ratio >= 0.25
            and (bilingual_lines >= 3 or (lines_with_hanzi >= 4 and lines_with_latin >= 4))
        )
        is_ko_zh_bilingual = hangul_ratio >= 0.15
        if is_en_zh_bilingual or is_ko_zh_bilingual:
            return "bilingual-hant" if is_trad else "bilingual-hans"

    if hangul_ratio >= 0.25:
        return "ko"
    if hanzi_ratio >= 0.20:
        return "zh-Hant" if is_trad else "zh-Hans"
    if latin_ratio >= 0.50:
        return "en"
    return "unknown"


def resolve_final_lang(flang: Optional[str], clang: str) -> str:
    """Content-first cross-verification between filename tag and dialogue content."""
    if clang in ("bilingual-hans", "bilingual-hant"):
        # Genuine bilingual dialogue overrides weak/incomplete filename tags like .zh.ass / .chs.ass
        return clang
    if clang == "en" and flang in ("zh-Hans", "zh-Hant", "bilingual", "bilingual-hans", "bilingual-hant"):
        # Zero/negligible Hanzi English file mislabeled in filename
        return "en"
    if clang in ("zh-Hans", "zh-Hant"):
        # If filename explicitly claimed bilingual-hans/hant but content is monolingual Chinese, trust content
        return clang
    if clang != "unknown":
        return clang
    return flang or "unknown"


def detect_extractors() -> Dict[str, Optional[str]]:
    return {tool: shutil.which(tool) for tool in ("unrar", "unar", "7z", "bsdtar", "unzip")}


def _check_not_html_error(archive_path: Path) -> None:
    """Reject HTML/text error pages disguised as subtitle archives."""
    with archive_path.open("rb") as fh:
        head = fh.read(512).lstrip().lower()
    if head.startswith((b"<!doctype", b"<html", b"<head", b"<?xml")):
        raise RuntimeError(f"Input appears to be an HTML/XML error page, not a valid archive: {archive_path.name}")


def _safe_dest(out_dir: Path, member_name: str) -> Path:
    """Prevent zip-slip / path traversal when extracting archive entries."""
    # Normalize Windows backslashes in archive paths
    norm = member_name.replace("\\", "/").lstrip("/")
    dest = (out_dir / norm).resolve()
    root = out_dir.resolve()
    if dest != root and not str(dest).startswith(str(root) + os.sep):
        raise RuntimeError(f"Unsafe archive entry path (path traversal blocked): {member_name}")
    return dest


def _decode_zip_filename(info: zipfile.ZipInfo) -> str:
    """Decode non-UTF8 Windows CP936/GBK or Big5 ZIP filenames cleanly."""
    name = info.filename
    if info.flag_bits & 0x800:
        return name
    try:
        raw = name.encode("cp437")
    except UnicodeEncodeError:
        return name
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    cands: List[Tuple[float, str]] = []
    for enc, prefer_trad in (("big5", True), ("gb18030", False)):
        try:
            decoded = raw.decode(enc)
            cands.append((_score_cjk_decoding(decoded, prefer_trad=prefer_trad), decoded))
        except UnicodeDecodeError:
            continue
    if cands:
        cands.sort(key=lambda x: x[0], reverse=True)
        return cands[0][1]
    return name


def _detect_archive_kind(archive_path: Path) -> str:
    """Sniff archive format by magic bytes first, falling back to file extension."""
    try:
        with archive_path.open("rb") as fh:
            magic = fh.read(16)
    except OSError:
        magic = b""
    if magic.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08")):
        return "zip"
    if magic.startswith(b"Rar!\x1a\x07"):
        return "rar"
    if magic.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if magic.startswith(b"\x1f\x8b"):
        return "tar" if tarfile.is_tarfile(archive_path) else "gz"

    ext = archive_path.suffix.lower()
    if ext == ".zip":
        return "zip"
    if ext in (".tar", ".tgz", ".gz", ".bz2", ".xz") and tarfile.is_tarfile(archive_path):
        return "tar"
    if ext == ".gz":
        return "gz"
    if ext == ".rar":
        return "rar"
    if ext == ".7z":
        return "7z"
    return ext.lstrip(".")


def _is_safe_extracted_file(fp: Path, out_dir: Path) -> bool:
    """Verify an extracted file is not a symlink and resolves strictly inside out_dir."""
    if fp.is_symlink():
        return False
    try:
        resolved = fp.resolve()
        root = out_dir.resolve()
        return resolved == root or str(resolved).startswith(str(root) + os.sep)
    except OSError:
        return False


def _run_external_extractors(kind: str, archive_path: Path, out_dir: Path, timeout_sec: int = 60) -> None:
    """Try available external extractors in priority order with non-interactive flags and timeout."""
    extractors = detect_extractors()
    cmds: List[List[str]] = []
    if kind == "rar":
        if extractors["unrar"]:
            cmds.append([extractors["unrar"], "x", "-o+", "-idq", "-p-", str(archive_path), str(out_dir) + os.sep])
        if extractors["unar"]:
            cmds.append([extractors["unar"], "-f", "-q", "-p", "", "-o", str(out_dir), str(archive_path)])
        if extractors["7z"]:
            cmds.append([extractors["7z"], "x", "-y", "-p-", f"-o{out_dir}", str(archive_path)])
        if extractors["bsdtar"]:
            cmds.append([extractors["bsdtar"], "-xf", str(archive_path), "-C", str(out_dir)])
    elif kind == "7z":
        if extractors["7z"]:
            cmds.append([extractors["7z"], "x", "-y", "-p-", f"-o{out_dir}", str(archive_path)])
        if extractors["unar"]:
            cmds.append([extractors["unar"], "-f", "-q", "-p", "", "-o", str(out_dir), str(archive_path)])
        if extractors["bsdtar"]:
            cmds.append([extractors["bsdtar"], "-xf", str(archive_path), "-C", str(out_dir)])

    if not cmds:
        hint = "install unrar or unar" if kind == "rar" else "install p7zip or unar"
        raise RuntimeError(f"No extractor available for .{kind} file: {archive_path.name} ({hint})")

    failures: List[str] = []
    for cmd in cmds:
        tool_name = Path(cmd[0]).name
        try:
            proc = subprocess.run(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                timeout=timeout_sec,
            )
        except subprocess.TimeoutExpired:
            failures.append(f"{tool_name}: timed out after {timeout_sec}s")
            continue
        if proc.returncode == 0:
            return
        err = (proc.stderr or proc.stdout or "").strip()[:240]
        failures.append(f"{tool_name}: {err or f'exit {proc.returncode}'}")
    raise RuntimeError(f"Failed to extract {archive_path.name} ({'; '.join(failures)})")


def extract_archive(
    archive_path: Path,
    out_dir: Path,
    depth: int = 0,
    max_depth: int = 2,
    nested_errors: Optional[List[str]] = None,
) -> None:
    """Extract a single archive (with magic-byte sniffing, CP936/Big5 ZIP, symlink/zip-slip guard, and nested isolation)."""
    _check_not_html_error(archive_path)
    kind = _detect_archive_kind(archive_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    if kind == "zip":
        with zipfile.ZipFile(archive_path, "r") as zf:
            for info in zf.infolist():
                decoded_name = _decode_zip_filename(info)
                dest = _safe_dest(out_dir, decoded_name)
                if info.is_dir() or decoded_name.endswith("/"):
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info, "r") as src, dest.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
    elif kind == "tar":
        with tarfile.open(archive_path, "r:*") as tf:
            safe_members = []
            for m in tf.getmembers():
                if m.issym() or m.islnk() or not (m.isfile() or m.isdir()):
                    raise RuntimeError(f"Unsafe tar member type blocked (symlink/special file): {m.name}")
                _safe_dest(out_dir, m.name)
                safe_members.append(m)
            extract_kwargs: Dict[str, Any] = {}
            if "filter" in inspect.signature(tf.extractall).parameters:
                extract_kwargs["filter"] = "data"
            tf.extractall(out_dir, members=safe_members, **extract_kwargs)
    elif kind == "gz":
        # Standalone gzipped subtitle (e.g. episode.srt.gz)
        out_name = archive_path.stem or "subtitle.srt"
        dest = _safe_dest(out_dir, out_name)
        with gzip.open(archive_path, "rb") as src, dest.open("wb") as dst:
            shutil.copyfileobj(src, dst)
    elif kind in ("rar", "7z"):
        _run_external_extractors(kind, archive_path, out_dir)
    else:
        raise RuntimeError(f"Unsupported archive format: {archive_path}")

    # Recursively unpack nested archives up to max_depth (isolating per-nested failures)
    if depth < max_depth:
        nested: List[Path] = []
        for root, dirs, fnames in os.walk(out_dir):
            dirs[:] = [d for d in dirs if d != "__MACOSX" and not d.startswith(".")]
            for fn in sorted(fnames):
                if fn.startswith(".") or fn.startswith("._"):
                    continue
                fp = Path(root) / fn
                if not _is_safe_extracted_file(fp, out_dir):
                    continue
                if fp.suffix.lower() in ARCHIVE_EXTS:
                    nested.append(fp)
        for idx, npath in enumerate(nested):
            nested_out = npath.parent / f"_nested_{idx}_{npath.stem}"
            try:
                extract_archive(npath, nested_out, depth=depth + 1, max_depth=max_depth, nested_errors=nested_errors)
            except Exception as exc:
                if nested_errors is not None:
                    nested_errors.append(f"Nested archive extraction failed ({npath.name}): {exc}")
                else:
                    raise


def _iter_files(root: Path, recursive: bool) -> Iterable[Path]:
    if not recursive:
        for p in sorted(root.iterdir()):
            if p.is_file() and not p.name.startswith("."):
                yield p
        return
    for dirpath, dirs, fnames in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d != "__MACOSX")
        for fn in sorted(fnames):
            if not fn.startswith("."):
                yield Path(dirpath) / fn


def _stem_matches_video(sub_name: str, video_stem: str) -> bool:
    """Strict stem match: exact stem or '<video_stem>.<tag>.<ext>' (never 'Movie 2.srt' for 'Movie.mp4')."""
    sub_stem = Path(sub_name).stem
    return sub_stem == video_stem or sub_stem.startswith(video_stem + ".")


def _dir_season_hint(target_dir: Path) -> Optional[int]:
    """Infer season number from target_dir or its immediate parent directory name."""
    return parse_season_num(target_dir.name) or parse_season_num(target_dir.parent.name)


def _merge_tokens(*token_lists: Sequence[str]) -> List[str]:
    """Merge multiple release token lists while preserving order and deduplicating case-insensitively."""
    out: List[str] = []
    seen: Set[str] = set()
    for tlist in token_lists:
        for t in tlist:
            low = t.lower()
            if low not in seen:
                seen.add(low)
                out.append(t)
    return out


# ---------------------------------------------------------------------------
# Subcommand: scan
# ---------------------------------------------------------------------------
def cmd_scan(args: argparse.Namespace) -> int:
    target_dir = Path(args.target_dir).expanduser()
    target_lang = normalize_lang(args.lang)
    recursive = bool(getattr(args, "recursive", False))
    allow_bi_fb = bool(getattr(args, "allow_bilingual_fallback", False))
    dir_season = _dir_season_hint(target_dir)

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
    for p in _iter_files(target_dir, recursive=recursive):
        ext = p.suffix.lower()
        if ext in VIDEO_EXTS:
            videos.append(p)
        elif ext in SUB_EXTS:
            subs.append(p)

    sub_entries = []
    for s in subs:
        rel_p = s.relative_to(target_dir)
        ep = parse_episode_from_path(rel_p, archive_name=f"S{dir_season:02d}" if dir_season is not None else "")
        size = s.stat().st_size
        flang = classify_filename_lang(s.name)
        cues = 0
        clang = "unknown"
        if size > 0:
            try:
                text, _ = decode_text(s.read_bytes())
                cues, sample = extract_dialogue_sample(text, s.suffix)
                clang = classify_content_lang(sample)
            except OSError:
                pass
        final_lang = resolve_final_lang(flang, clang) if cues > 0 else (flang or "unknown")
        sub_entries.append({
            "filename": str(rel_p),
            "episode": ep,
            "filename_lang": flang,
            "content_lang": clang,
            "detected_lang": final_lang,
            "cue_count": cues,
            "valid": cues > 0,
            "size_bytes": size,
        })
    result["existing_subtitles"] = sub_entries

    token_counts: Dict[str, int] = {}
    for v in videos:
        rel_v = v.relative_to(target_dir)
        ep = parse_episode_from_path(rel_v, archive_name=f"S{dir_season:02d}" if dir_season is not None else "")
        tokens = parse_release_tokens(v.name)
        for t in tokens:
            token_counts[t] = token_counts.get(t, 0) + 1

        matched_subs = []
        for s in sub_entries:
            if not s["valid"]:
                continue
            same_stem = _stem_matches_video(Path(s["filename"]).name, v.stem)
            same_ep = ep is not None and episode_compatible(ep, s["episode"])
            if same_stem or same_ep:
                if lang_matches(s["detected_lang"], target_lang, allow_bilingual_fallback=allow_bi_fb):
                    matched_subs.append(s["filename"])

        has_sub = len(matched_subs) > 0
        result["videos"].append({
            "filename": str(rel_v),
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
def parse_download_count(raw: Any) -> int:
    """Safely parse download counts like 120, '11,821', '1.2k', '3.5万'."""
    if raw is None or raw == "":
        return 0
    if isinstance(raw, (int, float)):
        return max(int(raw), 0)
    s = str(raw).strip().lower().replace(",", "").replace(" ", "")
    m = re.match(r"^(\d+(?:\.\d+)?)(k|w|万|m)?", s)
    if not m:
        return 0
    val = float(m.group(1))
    unit = m.group(2)
    if unit == "k":
        val *= 1_000
    elif unit in ("w", "万"):
        val *= 10_000
    elif unit == "m":
        val *= 1_000_000
    return max(int(val), 0)


def _extract_seasons_from_text(text: str) -> Tuple[Set[int], bool]:
    """Extract mentioned season numbers and whether text indicates a multi-season complete collection."""
    seasons: Set[int] = set()
    is_multi = False
    for m in re.finditer(r"(?<![a-zA-Z0-9])S(\d{1,2})\s*[-~至到]\s*S?(\d{1,2})(?![0-9])", text, re.IGNORECASE):
        a, b = int(m.group(1)), int(m.group(2))
        if b > a and b - a <= 30:
            seasons.update(range(a, b + 1))
            is_multi = True
    if re.search(r"全\s*\d{1,2}\s*季|全系列|Complete\s+Series", text, re.IGNORECASE):
        is_multi = True
    for m in re.finditer(r"(?<![a-zA-Z0-9])S(\d{1,2})(?![0-9])", text, re.IGNORECASE):
        seasons.add(int(m.group(1)))
    for m in re.finditer(r"(?<![a-zA-Z0-9])Season[.\-_ ]*(\d{1,2})(?![0-9])", text, re.IGNORECASE):
        seasons.add(int(m.group(1)))
    for m in re.finditer(r"第\s*([0-9一二两兩三四五六七八九十]{1,3})\s*季", text):
        sn = _cn_to_int(m.group(1))
        if sn is not None:
            seasons.add(sn)
    return seasons, is_multi


def _release_token_matches(token: str, rel_str: str) -> bool:
    """Boundary-safe release token matching with Blu-Ray/WEB-DL/H.265 normalization."""
    tok_low = token.lower().strip()
    if not tok_low:
        return False
    if re.search(r"(?<![a-z0-9])" + re.escape(tok_low) + r"(?![a-z0-9])", rel_str):
        return True
    # Normalize punctuation variants like Blu-Ray <-> BluRay, WEB-DL <-> WEBDL, H.265 <-> H265
    tok_compact = re.sub(r"[-._]", "", tok_low)
    if tok_compact != tok_low or tok_compact in ("bluray", "webdl", "h265", "h264"):
        rel_compact = re.sub(r"(blu)[-._](ray)|(web)[-._](dl)|(h)[-._](26[45])", r"\1\2\3\4\5\6", rel_str)
        if re.search(r"(?<![a-z0-9])" + re.escape(tok_compact) + r"(?![a-z0-9])", rel_compact):
            return True
    return False


def score_candidate(
    cand: Dict[str, Any],
    target_episode: Optional[str],
    missing_episodes: Sequence[str],
    target_count: int,
    target_lang: str,
    release_tokens: Sequence[str],
    pref_format: str,
) -> Tuple[int, List[str]]:
    score = 0
    reasons: List[str] = []

    title_rel = f"{cand.get('title', '')} {cand.get('release', '')}"
    eps = [str(e).upper() for e in cand.get("episodes", []) if str(e).strip()]
    is_pack = bool(cand.get("is_season_pack")) or is_season_pack_name(title_rel)
    need_many = (len(missing_episodes) >= 3) or (target_count >= 3)

    # Detect explicit season mismatch (prevents S02 pack from outranking S03 pack)
    target_seasons: Set[int] = set()
    for me in list(missing_episodes) + ([target_episode] if target_episode else []):
        m_ts = re.match(r"^S(\d{1,2})E\d+$", str(me).upper())
        if m_ts:
            target_seasons.add(int(m_ts.group(1)))
    cand_seasons, cand_is_multi = _extract_seasons_from_text(title_rel)
    for ce in eps:
        m_cs = re.match(r"^S(\d{1,2})E\d+$", ce)
        if m_cs:
            cand_seasons.add(int(m_cs.group(1)))
    season_mismatch = (
        bool(target_seasons)
        and bool(cand_seasons)
        and not (target_seasons & cand_seasons)
        and not cand_is_multi
    )

    if season_mismatch:
        score -= 120
        cs_str = ",".join(f"S{s:02d}" for s in sorted(cand_seasons))
        ts_str = ",".join(f"S{s:02d}" for s in sorted(target_seasons))
        reasons.append(f"season_mismatch:{cs_str}!={ts_str}")
    elif missing_episodes:
        covered = sum(1 for me in missing_episodes if any(episode_compatible(me, ce) for ce in eps))
        if is_pack and need_many:
            score += 120
            reasons.append("season_pack_priority")
        elif covered > 0:
            score += min(60 + 10 * covered, 110)
            reasons.append(f"covers:{covered}/{len(missing_episodes)}")
        elif is_pack:
            score += 90
            reasons.append("season_pack")
        else:
            score -= 40
    elif target_episode:
        te = target_episode.upper()
        if any(te == e for e in eps):
            score += 100
            reasons.append(f"exact_episode:{te}")
        elif is_pack:
            score += 110 if need_many else 80
            reasons.append("season_pack")
        elif any(episode_compatible(te, e) for e in eps):
            score += 70
            reasons.append("compatible_episode_match")
        else:
            score -= 50
    elif is_pack and need_many:
        score += 120
        reasons.append("season_pack_priority")

    langs = [normalize_lang(str(l)) for l in cand.get("languages", [])]
    if target_lang == "any":
        score += 20
    elif any(lang_matches(l, target_lang, allow_bilingual_fallback=False) for l in langs):
        score += 60
        reasons.append(f"lang:{target_lang}")
        if target_lang == "bilingual" and "bilingual-hans" in langs:
            score += 10
            reasons.append("prefer:bilingual-hans")
    elif any(lang_matches(l, target_lang, allow_bilingual_fallback=True) for l in langs):
        score += 35
        reasons.append("lang:bilingual_fallback")
    else:
        score -= 40

    rel_str = title_rel.lower()
    matched_tokens = [t for t in release_tokens if _release_token_matches(t, rel_str)]
    if matched_tokens:
        score += 15 * len(matched_tokens)
        reasons.append("release_tokens:" + ",".join(matched_tokens))

    source_type = f"{cand.get('source_type', '')} {cand.get('group', '')}".lower()
    if any(k in source_type for k in ("official", "官方", "精校", "衣柜", "人人", "弯弯", "深影", "破烂熊", "subpig")):
        score += 25
        reasons.append("official_or_trusted_group")

    fmts = [str(f).lower().lstrip(".") for f in cand.get("formats", [])]
    if pref_format != "any" and pref_format.lower() in fmts:
        score += 18
        reasons.append(f"format:{pref_format}")
    elif "srt" in fmts:
        score += 8
    elif "ass" in fmts:
        score += 6

    downloads = parse_download_count(cand.get("downloads", 0))
    if downloads > 0:
        dl_pts = min(int(math.log10(downloads + 1) * 8), 35)
        score += dl_pts
        reasons.append(f"downloads:{downloads}")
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
    missing_eps = sorted(expand_episode_filter(getattr(args, "missing_episodes", None)))
    target_count = int(getattr(args, "target_count", 0) or 0)

    ranked = []
    for c in data:
        sc, reasons = score_candidate(
            c,
            args.target_episode,
            missing_eps,
            target_count,
            target_lang,
            release_tokens,
            args.format,
        )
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
    tokens: List[str] = field(default_factory=list)
    text: str = field(default="", repr=False)


def collect_input_files(inputs: Sequence[str]) -> Tuple[List[Path], List[str]]:
    files: List[Path] = []
    errors: List[str] = []
    for raw in inputs:
        p = Path(raw).expanduser()
        if not p.exists():
            errors.append(f"Input path not found: {p}")
            continue
        if p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and not child.name.startswith("."):
                    if child.suffix.lower() in (ARCHIVE_EXTS | SUB_EXTS):
                        files.append(child)
        else:
            files.append(p)
    return files, errors


def episode_compatible(ep_a: Optional[str], ep_b: Optional[str]) -> bool:
    if not ep_a or not ep_b:
        return False
    a, b = ep_a.upper(), ep_b.upper()
    if a == b:
        return True
    # Match E01 with S02E01 (exact E-suffix, NOT S03E11 matching "1")
    if re.fullmatch(r"E\d+", a) and re.fullmatch(r"S\d+" + re.escape(a), b):
        return True
    if re.fullmatch(r"E\d+", b) and re.fullmatch(r"S\d+" + re.escape(b), a):
        return True
    return False


def _token_overlap(tokens_a: Sequence[str], tokens_b: Sequence[str]) -> int:
    sa = {t.lower() for t in tokens_a}
    sb = {t.lower() for t in tokens_b}
    return len(sa & sb)


def cmd_install(args: argparse.Namespace) -> int:
    target_dir = Path(args.target_dir).expanduser()
    target_lang = normalize_lang(args.lang)
    pref_fmt = args.format.lower().lstrip(".")
    allow_bi_fb = bool(getattr(args, "allow_bilingual_fallback", False))
    only_matched = bool(getattr(args, "only_matched", False))
    lang_suffix_override = (getattr(args, "lang_suffix", None) or "").strip().lstrip(".")
    release_hint = (getattr(args, "release_hint", None) or "").strip()
    hint_tokens = parse_release_tokens(release_hint) if release_hint else []
    min_cues = int(getattr(args, "min_cues", 20) or 0)
    episode_filter = expand_episode_filter(getattr(args, "episodes", None))

    input_files, errors = collect_input_files(args.inputs)
    if not input_files:
        print(
            json.dumps(
                {"ok": False, "error": "No valid subtitle or archive input files found", "errors": errors},
                ensure_ascii=False,
                indent=2,
            )
        )
        return 1

    # Scan target_dir for videos to support auto-renaming & token affinity
    dir_season = _dir_season_hint(target_dir)
    dir_season_tag = f"S{dir_season:02d}" if dir_season is not None else ""
    videos: List[Dict[str, Any]] = []
    if target_dir.exists():
        for p in sorted(target_dir.iterdir()):
            if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in VIDEO_EXTS:
                videos.append({
                    "path": p,
                    "stem": p.stem,
                    "episode": parse_episode_from_path(Path(p.name), archive_name=dir_season_tag),
                    "tokens": parse_release_tokens(p.name),
                })

    extracted: List[ExtractedSub] = []
    warnings: List[str] = []

    with tempfile.TemporaryDirectory(prefix="subtitle_dl_") as tmp_root:
        tmp_path = Path(tmp_root)
        for idx, inp in enumerate(input_files):
            ext = inp.suffix.lower()
            candidates_paths: List[Tuple[Path, Path]] = []  # (abs_path, rel_path_for_ep)
            if ext in SUB_EXTS:
                candidates_paths.append((inp, Path(inp.name)))
            elif ext in ARCHIVE_EXTS:
                sub_out = tmp_path / f"arc_{idx}_{inp.stem}"
                try:
                    extract_archive(inp, sub_out, nested_errors=errors)
                except Exception as exc:
                    errors.append(f"Archive extraction failed ({inp.name}): {exc}")
                    continue
                for root, dirs, fnames in os.walk(sub_out):
                    dirs[:] = sorted(d for d in dirs if d != "__MACOSX" and not d.startswith("."))
                    for fn in sorted(fnames):
                        if fn.startswith(".") or fn.startswith("._"):
                            continue
                        fp = Path(root) / fn
                        if not _is_safe_extracted_file(fp, sub_out):
                            warnings.append(f"Skipped unsafe symlink/path outside archive root: {fn}")
                            continue
                        if fp.suffix.lower() in SUB_EXTS:
                            candidates_paths.append((fp, fp.relative_to(sub_out)))
            else:
                warnings.append(f"Skipped unsupported input: {inp.name}")
                continue

            for fp, rel_p in candidates_paths:
                try:
                    raw_bytes = fp.read_bytes()
                except OSError as exc:
                    errors.append(f"Read failed ({fp.name}): {exc}")
                    continue
                text, enc = decode_text(raw_bytes)
                cues, sample = extract_dialogue_sample(text, fp.suffix)
                flang = classify_filename_lang(fp.name)
                clang = classify_content_lang(sample)
                final_lang = resolve_final_lang(flang, clang)
                ep = parse_episode_from_path(rel_p, archive_name=inp.name)
                sub_tokens = _merge_tokens(parse_release_tokens(fp.name), parse_release_tokens(inp.name))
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
                        tokens=sub_tokens,
                        text=text,
                    )
                )

    # Filter by validity, episode filter, format, and language
    filtered: List[ExtractedSub] = []
    skipped_items: List[Dict[str, Any]] = []
    for item in extracted:
        if not item.valid:
            warnings.append(f"Invalid/empty subtitle skipped: {item.rel_name} (cues={item.cue_count})")
            continue
        if episode_filter:
            if not item.episode or not any(episode_compatible(item.episode, ef) for ef in episode_filter):
                skipped_items.append({"file": item.rel_name, "reason": f"episode_filtered:{item.episode}"})
                continue
        if pref_fmt != "any" and item.ext.lstrip(".") != pref_fmt:
            skipped_items.append({"file": item.rel_name, "reason": f"format_mismatch:{item.ext}"})
            continue
        if not args.keep_all_langs and target_lang != "any":
            if not lang_matches(item.final_lang, target_lang, allow_bilingual_fallback=allow_bi_fb):
                skipped_items.append(
                    {"file": item.rel_name, "reason": f"lang_mismatch:{item.final_lang}!={target_lang}"}
                )
                continue
        if min_cues > 0 and item.cue_count < min_cues:
            warnings.append(
                f"Low cue count ({item.cue_count} < {min_cues}) in {item.rel_name}; verify it is not a teaser/trailer."
            )
        filtered.append(item)

    if not filtered:
        report = {
            "ok": False,
            "error": f"No valid subtitle matched requested lang={target_lang}, format={pref_fmt}",
            "total_extracted": len(extracted),
            "skipped": skipped_items,
            "warnings": warnings,
            "errors": errors,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    # Match each candidate to a local video BEFORE dedup so E01 and S03E01 share the exact same bucket
    def _find_video(ep_key: Optional[str]) -> Optional[Dict[str, Any]]:
        if args.rename_mode not in ("auto", "match-video") or not videos:
            return None
        if ep_key:
            for v in videos:
                if episode_compatible(ep_key, v["episode"]):
                    return v
        elif len(videos) == 1:
            return videos[0]
        return None

    fmt_rank = {".srt": 4, ".ass": 3, ".ssa": 2, ".vtt": 1}
    grouped: Dict[str, List[Tuple[ExtractedSub, Optional[Dict[str, Any]]]]] = {}
    for item in filtered:
        mv = _find_video(item.episode)
        if only_matched and mv is None:
            skipped_items.append({"file": item.rel_name, "reason": "unmatched_video"})
            continue
        if mv is not None:
            key = f"video::{mv['stem']}"
        elif item.episode:
            key = f"ep::{item.episode}"
        else:
            key = f"file::{item.rel_name}"
        if args.keep_all_langs:
            key = f"{key}::{item.final_lang}"
        grouped.setdefault(key, []).append((item, mv))

    if not grouped:
        report = {
            "ok": False,
            "error": "No subtitles matched local videos under --only-matched",
            "total_extracted": len(extracted),
            "skipped": skipped_items,
            "warnings": warnings,
            "errors": errors,
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 1

    selected: List[Tuple[ExtractedSub, Optional[Dict[str, Any]]]] = []
    for _, pairs in grouped.items():
        def _rank_pair(pair: Tuple[ExtractedSub, Optional[Dict[str, Any]]]) -> Tuple[int, int, int, int, int, int]:
            sub, mv = pair
            exact_lang = 1 if sub.final_lang == target_lang else 0
            # When requesting generic bilingual, prefer Simplified bilingual over Traditional bilingual
            pref_bi_hans = 1 if (target_lang == "bilingual" and sub.final_lang == "bilingual-hans") else 0
            vid_affinity = _token_overlap(sub.tokens, mv["tokens"]) if mv else 0
            hint_affinity = _token_overlap(sub.tokens, hint_tokens) if hint_tokens else 0
            fmt_score = fmt_rank.get(sub.ext, 0)
            return (exact_lang, pref_bi_hans, vid_affinity + hint_affinity, fmt_score, sub.cue_count, 1 if sub.filename_lang else 0)

        pairs.sort(key=_rank_pair, reverse=True)
        selected.append(pairs[0])

    if not args.dry_run:
        target_dir.mkdir(parents=True, exist_ok=True)

    installed: List[Dict[str, Any]] = []
    matched_video_names: Set[str] = set()
    used_dest_names: Set[str] = set()
    for item, matched_video in selected:
        if matched_video:
            matched_video_names.add(matched_video["path"].name)

        lang_tag = lang_suffix_override or LANG_FILE_SUFFIX.get(item.final_lang, "")
        if matched_video:
            suffix = f".{lang_tag}" if lang_tag else ""
            dest_name = f"{matched_video['stem']}{suffix}{item.ext}"
        else:
            dest_name = item.rel_name
            if dest_name.lower() in used_dest_names:
                base_stem = Path(dest_name).stem
                ep_prefix = f"{item.episode}_" if item.episode else ""
                candidate_name = f"{ep_prefix}{base_stem}{item.ext}"
                dup_idx = 2
                while candidate_name.lower() in used_dest_names:
                    candidate_name = f"{ep_prefix}{base_stem}_{dup_idx}{item.ext}"
                    dup_idx += 1
                dest_name = candidate_name
        used_dest_names.add(dest_name.lower())

        dest_path = target_dir / dest_name
        status = "dry_run" if args.dry_run else "installed"
        if dest_path.exists() and not args.overwrite:
            status = "skipped_exists"
        elif not args.dry_run:
            # Always write clean UTF-8 (no BOM) with normalized LF newlines
            dest_path.write_text(item.text, encoding="utf-8", newline="\n")

        # Structured release_note (even when local video has generic filename with no release tokens)
        release_note = None
        if matched_video:
            vid_grp = parse_release_group(matched_video["path"].name)
            sub_grp = parse_release_group(item.rel_name) or parse_release_group(item.source_input)
            sub_rel_desc = release_hint or (".".join(item.tokens) if item.tokens else (sub_grp or item.source_input))
            if not matched_video["tokens"]:
                release_note = (
                    f"local_video_release_unknown; subtitle_release={sub_rel_desc}; "
                    "verify sync timing if slight offset occurs."
                )
            elif vid_grp and sub_grp and vid_grp.lower() != sub_grp.lower():
                release_note = (
                    f"Release group differs (video={vid_grp}, subtitle={sub_grp}); "
                    "minor sync delay adjustment may be needed."
                )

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

    still_missing_videos = [
        v["path"].name for v in videos if v["path"].name not in matched_video_names
    ]

    report = {
        "ok": True,
        "dry_run": args.dry_run,
        "target_dir": str(target_dir),
        "requested_lang": target_lang,
        "installed_count": sum(1 for x in installed if x["status"] in ("installed", "dry_run")),
        "skipped_exists_count": sum(1 for x in installed if x["status"] == "skipped_exists"),
        "coverage": {
            "matched_videos": len(matched_video_names),
            "total_videos": len(videos),
        },
        "still_missing_videos": still_missing_videos,
        "installed": installed,
        "skipped_count": len(skipped_items),
        "warnings": warnings,
        "errors": errors,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Subtitle Downloader local helper CLI (v1.1.0)")
    sub = p.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Scan target_dir for videos and missing subtitles")
    p_scan.add_argument("--target-dir", required=True, help="Target movie/show directory")
    p_scan.add_argument("--lang", default="zh-Hans", help="Target subtitle language")
    p_scan.add_argument("--recursive", action="store_true", help="Scan subdirectories recursively")
    p_scan.add_argument(
        "--allow-bilingual-fallback",
        action="store_true",
        help="Treat bilingual-hans/hant as satisfying zh-Hans/zh-Hant",
    )
    p_scan.set_defaults(func=cmd_scan)

    p_rank = sub.add_parser("rank", help="Rank normalized subtitle candidates JSON")
    p_rank.add_argument("--candidates", required=True, help="Path to JSON list or '-' for stdin")
    p_rank.add_argument("--target-episode", default=None, help="Single target episode key e.g. S02E01")
    p_rank.add_argument(
        "--missing-episodes",
        default="",
        help="Comma-separated missing episodes (or range e.g. S03E01-E10) for pack coverage scoring",
    )
    p_rank.add_argument("--target-count", type=int, default=0, help="Total missing episode count (>=3 boosts packs)")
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
    p_inst.add_argument("--episodes", default=None, help="Optional episode filter e.g. S03E01,S03E02 or S03E01-E10")
    p_inst.add_argument("--only-matched", action="store_true", help="Only install subtitles matching a local video")
    p_inst.add_argument("--lang-suffix", default=None, help="Override output filename language suffix (e.g. bilingual)")
    p_inst.add_argument(
        "--allow-bilingual-fallback",
        action="store_true",
        help="Accept bilingual-hans when requesting zh-Hans (or bilingual-hant for zh-Hant)",
    )
    p_inst.add_argument("--release-hint", default=None, help="Release hint for tie-breaking and release_note reporting")
    p_inst.add_argument("--min-cues", type=int, default=20, help="Warn if subtitle has fewer cues than threshold")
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
