#!/usr/bin/env python3
"""Offline stdlib unit tests for subtitle_helper.py v1.1.0."""

from __future__ import annotations

import gzip
import io
import json
import sys
import tarfile
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent.parent / "skills" / "subtitle-downloader" / "scripts"
sys.path.insert(0, str(SCRIPT_DIR))

import subtitle_helper as sh  # noqa: E402


def _make_bilingual_ass(ep_num: int, traditional: bool = False, include_drawing: bool = True, cues: int = 25) -> str:
    header = (
        "[Script Info]\r\n"
        "ScriptType: v4.00+\r\n\r\n"
        "[Events]\r\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\r\n"
    )
    lines = [header]
    if include_drawing:
        lines.append(
            "Dialogue: 0,0:00:01.00,0:00:05.00,Logo,,0,0,0,,{\\p1}m 0 0 l 100 0 100 100 0 100{\\p0}\r\n"
        )
        lines.append(
            "Comment: 0,0:00:02.00,0:00:04.00,Default,,0,0,0,,Translator note only English text here\r\n"
        )
    for i in range(cues):
        if traditional:
            zh = f"我們必須面對現實，這是關於這個國家的戰爭與榮耀，請讓他們聽見風聲第{ep_num}集。"
        else:
            zh = f"我们必须面对现实，这是关于这个国家的战争与荣耀，请让他们听见风声第{ep_num}集。"
        en = (
            "We must face the harsh reality of winter coming across the Seven Kingdoms "
            "and listen carefully to what the Maesters and Lords have warned us all along."
        )
        lines.append(f"Dialogue: 0,0:00:{i:02d}.00,0:00:{i+1:02d}.00,Default,,0,0,0,,{zh}\\N{en}\r\n")
    return "".join(lines)


def _make_srt(lines_text: list[str]) -> str:
    out = []
    for idx, txt in enumerate(lines_text, 1):
        out.append(f"{idx}\n00:00:{idx:02d},000 --> 00:00:{idx:02d},900\n{txt}\n")
    return "\n".join(out)


def _run_cli(argv: list[str]) -> tuple[int, dict]:
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = sh.main(argv)
    return rc, json.loads(buf.getvalue())


class TestLanguageNormalizationAndDetection(unittest.TestCase):
    def test_normalize_lang_no_substring_collisions(self) -> None:
        self.assertEqual(sh.normalize_lang("en-GB"), "en")
        self.assertEqual(sh.normalize_lang("en_gb"), "en")
        self.assertEqual(sh.normalize_lang("zh_tw"), "zh-Hant")
        self.assertEqual(sh.normalize_lang("中文(繁体)"), "zh-Hant")
        self.assertEqual(sh.normalize_lang("繁體中文"), "zh-Hant")
        self.assertEqual(sh.normalize_lang("简体/英文"), "bilingual-hans")
        self.assertEqual(sh.normalize_lang("繁體雙語"), "bilingual-hant")
        self.assertEqual(sh.normalize_lang("中文字幕(双语)"), "bilingual")
        self.assertEqual(sh.normalize_lang("简繁双语"), "bilingual")
        self.assertEqual(sh.normalize_lang("french"), "french")
        self.assertEqual(sh.normalize_lang("screen"), "screen")
        self.assertEqual(sh.normalize_lang("description"), "description")

    def test_classify_filename_lang_edge_cases(self) -> None:
        self.assertEqual(sh.classify_filename_lang("Show.S01E01.en-GB.srt"), "en")
        self.assertIsNone(sh.classify_filename_lang("Movie.2025.1080p.TC.x264.srt"))
        self.assertEqual(sh.classify_filename_lang("Show.S01E01.繁體雙語.ass"), "bilingual-hant")
        self.assertEqual(sh.classify_filename_lang("Show.S01E01.简体&英文.srt"), "bilingual-hans")
        self.assertEqual(sh.classify_filename_lang("Show.S01E01.chs.cht.eng.srt"), "bilingual")
        self.assertEqual(sh.classify_filename_lang("Show.S01E01.zh-Hans.en-US.srt"), "bilingual-hans")
        self.assertEqual(sh.classify_filename_lang("Show.S01E01.zh-Hant.en-GB.srt"), "bilingual-hant")
        self.assertIsNone(sh.classify_filename_lang("Game.of.Thrones.S02E01.zh.ass"))

    def test_en_zh_low_hanzi_ratio_bilingual_and_ass_drawing_skip(self) -> None:
        # Simulates Western drama where Hanzi is ~18-22% of total chars + ASS vector drawing
        ass_text = _make_bilingual_ass(1, traditional=False, include_drawing=True, cues=25)
        cues, sample = sh.extract_dialogue_sample(ass_text, ".ass")
        self.assertEqual(cues, 25)
        self.assertNotIn("m 0 0 l 100", sample)
        self.assertEqual(sh.classify_content_lang(sample), "bilingual-hans")

        # Traditional bilingual
        ass_trad = _make_bilingual_ass(1, traditional=True, include_drawing=False, cues=25)
        _, sample_trad = sh.extract_dialogue_sample(ass_trad, ".ass")
        self.assertEqual(sh.classify_content_lang(sample_trad), "bilingual-hant")

    def test_vtt_short_timestamps(self) -> None:
        vtt = "WEBVTT\n\n00:01.000 --> 00:03.500\nHello world from short timestamp\n\n00:04.000 --> 00:06.000\nAnother line\n"
        cues, sample = sh.extract_dialogue_sample(vtt, ".vtt")
        self.assertEqual(cues, 2)
        self.assertEqual(sh.classify_content_lang(sample), "en")

    def test_content_first_overrides_weak_or_wrong_filename_tag(self) -> None:
        # Bilingual content with .chs filename -> bilingual-hans
        self.assertEqual(sh.resolve_final_lang("zh-Hans", "bilingual-hans"), "bilingual-hans")
        # Pure English content mislabeled .zh-Hans -> en
        self.assertEqual(sh.resolve_final_lang("zh-Hans", "en"), "en")

    def test_ass_fsp_not_dropped_and_custom_format_columns(self) -> None:
        ass_fsp = (
            "[Script Info]\nScriptType: v4.00+\n\n"
            "[Events]\n"
            "Format: Layer, Start, End, Name, Style, Text\n"
            "Dialogue: 0,0:00:01.00,0:00:03.00,,Default,{\\fsp2}我们必须面对现实\\NWe must face reality.\n"
            "Dialogue: 0,0:00:04.00,0:00:06.00,,Default,{\\be1\\fsp1}这是真正的对白\\NThis is real dialogue.\n"
            "Dialogue: 0,0:00:07.00,0:00:09.00,,Logo,{\\p1}m 0 0 l 100 0 100 100{\\p0}\n"
            "Dialogue: 0,0:00:10.00,0:00:12.00,,Default,{\\pos(100,200)\\p2}m 0 0 l 50 50{\\p0}\n"
        )
        cues, sample = sh.extract_dialogue_sample(ass_fsp, ".ass")
        self.assertEqual(cues, 2)
        self.assertIn("我们必须面对现实", sample)
        self.assertNotIn("m 0 0 l", sample)

    def test_vtt_multiline_style_and_note_ignored(self) -> None:
        vtt = (
            "WEBVTT\n\n"
            "STYLE\n"
            "::cue {\n"
            "  color: yellow;\n"
            "  font-family: Helvetica, Arial, sans-serif;\n"
            "}\n\n"
            "NOTE\n"
            "This is a multi-line English translator comment block that should not skew language.\n\n"
            "00:01.000 --> 00:03.000\n"
            "我们必须面对现实，这是纯粹的简体中文字幕。\n\n"
            "00:04.000 --> 00:06.000\n"
            "请让他们听见风声，不要再犹豫了。\n"
        )
        cues, sample = sh.extract_dialogue_sample(vtt, ".vtt")
        self.assertEqual(cues, 2)
        self.assertNotIn("Helvetica", sample)
        self.assertNotIn("translator comment", sample)
        self.assertEqual(sh.classify_content_lang(sample), "zh-Hans")

    def test_japanese_monolingual_vs_zh_ja_bilingual(self) -> None:
        pure_ja = "\n".join([
            "これはテストの日本語字幕です。明日、東京へ行く予定です。",
            "彼の言葉には深い意味があると思います。",
            "新しい季節が始まり、皆で準備をしています。",
        ] * 5)
        self.assertEqual(sh.classify_content_lang(pure_ja), "ja")

        zh_ja_bi = "\n".join([
            "我们必须面对现实，明天就要出发去东京了。",
            "これはテストの日本語字幕です。明日、東京へ行く予定です。",
            "他的话里有很深的含义，我们得仔细听。",
            "彼の言葉には深い意味があると思います。",
        ] * 4)
        self.assertEqual(sh.classify_content_lang(zh_ja_bi), "bilingual-hans")


class TestEncodingDecoder(unittest.TestCase):
    def test_big5_not_mojibaked_by_gb18030(self) -> None:
        trad_text = "1\n00:00:01,000 --> 00:00:03,000\n這個國家的戰爭與榮耀，請讓他們聽見風聲，我們必須面對現實！\n" * 5
        raw = trad_text.encode("big5")
        decoded, enc = sh.decode_text(raw)
        self.assertEqual(enc, "big5")
        self.assertIn("這個國家的戰爭與榮耀", decoded)

    def test_cp1252_not_mangled_by_utf16(self) -> None:
        # Even-length cp1252 string with curly quotes/accents
        text = "1\n00:00:01,000 --> 00:00:03,000\nCafé résumé — naïve!\n"
        raw = text.encode("cp1252")
        if len(raw) % 2 == 1:
            raw += b" "
        decoded, enc = sh.decode_text(raw)
        self.assertEqual(enc, "cp1252")
        self.assertIn("Café", decoded)

    def test_cp1252_curly_apostrophes_not_mangled_by_gb18030(self) -> None:
        # Curly apostrophes (\x92) before letters form valid 2-byte GB18030 pairs like \x92s -> '抯'
        raw = (
            "1\n00:00:01,000 --> 00:00:03,000\n"
            "It\x92s a trap! Don\x92t go, I\x92m sure he\x92ll know we\x92re here.\n"
        ).encode("latin1")
        decoded, enc = sh.decode_text(raw)
        self.assertEqual(enc, "cp1252")
        self.assertIn("It’s a trap! Don’t go", decoded)

    def test_utf8_bom_and_crlf_normalized_and_corrupt_bom_safe(self) -> None:
        raw = "\ufeffline1\r\nline2\r\n".encode("utf-8")
        decoded, enc = sh.decode_text(raw)
        self.assertEqual(enc, "utf-8-sig")
        self.assertEqual(decoded, "line1\nline2\n")

        # UTF-32LE BOM must not decode as UTF-16 garbage
        raw32 = "你好世界\n".encode("utf-32")
        decoded32, enc32 = sh.decode_text(raw32)
        self.assertEqual(enc32, "utf-32")
        self.assertEqual(decoded32, "你好世界\n")

        # Corrupt UTF-16 BOM does not raise unhandled exception
        corrupt = b"\xff\xfe\x00"
        _, enc_bad = sh.decode_text(corrupt)
        self.assertIsInstance(enc_bad, str)


class TestEpisodeAndReleaseParsing(unittest.TestCase):
    def test_episode_patterns(self) -> None:
        self.assertEqual(sh.parse_episode_key("Show.S03.EP01.1080p.srt"), "S03E01")
        self.assertEqual(sh.parse_episode_key("Show Season 3 Episode 4.ass"), "S03E04")
        self.assertEqual(sh.parse_episode_key("权力的游戏 第三季第05集.srt"), "S03E05")
        self.assertEqual(sh.parse_episode_key("Show.S03E01E02.srt"), "S03E01")
        self.assertEqual(sh.parse_episode_from_path(Path("S03/07.srt"), "Show.S03.zip"), "S03E07")
        # Inner bare files in S03E01-E10.zip must NOT all collapse to S03E01
        self.assertEqual(sh.parse_episode_from_path(Path("02.srt"), "Show.S03E01-E10.zip"), "S03E02")
        self.assertEqual(sh.parse_episode_from_path(Path("10.srt"), "Show.S03E01-E10.zip"), "S03E10")

    def test_release_tokens_and_group_fixes(self) -> None:
        toks = sh.parse_release_tokens("Show_S03E01_1080p_Blu-Ray_HDR_x265-MapoTofu.mkv")
        low = {t.lower() for t in toks}
        self.assertIn("1080p", low)
        self.assertIn("blu-ray", low)
        self.assertIn("hdr", low)
        self.assertIn("mapotofu", low)
        self.assertIsNone(sh.parse_release_group("Movie.1080p.Blu-Ray.srt"))
        self.assertIsNone(sh.parse_release_group("Movie.1080p.DTS-HD.srt"))
        self.assertIsNone(sh.parse_release_group("Movie.H265-10bit.srt"))
        self.assertEqual(sh.parse_release_group("Show.S03E01.1080p-ARiC.chs&eng.ass"), "ARiC")


class TestArchivesScanRankInstall(unittest.TestCase):
    def test_cp936_zip_nested_zip_zipslip_and_html_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. Create inner ZIP with genuine Windows GBK/CP936 filename (raw GBK bytes, flag_bits 0x800 unset)
            inner_zip = root / "inner.zip"
            ass_bytes = _make_bilingual_ass(1, traditional=False, cues=25).encode("utf-8-sig")
            gbk_name = "第三季第01集.简体双语.ass".encode("gb18030")
            placeholder = b"X" * len(gbk_name)
            with zipfile.ZipFile(inner_zip, "w") as zf:
                zf.writestr(placeholder.decode("ascii"), ass_bytes)
            # Patch ASCII placeholder bytes in both local & central headers with raw GBK bytes (flag_bits stays 0)
            inner_zip.write_bytes(inner_zip.read_bytes().replace(placeholder, gbk_name))

            # 2. Outer ZIP wrapping inner ZIP
            outer_zip = root / "Show.S03.Complete.zip"
            with zipfile.ZipFile(outer_zip, "w") as zf:
                zf.write(inner_zip, "nested/ep01_pack.zip")

            # 3. HTML error page disguised as .zip
            bad_zip = root / "broken.zip"
            bad_zip.write_text("<!DOCTYPE html><html><body>502 Bad Gateway</body></html>", encoding="utf-8")

            # 4. Zip-slip archive must be rejected
            evil_zip = root / "evil.zip"
            with zipfile.ZipFile(evil_zip, "w") as zf:
                zf.writestr("../../escaped.srt", "1\n00:00:01,000 --> 00:00:02,000\nEvil\n")

            with self.assertRaises(RuntimeError):
                sh.extract_archive(evil_zip, root / "out_evil")

            # 5. Standalone .gz
            gz_path = root / "Show.S03E02.bilingual.ass.gz"
            with gzip.open(gz_path, "wb") as gf:
                gf.write(_make_bilingual_ass(2, traditional=False, cues=25).encode("utf-8"))

            # 6. Install with outer_zip + bad_zip + gz_path into target_dir containing S03E01 & S03E02 videos
            target = root / "media"
            target.mkdir()
            (target / "Game.of.Thrones.S03E01.mp4").write_bytes(b"")
            (target / "Game.of.Thrones.S03E02.mp4").write_bytes(b"")
            (target / "Game.of.Thrones.S03E03.mp4").write_bytes(b"")

            rc, rep = _run_cli([
                "install",
                "--inputs", str(outer_zip), str(bad_zip), str(gz_path),
                "--target-dir", str(target),
                "--lang", "zh-Hans",
                "--allow-bilingual-fallback",
                "--lang-suffix", "bilingual",
                "--release-hint", "1080p.BluRay.x265-RARBG",
                "--only-matched",
            ])
            self.assertEqual(rc, 0)
            self.assertTrue(rep["ok"])
            self.assertEqual(rep["installed_count"], 2)
            self.assertEqual(rep["coverage"], {"matched_videos": 2, "total_videos": 3})
            self.assertEqual(rep["still_missing_videos"], ["Game.of.Thrones.S03E03.mp4"])
            # HTML error archive isolated in errors[] without crashing valid inputs
            self.assertEqual(len(rep["errors"]), 1)
            self.assertIn("HTML/XML", rep["errors"][0])

            # Check installed file UTF-8 (no BOM) & LF newlines & structured release_note for unknown local release
            dest1 = target / "Game.of.Thrones.S03E01.bilingual.ass"
            self.assertTrue(dest1.exists())
            raw1 = dest1.read_bytes()
            self.assertFalse(raw1.startswith(b"\xef\xbb\xbf"))
            self.assertNotIn(b"\r\n", raw1)
            self.assertIn("local_video_release_unknown", rep["installed"][0]["release_note"])
            self.assertIn("1080p.BluRay.x265-RARBG", rep["installed"][0]["release_note"])

    def test_scan_strict_stem_and_content_validation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            target = Path(td)
            (target / "Movie.mp4").write_bytes(b"")
            (target / "Movie 2.mp4").write_bytes(b"")
            # Movie 2 has a valid Chinese sub, Movie.mp4 has a 0-byte sub (invalid)
            (target / "Movie 2.chs.srt").write_text(
                _make_srt(["这是电影第二部的中文字幕内容，我们必须面对现实。"] * 5), encoding="utf-8"
            )
            (target / "Movie.srt").write_bytes(b"")

            rc, rep = _run_cli(["scan", "--target-dir", str(target), "--lang", "zh-Hans"])
            self.assertEqual(rc, 0)
            self.assertEqual(rep["missing_targets"], ["Movie"])

    def test_rank_season_pack_and_download_count_parsing(self) -> None:
        self.assertEqual(sh.parse_download_count("11,821"), 11821)
        self.assertEqual(sh.parse_download_count("1.2k"), 1200)
        self.assertEqual(sh.parse_download_count("3.5万"), 35000)

        cands = [
            {
                "id": "single1",
                "title": "Game of Thrones S03E01",
                "episodes": ["S03E01"],
                "is_season_pack": False,
                "languages": ["bilingual-hans"],
                "formats": ["ass"],
                "downloads": 500,
            },
            {
                "id": "pack_low",
                "title": "权力的游戏 第三季 全10集",
                "episodes": [],
                "is_season_pack": True,
                "languages": ["bilingual-hans"],
                "formats": ["ass"],
                "downloads": "309",
            },
            {
                "id": "pack_high",
                "title": "Game of Thrones S03 2160p BluRay",
                "episodes": [],
                "is_season_pack": True,
                "languages": ["bilingual-hans"],
                "formats": ["ass"],
                "group": "衣柜字幕组",
                "downloads": "11,821",
            },
        ]
        with tempfile.TemporaryDirectory() as td:
            cpath = Path(td) / "cands.json"
            cpath.write_text(json.dumps(cands), encoding="utf-8")
            rc, ranked = _run_cli([
                "rank",
                "--candidates", str(cpath),
                "--missing-episodes", "S03E01-E10",
                "--lang", "bilingual",
                "--format", "ass",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(ranked[0]["id"], "pack_high")
            self.assertEqual(ranked[1]["id"], "pack_low")
            self.assertEqual(ranked[2]["id"], "single1")

    def test_install_episodes_filter_and_min_cues_warning(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            zpath = root / "multi.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("Show.S02E01.chs.srt", _make_srt(["这是第二季第一集的中文字幕测试内容。"] * 25))
                zf.writestr("Show.S03E01.chs.srt", _make_srt(["这是第三季第一集的简短预告字幕。"] * 5))
            target = root / "out"
            rc, rep = _run_cli([
                "install",
                "--inputs", str(zpath),
                "--target-dir", str(target),
                "--lang", "zh-Hans",
                "--episodes", "S03E01",
                "--min-cues", "20",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(rep["installed_count"], 1)
            self.assertEqual(rep["installed"][0]["episode"], "S03E01")
            self.assertTrue(any("Low cue count" in w for w in rep["warnings"]))

    def test_rank_penalizes_wrong_season_pack_and_boundary_tokens(self) -> None:
        cands = [
            {
                "id": "s02_pack",
                "title": "Game of Thrones S02 Complete",
                "release": "Adventure.Configuration.S02.1080p",
                "is_season_pack": True,
                "languages": ["bilingual-hans"],
                "formats": ["ass"],
                "downloads": 50000,
            },
            {
                "id": "s03_pack",
                "title": "Game of Thrones S03 Complete",
                "release": "Game.of.Thrones.S03.1080p.Blu-Ray.DV",
                "is_season_pack": True,
                "languages": ["bilingual-hans"],
                "formats": ["ass"],
                "downloads": 2000,
            },
        ]
        with tempfile.TemporaryDirectory() as td:
            cpath = Path(td) / "cands.json"
            cpath.write_text(json.dumps(cands), encoding="utf-8")
            rc, ranked = _run_cli([
                "rank",
                "--candidates", str(cpath),
                "--missing-episodes", "S03E01-E10",
                "--lang", "bilingual",
                "--release-tokens", "BluRay,DV,NF",
                "--format", "ass",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(ranked[0]["id"], "s03_pack")
            self.assertTrue(any("season_mismatch" in r for r in ranked[1]["_reasons"]))
            # "dv" must NOT match "Adventure", "nf" must NOT match "Configuration"
            self.assertFalse(any("release_tokens:" in r for r in ranked[1]["_reasons"]))
            # "BluRay" must match "Blu-Ray" and "DV" must match "DV"
            self.assertTrue(any("BluRay" in r and "DV" in r for r in ranked[0]["_reasons"]))

    def test_magic_byte_sniffing_tar_symlink_block_and_nested_isolation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            # 1. ZIP disguised with .rar extension must still unpack via magic-byte sniffing
            misnamed_rar = root / "Show.S03E01.rar"
            with zipfile.ZipFile(misnamed_rar, "w") as zf:
                zf.writestr("Show.S03E01.chs.srt", _make_srt(["这是第一集的简体中文字幕内容。"] * 25))
                # Nested broken HTML file disguised as .zip must NOT abort sibling valid subtitle
                zf.writestr("broken_ep02.zip", "<!DOCTYPE html><html>502</html>")

            # 2. Malicious tar with symlink must be rejected
            evil_tar = root / "evil.tar"
            with tarfile.open(evil_tar, "w") as tf:
                ti = tarfile.TarInfo("leak.srt")
                ti.type = tarfile.SYMTYPE
                ti.linkname = "/etc/passwd"
                tf.addfile(ti)
            with self.assertRaises(RuntimeError):
                sh.extract_archive(evil_tar, root / "tar_out")

            target = root / "Season 03"
            target.mkdir()
            # Bare episode video name inside Season 03 folder must resolve to S03E01
            (target / "01.mp4").write_bytes(b"")

            rc, rep = _run_cli([
                "install",
                "--inputs", str(misnamed_rar),
                "--target-dir", str(target),
                "--lang", "zh-Hans",
                "--only-matched",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(rep["installed_count"], 1)
            self.assertEqual(rep["skipped_exists_count"], 0)
            self.assertTrue((target / "01.chs.srt").exists())
            self.assertEqual(len(rep["errors"]), 1)
            self.assertIn("Nested archive extraction failed", rep["errors"][0])

    def test_keep_mode_disambiguates_duplicate_filenames(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            zpath = root / "multi_season.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("S01/01.srt", _make_srt(["这是第一季第一集的简体中文字幕内容。"] * 25))
                zf.writestr("S02/01.srt", _make_srt(["这是第二季第一集的简体中文字幕内容。"] * 25))
            target = root / "out"
            rc, rep = _run_cli([
                "install",
                "--inputs", str(zpath),
                "--target-dir", str(target),
                "--lang", "zh-Hans",
                "--rename-mode", "keep",
            ])
            self.assertEqual(rc, 0)
            self.assertEqual(rep["installed_count"], 2)
            dests = {Path(x["dest_path"]).name for x in rep["installed"]}
            self.assertEqual(len(dests), 2)


if __name__ == "__main__":
    unittest.main()
