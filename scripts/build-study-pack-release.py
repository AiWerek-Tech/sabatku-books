#!/usr/bin/env python3
"""
Builds the SabatKu Original Language Bible Study Pack (`study-original-v1.zip`)
and `bible_study_catalog.json` from official STEPBible.org CC BY 4.0 datasets
(Tyndale House Cambridge):
  - TAGNT (Greek New Testament word-by-word interlinear)
  - TAHOT (Hebrew & Aramaic Old Testament word-by-word interlinear)
  - TBESG (Extended Strong's Lexicon for Greek)
  - TBESH (Extended Strong's Lexicon for Hebrew & Aramaic)
  - TEGMC / TEHMC (Greek & Hebrew Morphology Code Expansions)

Output (`bibles/study-dist/`):
  - study-original-v1.zip (contains `study-original.db`)
  - bible_study_catalog.json (also synced to Android seed asset)
"""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import os
import re
import sqlite3
import urllib.parse
import urllib.request
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT_BOOKS = Path(__file__).resolve().parents[1]
REPO_PARENT = ROOT_BOOKS.parent
CACHE_DIR = ROOT_BOOKS / ".cache" / "stepbible"
DIST_DIR = ROOT_BOOKS / "bibles" / "study-dist"
ANDROID_SEED = REPO_PARENT / "sabatku-android" / "app" / "src" / "main" / "assets" / "bible_study_catalog_seed.json"

RELEASE_TAG = "bible-study-packs-v1"
RELEASE_BASE_URL = f"https://github.com/AiWerek-Tech/sabatku-books/releases/download/{RELEASE_TAG}"
PACK_ID = "original-languages"
PACK_VERSION = "2.0.0"
ZIP_NAME = "study-original-v2.zip"
DB_NAME = "study-original.db"
LEXICON_GLOSS_ID_CACHE = CACHE_DIR / "lexicon_gloss_id.json"
LEXICON_MEANING_ID_CACHE = CACHE_DIR / "lexicon_meaning_id.json"
TOKEN_GLOSS_ID_CACHE = CACHE_DIR / "token_gloss_id.json"

STEPBIBLE_RAW_BASE = "https://raw.githubusercontent.com/STEPBible/STEPBible-Data/master/"
STEPBIBLE_FILES = [
    ("Lexicons/TBESG - Translators Brief lexicon of Extended Strongs for Greek - STEPBible.org CC BY.txt", "tbesg.txt"),
    ("Lexicons/TBESH - Translators Brief lexicon of Extended Strongs for Hebrew - STEPBible.org CC BY.txt", "tbesh.txt"),
    ("Morphology codes/TEGMC - Translators Expansion of Greek Morphhology Codes - STEPBible.org CC BY.txt", "tegmc.txt"),
    ("Morphology codes/TEHMC - Translators Expansion of Hebrew Morphology Codes - STEPBible.org CC BY.txt", "tehmc.txt"),
    ("Translators Amalgamated OT+NT/TAGNT Mat-Jhn - Translators Amalgamated Greek NT - STEPBible.org CC-BY.txt", "tagnt_1.txt"),
    ("Translators Amalgamated OT+NT/TAGNT Act-Rev - Translators Amalgamated Greek NT - STEPBible.org CC-BY.txt", "tagnt_2.txt"),
    ("Translators Amalgamated OT+NT/TAHOT Gen-Deu - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt", "tahot_1.txt"),
    ("Translators Amalgamated OT+NT/TAHOT Jos-Est - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt", "tahot_2.txt"),
    ("Translators Amalgamated OT+NT/TAHOT Job-Sng - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt", "tahot_3.txt"),
    ("Translators Amalgamated OT+NT/TAHOT Isa-Mal - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt", "tahot_4.txt"),
]

CANONICAL_CODES = (
    "GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB "
    "PSA PRO ECC SNG ISA JER LAM EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP "
    "HAG ZEC MAL MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI "
    "2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV"
).split()
CODE_TO_ORDER = {code: idx + 1 for idx, code in enumerate(CANONICAL_CODES)}

BR_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"[ \t]+")
CANON_STRONG_RE = re.compile(r"([GH]\d{4,5})")
ROOT_BRACE_RE = re.compile(r"\{([GH]\d{4,5}[A-Za-z]?)\}")
REF_LINE_RE = re.compile(r"^([1-3]?[A-Za-z]{2,4})\.(\d+)\.(\d+)(?:\([^)]*\))?#(\d+)=([^\t]+)$")


def ensure_sources() -> None:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    for rel, local in STEPBIBLE_FILES:
        dst = CACHE_DIR / local
        if dst.is_file() and dst.stat().st_size > 10_000:
            continue
        url = STEPBIBLE_RAW_BASE + urllib.parse.quote(rel)
        req = urllib.request.Request(url, headers={"User-Agent": "SabatKu-StudyPack-Builder/1.0"})
        print(f"Downloading {local}...")
        with urllib.request.urlopen(req, timeout=90) as resp, dst.open("wb") as out:
            out.write(resp.read())


def clean_html_meaning(raw: str) -> str:
    text = BR_RE.sub("\n", raw)
    text = TAG_RE.sub("", text)
    text = html.unescape(text)
    lines = [WS_RE.sub(" ", ln).strip() for ln in text.splitlines()]
    lines = [ln for ln in lines if ln]
    return "\n".join(lines)


def canonical_strong(raw: str) -> str:
    m = CANON_STRONG_RE.search(raw or "")
    if not m:
        return ""
    code = m.group(1)
    prefix = code[0].upper()
    digits = code[1:]
    return f"{prefix}{int(digits):04d}"


def parse_lexicon(path: Path, default_lang: str) -> dict[str, tuple[str, str, str, str, str, str]]:
    """
    Returns map: strong -> (lang, lemma, translit, morph, gloss, meaning)
    Keeps primary/first base entry when multiple extended sub-entries share the same canonical Strong's number,
    preferring base or 'G' (General/primary) sub-entry.
    """
    entries: dict[str, tuple[int, str, str, str, str, str, str]] = {}
    with path.open("r", encoding="utf-8-sig") as f:
        for line in f:
            if not line or line[0] not in ("G", "H"):
                continue
            cols = line.rstrip("\r\n").split("\t")
            if len(cols) < 7:
                continue
            estrong = cols[0].strip()
            dstrong = cols[1].strip()
            code = canonical_strong(estrong)
            if not code:
                continue
            lemma = cols[3].strip()
            translit = cols[4].strip().replace(".", "") if default_lang == "H" else cols[4].strip()
            morph = cols[5].strip()
            gloss = cols[6].strip()
            meaning = clean_html_meaning(cols[7] if len(cols) > 7 else gloss)
            lang = "A" if morph.startswith("A:") else default_lang

            # Priority: exact canonical match (0) > 'G' general sub-entry (1) > other sub-entries (2)
            dhead = dstrong.split(" ")[0] if dstrong else ""
            if dhead == code:
                prio = 0
            elif dhead == f"{code}G":
                prio = 1
            else:
                prio = 2

            prev = entries.get(code)
            if prev is None or prio < prev[0] or (prio == prev[0] and len(meaning) > len(prev[6])):
                entries[code] = (prio, lang, lemma, translit, morph, gloss, meaning)

    return {k: v[1:] for k, v in entries.items()}


def parse_morphology(path: Path, lang: str) -> dict[str, tuple[str, str]]:
    out: dict[str, tuple[str, str]] = {}
    with path.open("r", encoding="utf-8-sig") as f:
        for line in f:
            s = line.rstrip("\r\n")
            if "\t" not in s or s.startswith("#") or s.startswith("=") or s.startswith("$"):
                continue
            cols = s.split("\t")
            if len(cols) < 2:
                continue
            code = cols[0].strip()
            desc = cols[1].strip()
            if not code or "Function=" not in desc:
                continue
            # Clean trailing semicolons and double spaces
            parts = [p.strip() for p in desc.split(";") if p.strip() and "=" in p]
            cleaned = "; ".join(parts)
            if cleaned and code not in out:
                out[code] = (lang, cleaned)
    return out


def strip_parens(tag: str) -> str:
    return re.sub(r"\([^)]*\)", "", tag)


def parse_tagnt_files(paths: list[Path]) -> list[tuple]:
    """
    Parses TAGNT Greek NT tokens.
    Uses NA28/UBS5 critical text ('N' outside parentheses), falling back to 'K' (KJV/TR)
    for verses that have zero 'N' tokens (e.g., Mat 17:21, Act 8:37).
    """
    verse_n: dict[tuple[str, int, int], list[tuple]] = defaultdict(list)
    verse_k: dict[tuple[str, int, int], list[tuple]] = defaultdict(list)

    for path in paths:
        with path.open("r", encoding="utf-8-sig") as f:
            for line in f:
                if "\t" not in line:
                    continue
                cols = line.rstrip("\r\n").split("\t")
                if len(cols) < 4:
                    continue
                m = REF_LINE_RE.match(cols[0].strip())
                if not m:
                    continue
                book_code = m.group(1).upper()
                if book_code not in CODE_TO_ORDER:
                    continue
                chapter = int(m.group(2))
                verse = int(m.group(3))
                edition_core = strip_parens(m.group(5))
                is_n = "N" in edition_core
                is_k = "K" in edition_core
                if not is_n and not is_k:
                    continue

                # Greek col: "Ἐν (En)" or "λόγος, (logos)"
                greek_col = cols[1].strip()
                surface = greek_col
                translit = ""
                pm = re.match(r"^(.+?)\s*\(([^()]*)\)\s*$", greek_col)
                if pm:
                    surface = pm.group(1).strip()
                    translit = pm.group(2).strip()
                surface = surface.replace("¶", "").strip()

                gloss = cols[2].strip()
                dstrong_morph = cols[3].strip()
                strong = canonical_strong(dstrong_morph)
                morph = ""
                if "=" in dstrong_morph:
                    morph = dstrong_morph.split("=", 1)[1].strip()

                # Fallback translit/gloss if empty
                if not gloss and len(cols) > 4 and "=" in cols[4]:
                    gloss = cols[4].split("=", 1)[1].strip()

                row = (CODE_TO_ORDER[book_code], book_code, chapter, verse, "G", surface, translit, gloss, strong, morph)
                key = (book_code, chapter, verse)
                if is_n:
                    verse_n[key].append(row)
                elif is_k:
                    verse_k[key].append(row)

    all_keys = sorted(set(verse_n.keys()) | set(verse_k.keys()), key=lambda k: (CODE_TO_ORDER[k[0]], k[1], k[2]))
    final_rows: list[tuple] = []
    for key in all_keys:
        chosen = verse_n.get(key) or verse_k.get(key) or []
        for idx, r in enumerate(chosen, start=1):
            final_rows.append((r[0], r[1], r[2], r[3], idx, r[4], r[5], r[6], r[7], r[8], r[9]))
    return final_rows


def clean_hebrew_surface(raw: str) -> str:
    # Remove morpheme '/' and sof-pasuq '\׃' separator while preserving readable Hebrew vowel points
    s = raw.replace("//", " ").replace("/", "").replace("\\׃", "").replace("\\", "").strip()
    return s


def clean_hebrew_translit(raw: str) -> str:
    return raw.replace("//", " ").replace("./", "·").replace("/", "·").replace(".", "").strip()


def clean_hebrew_gloss(raw: str) -> str:
    s = raw.replace("//", " ").replace("/ ", " ").replace("/", " ").strip()
    s = WS_RE.sub(" ", s)
    return s


def extract_hebrew_strong(dstrongs: str, root_col: str) -> str:
    # Prefer braced root strong e.g. H9003/{H7225G} -> H7225
    m = ROOT_BRACE_RE.search(dstrongs or "")
    if m:
        return canonical_strong(m.group(1))
    if root_col:
        c = canonical_strong(root_col)
        if c:
            return c
    return canonical_strong(dstrongs)


def parse_tahot_files(paths: list[Path]) -> list[tuple]:
    verse_rows: dict[tuple[str, int, int], list[tuple]] = defaultdict(list)

    for path in paths:
        with path.open("r", encoding="utf-8-sig") as f:
            for line in f:
                if "\t" not in line:
                    continue
                cols = line.rstrip("\r\n").split("\t")
                if len(cols) < 6:
                    continue
                m = REF_LINE_RE.match(cols[0].strip())
                if not m:
                    continue
                book_code = m.group(1).upper()
                if book_code not in CODE_TO_ORDER:
                    continue
                type_str = m.group(5)
                # Standard Masoretic Leningrad Codex ('L*') and Qere vocalized readings ('Q*')
                if not (type_str.startswith("L") or type_str.startswith("Q")):
                    continue

                chapter = int(m.group(2))
                verse = int(m.group(3))
                surface = clean_hebrew_surface(cols[1].strip())
                if not surface:
                    continue
                translit = clean_hebrew_translit(cols[2].strip())
                gloss = clean_hebrew_gloss(cols[3].strip())
                dstrongs = cols[4].strip()
                morph = cols[5].strip()
                root_col = cols[8].strip() if len(cols) > 8 else ""
                strong = extract_hebrew_strong(dstrongs, root_col)
                lang = "A" if morph.startswith("A") else "H"

                row = (CODE_TO_ORDER[book_code], book_code, chapter, verse, lang, surface, translit, gloss, strong, morph)
                verse_rows[(book_code, chapter, verse)].append(row)

    all_keys = sorted(verse_rows.keys(), key=lambda k: (CODE_TO_ORDER[k[0]], k[1], k[2]))
    final_rows: list[tuple] = []
    for key in all_keys:
        for idx, r in enumerate(verse_rows[key], start=1):
            final_rows.append((r[0], r[1], r[2], r[3], idx, r[4], r[5], r[6], r[7], r[8], r[9]))
    return final_rows


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def load_optional_json(path: Path) -> dict[str, str]:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def clean_stepbible_underscores(text: str) -> str:
    lines = []
    for ln in text.splitlines():
        s = ln.rstrip()
        if not s:
            continue
        if s.startswith("____"):
            s = "      " + s.lstrip("_").strip()
        elif s.startswith("___"):
            s = "    " + s.lstrip("_").strip()
        elif s.startswith("__"):
            s = "  " + s.lstrip("_").strip()
        lines.append(s)
    return "\n".join(lines)


def build_database() -> None:
    ensure_sources()
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    # Load curated & cached Indonesian translations if available
    curated_strong_id: dict[str, str] = {}
    curated_token_id: dict[str, str] = {}
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("translate_lex", Path(__file__).parent / "translate-study-lexicon-id.py")
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            curated_strong_id = getattr(mod, "CURATED_STRONG_GLOSS_ID", {})
            curated_token_id = getattr(mod, "CURATED_TOKEN_GLOSS_ID", {})
    except Exception:
        pass
    lex_gloss_id_cache = load_optional_json(LEXICON_GLOSS_ID_CACHE)
    lex_meaning_id_cache = load_optional_json(LEXICON_MEANING_ID_CACHE)
    tok_gloss_id_cache = load_optional_json(TOKEN_GLOSS_ID_CACHE)
    print(
        f"Loaded Indonesian caches: lex_gloss={len(lex_gloss_id_cache)}, "
        f"lex_meaning={len(lex_meaning_id_cache)}, tok_gloss={len(tok_gloss_id_cache)}"
    )

    print("Parsing lexicons (TBESG + TBESH)...")
    lex_greek = parse_lexicon(CACHE_DIR / "tbesg.txt", "G")
    lex_hebrew = parse_lexicon(CACHE_DIR / "tbesh.txt", "H")
    lexicon = {**lex_hebrew, **lex_greek}
    print(f"  Lexicon entries: Greek={len(lex_greek)}, Hebrew/Aramaic={len(lex_hebrew)}, Total={len(lexicon)}")

    print("Parsing morphology expanders (TEGMC + TEHMC)...")
    morph_greek = parse_morphology(CACHE_DIR / "tegmc.txt", "G")
    morph_hebrew = parse_morphology(CACHE_DIR / "tehmc.txt", "H")
    morphology = {**morph_hebrew, **morph_greek}
    print(f"  Morphology codes: Greek={len(morph_greek)}, Hebrew={len(morph_hebrew)}, Total={len(morphology)}")

    print("Parsing TAGNT Greek NT interlinear...")
    nt_tokens = parse_tagnt_files([CACHE_DIR / "tagnt_1.txt", CACHE_DIR / "tagnt_2.txt"])
    print(f"  Greek NT tokens: {len(nt_tokens)}")

    print("Parsing TAHOT Hebrew/Aramaic OT interlinear...")
    ot_tokens = parse_tahot_files([
        CACHE_DIR / "tahot_1.txt",
        CACHE_DIR / "tahot_2.txt",
        CACHE_DIR / "tahot_3.txt",
        CACHE_DIR / "tahot_4.txt",
    ])
    print(f"  Hebrew/Aramaic OT tokens: {len(ot_tokens)}")

    all_tokens = ot_tokens + nt_tokens
    strong_counts = Counter(row[9] for row in all_tokens if row[9])
    unique_verses = len({(row[1], row[2], row[3]) for row in all_tokens})
    unique_books = len({row[1] for row in all_tokens})
    print(f"  Combined: {len(all_tokens)} tokens across {unique_verses} verses in {unique_books} books")

    db_path = DIST_DIR / DB_NAME
    if db_path.exists():
        db_path.unlink()

    con = sqlite3.connect(str(db_path))
    cur = con.cursor()
    cur.executescript(
        """
        PRAGMA journal_mode = OFF;
        PRAGMA synchronous = OFF;
        PRAGMA page_size = 4096;

        CREATE TABLE meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        CREATE TABLE lexicon (
            strong TEXT PRIMARY KEY,
            lang TEXT NOT NULL,
            lemma TEXT NOT NULL,
            translit TEXT NOT NULL,
            morph TEXT NOT NULL,
            gloss TEXT NOT NULL,
            meaning TEXT NOT NULL,
            gloss_id TEXT NOT NULL DEFAULT '',
            meaning_id TEXT NOT NULL DEFAULT '',
            occurrences INTEGER NOT NULL
        );

        CREATE TABLE morphology (
            code TEXT PRIMARY KEY,
            lang TEXT NOT NULL,
            summary TEXT NOT NULL
        );

        CREATE TABLE tokens (
            book_order INTEGER NOT NULL,
            book_code TEXT NOT NULL,
            chapter INTEGER NOT NULL,
            verse INTEGER NOT NULL,
            pos INTEGER NOT NULL,
            lang TEXT NOT NULL,
            surface TEXT NOT NULL,
            translit TEXT NOT NULL,
            gloss TEXT NOT NULL,
            gloss_id TEXT NOT NULL DEFAULT '',
            strong TEXT NOT NULL,
            morph TEXT NOT NULL,
            PRIMARY KEY (book_code, chapter, verse, pos)
        ) WITHOUT ROWID;
        """
    )

    curated_meaning_id: dict[str, str] = {
        "H0430": (
            "אֱלֹהִים (Elohim) — Allah Yang Mahatinggi, Pencipta langit dan bumi.\n"
            "1) Allah yang benar dan hidup (bentuk jamak keagungan/intensif yang dipakai dengan kata kerja tunggal untuk menyatakan kepenuhan kuasa dan kemuliaan Allah).\n"
            "2) Dalam konteks tertentu juga merujuk pada para hakim, penguasa, malaikat, atau ilah bangsa-bangsa lain (dengan kata kerja jamak)."
        ),
        "H3068": (
            "יְהֹוָה (YHWH / TUHAN) — Nama perjanjian pribadi Allah Yang Esa dan kekal ('Akulah Aku', Kel. 3:14).\n"
            "1) Nama diri dari Allah Israel yang setia pada perjanjian-Nya.\n"
            "2) Dalam tradisi pembacaan Ibrani diucapkan 'Adonai' dan diterjemahkan 'TUHAN' (huruf kapital semua) dalam Alkitab Terjemahan Baru (TB)."
        ),
        "H7225": (
            "רֵאשִׁית (reshit) — permulaan, awal, yang pertama, yang terutama.\n"
            "1) Permulaan waktu atau penciptaan (Kej. 1:1 'Pada mulanya').\n"
            "2) Bagian pertama, hasil sulung, atau yang terbaik (Ams. 1:7 'Takut akan TUHAN adalah permulaan pengetahuan')."
        ),
        "H7676": (
            "שַׁבָּת (shabbat) — Sabat, hari perhentian kudus.\n"
            "1) Hari ketujuh dalam pekan yang dikuduskan Allah sejak penciptaan sebagai hari perhentian dan peribadahan (Kej. 2:2-3; Kel. 20:8-11).\n"
            "2) Juga dipakai untuk hari-hari raya perhentian khusus dan tahun Sabat."
        ),
        "G3056": (
            "λόγος (logos) — Firman, perkataan, sabda, berita, alasan.\n"
            "1) Perkataan, ucapan, atau berita yang disampaikan (terutama Firman Allah dan berita Injil).\n"
            "2) Secara teologis dalam Yohanes 1:1, 14 menunjuk kepada Kristus sebagai Firman Allah yang kekal, yang melalui-Nya segala sesuatu dijadikan dan yang menjadi manusia."
        ),
        "G2316": (
            "θεός (theos) — Allah, Sang Pencipta dan Penguasa alam semesta.\n"
            "1) Allah Yang Esa dan benar, Bapa Tuhan kita Yesus Kristus.\n"
            "2) Dalam Yohanes 1:1; 20:28; Roma 9:5 juga menyatakan keilahian Kristus."
        ),
        "G0026": (
            "ἀγάπη (agape) — kasih ilahi yang tulus, rela berkorban, dan tidak bersyarat.\n"
            "1) Kasih Allah kepada manusia dan kasih Kristus yang menyerahkan diri-Nya.\n"
            "2) Kasih persaudaraan orang percaya yang lahir dari Roh Kudus (1 Kor. 13; 1 Yoh. 4:8)."
        ),
        "G5485": (
            "χάρις (charis) — kasih karunia, anugerah, kemurahan hati.\n"
            "1) Pemberian keselamatan dan pertolongan Allah yang cuma-cuma kepada orang berdosa melalui Yesus Kristus.\n"
            "2) Juga berarti ucapan syukur, berkat, atau kemurahan."
        ),
        "G4521": (
            "σάββατον (sabbaton) — hari Sabat, hari perhentian ketujuh.\n"
            "1) Hari ketujuh pekan yang dikuduskan untuk beristirahat dan beribadah kepada Allah.\n"
            "2) Dalam bentuk jamak kadang juga merujuk pada satu pekan (tujuh hari)."
        ),
    }

    lex_gloss_id_by_strong: dict[str, str] = {}
    lex_insert_rows = []
    for code, (lang, lemma, translit, morph, gloss, meaning) in sorted(lexicon.items()):
        clean_en_meaning = clean_stepbible_underscores(meaning)
        gloss_id = (
            curated_strong_id.get(code)
            or lex_gloss_id_cache.get(gloss)
            or curated_token_id.get(gloss)
            or gloss
        )
        raw_meaning_id = curated_meaning_id.get(code) or lex_meaning_id_cache.get(code, "")
        if raw_meaning_id:
            meaning_id = clean_stepbible_underscores(raw_meaning_id)
        else:
            meaning_id = (
                f"Arti utama: {gloss_id}\n"
                f"Kata dasar: {lemma} ({translit})\n\n"
                f"Rujukan leksikon (STEPBible):\n{clean_en_meaning}"
            )
        lex_gloss_id_by_strong[code] = gloss_id
        lex_insert_rows.append(
            (code, lang, lemma, translit, morph, gloss, clean_en_meaning, gloss_id, meaning_id, strong_counts.get(code, 0))
        )

    cur.executemany(
        "INSERT INTO lexicon (strong, lang, lemma, translit, morph, gloss, meaning, gloss_id, meaning_id, occurrences) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        lex_insert_rows,
    )

    cur.executemany(
        "INSERT INTO morphology (code, lang, summary) VALUES (?, ?, ?)",
        [(code, lang, summary) for code, (lang, summary) in sorted(morphology.items())],
    )

    token_insert_rows = []
    for (b_ord, b_code, ch, vs, pos, lang, surface, translit, gloss, strong, morph) in all_tokens:
        t_gloss_id = (
            curated_token_id.get(gloss)
            or tok_gloss_id_cache.get(gloss)
            or lex_gloss_id_cache.get(gloss)
            or lex_gloss_id_by_strong.get(strong, "")
            or gloss
        )
        token_insert_rows.append((b_ord, b_code, ch, vs, pos, lang, surface, translit, gloss, t_gloss_id, strong, morph))

    cur.executemany(
        "INSERT INTO tokens (book_order, book_code, chapter, verse, pos, lang, surface, translit, gloss, gloss_id, strong, morph) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        token_insert_rows,
    )

    cur.executescript(
        """
        CREATE INDEX idx_tokens_strong ON tokens(strong, book_order, chapter, verse);
        CREATE INDEX idx_lexicon_translit ON lexicon(translit COLLATE NOCASE);
        CREATE INDEX idx_lexicon_gloss ON lexicon(gloss COLLATE NOCASE);
        CREATE INDEX idx_lexicon_gloss_id ON lexicon(gloss_id COLLATE NOCASE);
        """
    )

    built_at = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    cur.executemany(
        "INSERT INTO meta (key, value) VALUES (?, ?)",
        [
            ("schemaVersion", "2"),
            ("packId", PACK_ID),
            ("packVersion", PACK_VERSION),
            ("builtAt", built_at),
            ("bookCount", str(unique_books)),
            ("verseCount", str(unique_verses)),
            ("tokenCount", str(len(all_tokens))),
            ("lexiconCount", str(len(lexicon))),
            ("morphologyCount", str(len(morphology))),
            ("attribution", "Data Ibrani, Aram, Yunani, Leksikon Strong's & Morfologi dari STEPBible.org, Tyndale House Cambridge (CC BY 4.0), dengan terjemahan Bahasa Indonesia untuk SabatKu."),
            ("attributionEn", "Hebrew, Aramaic, Greek, Extended Strong's Lexicon & Morphology from STEPBible.org, Tyndale House Cambridge (CC BY 4.0)."),
            ("license", "CC BY 4.0"),
            ("sourceUrl", "https://github.com/STEPBible/STEPBible-Data"),
        ],
    )

    con.commit()
    cur.execute("ANALYZE;")
    cur.execute("VACUUM;")
    con.close()

    # Quick sanity verification on Genesis 1:1 & John 1:1 + G3056 & H0430
    check = sqlite3.connect(str(db_path))
    gen11 = check.execute("SELECT surface, translit, gloss, strong, morph FROM tokens WHERE book_code='GEN' AND chapter=1 AND verse=1 ORDER BY pos").fetchall()
    jhn11 = check.execute("SELECT surface, translit, gloss, strong, morph FROM tokens WHERE book_code='JHN' AND chapter=1 AND verse=1 ORDER BY pos").fetchall()
    logos = check.execute("SELECT strong, lemma, translit, gloss, occurrences FROM lexicon WHERE strong='G3056'").fetchone()
    elohim = check.execute("SELECT strong, lemma, translit, gloss, occurrences FROM lexicon WHERE strong='H0430'").fetchone()
    check.close()
    assert len(gen11) >= 7, f"Unexpected Gen 1:1 token count: {gen11}"
    assert len(jhn11) >= 12, f"Unexpected Jhn 1:1 token count: {jhn11}"
    assert logos and logos[4] > 250, f"Unexpected G3056 logos: {logos}"
    assert elohim and elohim[4] > 2000, f"Unexpected H0430 elohim: {elohim}"
    print(f"  Verified Gen 1:1 ({len(gen11)} words), Jhn 1:1 ({len(jhn11)} words), G3056={logos}, H0430={elohim}")

    db_bytes = db_path.stat().st_size
    db_sha = sha256_file(db_path)

    zip_path = DIST_DIR / ZIP_NAME
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(db_path, arcname=DB_NAME)

    zip_bytes = zip_path.stat().st_size
    zip_sha = sha256_file(zip_path)
    print(f"  DB size:  {db_bytes:,} bytes ({db_bytes / 1024 / 1024:.2f} MB), SHA-256={db_sha[:16]}...")
    print(f"  ZIP size: {zip_bytes:,} bytes ({zip_bytes / 1024 / 1024:.2f} MB), SHA-256={zip_sha[:16]}...")

    manifest = {
        "schemaVersion": 2,
        "generatedAt": built_at,
        "releaseTag": RELEASE_TAG,
        "packs": [
            {
                "id": PACK_ID,
                "version": PACK_VERSION,
                "titleId": "Paket Studi Bahasa Asli (Ibrani · Yunani · Strong's ID/EN)",
                "titleEn": "Original Language Study Pack (Hebrew · Greek · Strong's)",
                "descriptionId": "Interlinear kata demi kata Perjanjian Lama (Ibrani/Aram) & Perjanjian Baru (Yunani Koine), Leksikon Strong's berbahasa Indonesia & Inggris, analisis morfologi, dan konkordansi 66 kitab secara offline.",
                "descriptionEn": "Word-by-word Old Testament (Hebrew/Aramaic) & New Testament (Koine Greek) interlinear, complete Extended Strong's Lexicon (EN & ID), morphology analysis, and full 66-book offline concordance.",
                "bookCount": unique_books,
                "verseCount": unique_verses,
                "tokenCount": len(all_tokens),
                "lexiconCount": len(lexicon),
                "morphologyCount": len(morphology),
                "compressedBytes": zip_bytes,
                "installedBytes": db_bytes,
                "zipSha256": zip_sha,
                "dbSha256": db_sha,
                "downloadUrl": f"{RELEASE_BASE_URL}/{ZIP_NAME}",
                "attributionId": "Ibrani, Aram, Yunani, Leksikon Strong's & Morfologi dari STEPBible.org, Tyndale House Cambridge (CC BY 4.0), dengan terjemahan Bahasa Indonesia untuk SabatKu.",
                "attributionEn": "Hebrew, Aramaic, Greek, Strong's Lexicon & Morphology from STEPBible.org, Tyndale House Cambridge (CC BY 4.0).",
                "license": "CC BY 4.0",
                "sourceUrl": "https://github.com/STEPBible/STEPBible-Data",
            }
        ],
    }

    catalog_path = DIST_DIR / "bible_study_catalog.json"
    catalog_json = json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    catalog_path.write_text(catalog_json, encoding="utf-8")
    ANDROID_SEED.parent.mkdir(parents=True, exist_ok=True)
    ANDROID_SEED.write_text(catalog_json, encoding="utf-8")
    print(f"Wrote {catalog_path} and synced seed to {ANDROID_SEED}")


if __name__ == "__main__":
    build_database()
