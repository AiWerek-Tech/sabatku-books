#!/usr/bin/env python3
"""
Translates STEPBible CC BY 4.0 Strong's Lexicon (TBESG/TBESH) glosses, full definitions,
and high-frequency interlinear token glosses from English into scholarly Indonesian.

Caches all progress incrementally to JSON files in `sabatku-books/.cache/stepbible/` so
the pipeline is resumable, deterministic, and reused by `build-study-pack-release.py`.
"""

from __future__ import annotations

import concurrent.futures
import json
import random
import re
import sqlite3
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT_BOOKS = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT_BOOKS / ".cache" / "stepbible"
DB_PATH = ROOT_BOOKS / "bibles" / "study-dist" / "study-original.db"

LEXICON_GLOSS_CACHE = CACHE_DIR / "lexicon_gloss_id.json"
LEXICON_MEANING_CACHE = CACHE_DIR / "lexicon_meaning_id.json"
TOKEN_GLOSS_CACHE = CACHE_DIR / "token_gloss_id.json"

# Curated biblical-theological Indonesian glosses for the highest-impact Strong's entries
# so key theological & grammatical terms always match standard Indonesian Bible (TB/LAI) terminology.
CURATED_STRONG_GLOSS_ID: dict[str, str] = {
    "G0025": "mengasihi (agapao)",
    "G0026": "kasih (agape)",
    "G0032": "malaikat / utusan",
    "G0040": "kudus / suci",
    "G0080": "saudara",
    "G0165": "kekekalan / zaman",
    "G0166": "kekal",
    "G0225": "kebenaran (aletheia)",
    "G0266": "dosa",
    "G0281": "amin / sesungguhnya",
    "G0444": "manusia",
    "G0652": "rasul / utusan",
    "G0846": "ia / dia / itu sendiri",
    "G0907": "membaptis",
    "G0908": "baptisan",
    "G0910": "Pembaptis",
    "G0932": "kerajaan",
    "G0935": "raja",
    "G1093": "bumi / tanah",
    "G1096": "menjadi / terjadi",
    "G1161": "tetapi / lalu / maka",
    "G1242": "perjanjian",
    "G1342": "benar / adil",
    "G1343": "kebenaran / pembenaran",
    "G1391": "kemuliaan",
    "G1411": "kuasa / mukjizat",
    "G1473": "aku / saya",
    "G1510": "adalah / ada",
    "G1515": "damai sejahtera",
    "G1519": "ke dalam / kepada / untuk",
    "G1537": "dari / keluar dari",
    "G1565": "itu (tersebut)",
    "G1577": "jemaat / gereja",
    "G1680": "pengharapan",
    "G1722": "di / dalam / di antara",
    "G1909": "di atas / pada / atas",
    "G2048": "padang gurun / sunyi",
    "G2064": "datang / pergi",
    "G2097": "memberitakan Injil",
    "G2098": "Injil / kabar baik",
    "G2192": "mempunyai / memiliki",
    "G2222": "hidup / kehidupan",
    "G2250": "hari",
    "G2316": "Allah",
    "G2424": "Yesus",
    "G2449": "Yudea",
    "G2491": "Yohanes",
    "G2532": "dan / juga / bahkan",
    "G2588": "hati",
    "G2784": "memberitakan / berkhotbah",
    "G2889": "dunia",
    "G2962": "Tuhan / Tuan",
    "G3004": "berkata / berfirman",
    "G3056": "Firman / perkataan",
    "G3101": "murid",
    "G3326": "bersama / sesudah",
    "G3340": "bertobat",
    "G3341": "pertobatan",
    "G3551": "hukum Taurat",
    "G3588": "itu / sang (kata sandang)",
    "G3739": "yang / siapa",
    "G3754": "bahwa / karena",
    "G3756": "tidak / bukan",
    "G3772": "surga / langit",
    "G3778": "ini",
    "G3854": "datang / tampil",
    "G3956": "semua / segala",
    "G3962": "Bapa / ayah",
    "G4100": "percaya / beriman",
    "G4102": "iman / kesetiaan",
    "G4151": "Roh / angin / napas",
    "G4314": "kepada / terhadap / bersama",
    "G4396": "nabi",
    "G4521": "Sabat",
    "G4561": "daging",
    "G4716": "salib",
    "G4982": "menyelamatkan",
    "G4990": "Juruselamat",
    "G4991": "keselamatan",
    "G5207": "Anak / putra",
    "G5457": "terang / cahaya",
    "G5485": "kasih karunia",
    "G5547": "Kristus / Mesias",
    "G5590": "jiwa / nyawa",
    "H0120": "manusia / Adam",
    "H0136": "Tuhan (Adonai)",
    "H0410": "Allah (El)",
    "H0413": "kepada / menuju",
    "H0430": "Allah (Elohim)",
    "H0559": "berkata / berfirman",
    "H0776": "bumi / negeri / tanah",
    "H0834": "yang / bahwa",
    "H0853": "(penanda objek langsung)",
    "H1121": "anak laki-laki / bani",
    "H1254": "menciptakan",
    "H1285": "perjanjian",
    "H1697": "firman / perkataan / perkara",
    "H1732": "Daud",
    "H1961": "menjadi / ada",
    "H2416": "hidup / kehidupan",
    "H2617": "kasih setia / kemurahan",
    "H3068": "TUHAN (YHWH)",
    "H3117": "hari",
    "H3389": "Yerusalem",
    "H3444": "keselamatan",
    "H3478": "Israel",
    "H3588": "karena / bahwa / sesungguhnya",
    "H3605": "semua / seluruh / segala",
    "H3722": "mengadakan pendamaian",
    "H3808": "tidak / jangan",
    "H3820": "hati",
    "H430": "Allah (Elohim)",
    "H4428": "raja",
    "H4720": "tempat kudus",
    "H4872": "Musa",
    "H5315": "jiwa / nyawa / makhluk hidup",
    "H5921": "di atas / pada / mengenai",
    "H5971": "bangsa / umat",
    "H6664": "kebenaran / keadilan",
    "H6666": "kebenaran / keadilan",
    "H6944": "kekudusan / kudus",
    "H7225": "permulaan / awal",
    "H7307": "Roh / angin / napas",
    "H7676": "Sabat",
    "H7965": "damai sejahtera (syalom)",
    "H8064": "langit / surga",
    "H8451": "Taurat / hukum / pengajaran",
}

CURATED_TOKEN_GLOSS_ID: dict[str, str] = {
    "the": "itu",
    "<the>": "itu",
    "[the]": "itu",
    "and": "dan",
    "And": "Dan",
    "in": "di dalam",
    "In": "Di dalam",
    "of": "dari",
    "to": "kepada",
    "for": "untuk",
    "from": "dari",
    "with": "dengan",
    "on": "pada",
    "upon": "di atas",
    "into": "ke dalam",
    "by": "oleh",
    "not": "tidak",
    "but": "tetapi",
    "then": "lalu",
    "that": "bahwa",
    "who": "yang",
    "which": "yang",
    "this": "ini",
    "these": "ini",
    "those": "itu",
    "he": "ia",
    "He": "Ia",
    "him": "dia",
    "his": "miliknya",
    "His": "Milik-Nya",
    "they": "mereka",
    "them": "mereka",
    "their": "milik mereka",
    "you": "kamu",
    "your": "milikmu",
    "I": "Aku",
    "me": "aku",
    "my": "milikku",
    "we": "kita",
    "us": "kita",
    "our": "milik kita",
    "is": "adalah",
    "was": "adalah",
    "are": "adalah",
    "were": "adalah",
    "be": "menjadi",
    "all": "semua",
    "God": "Allah",
    "of God": "dari Allah",
    "LORD": "TUHAN",
    "Lord": "Tuhan",
    "Jesus": "Yesus",
    "Christ": "Kristus",
    "Spirit": "Roh",
    "Word": "Firman",
    "John": "Yohanes",
    "Baptist": "Pembaptis",
    "Judea": "Yudea",
    "of Judea": "di Yudea",
    "Jerusalem": "Yerusalem",
    "Israel": "Israel",
    "Moses": "Musa",
    "David": "Daud",
    "Abraham": "Abraham",
    "Sabbath": "Sabat",
    "wilderness": "padang gurun",
    "preaching": "memberitakan",
    "comes": "datang",
    "came": "datang",
    "days": "hari-hari",
    "day": "hari",
    "beginning": "mulanya",
    "In [the]": "Pada",
    "heaven": "surga",
    "earth": "bumi",
    "king": "raja",
    "kingdom": "kerajaan",
    "son": "anak",
    "Son": "Anak",
    "father": "bapa",
    "Father": "Bapa",
    "people": "umat",
    "man": "manusia",
    "men": "orang-orang",
    "said": "berkata",
    "saying": "berkata",
    "grace": "kasih karunia",
    "faith": "iman",
    "love": "kasih",
    "peace": "damai sejahtera",
    "truth": "kebenaran",
    "life": "kehidupan",
    "light": "terang",
    "sin": "dosa",
    "law": "hukum Taurat",
    "gospel": "Injil",
    "church": "jemaat",
    "salvation": "keselamatan",
    "covenant": "perjanjian",
    "prophet": "nabi",
    "disciples": "murid-murid",
    "heart": "hati",
    "soul": "jiwa",
    "glory": "kemuliaan",
    "power": "kuasa",
    "righteousness": "kebenaran",
    "[Obj.]": "(objek)",
}

INDENT_RE = re.compile(r"^(__+)", re.MULTILINE)
DUP_SLASH_RE = re.compile(r"\s*/\s*")


def clean_stepbible_markup(text: str) -> str:
    """Normalizes STEPBible double-underscore markers (__I., __1., __(a)) into clean bullets/indentation."""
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


def pre_expand_lexicon_abbrevs(text: str) -> str:
    """Expands cryptic Abbott-Smith/BDB English abbreviations so Indonesian translation is natural."""
    s = clean_stepbible_markup(text)
    replacements = [
        (r"\bprep\.?(?=[,\s])", "preposition"),
        (r"\bconj\.?(?=[,\s])", "conjunction"),
        (r"\badv\.?(?=[,\s])", "adverb"),
        (r"\badj\.?(?=[,\s])", "adjective"),
        (r"\bpron\.?(?=[,\s])", "pronoun"),
        (r"\bdemonstr\.", "demonstrative"),
        (r"\bindecl\.", "indeclinable"),
        (r"\bpass\.", "passive"),
        (r"\bmid\.", "middle"),
        (r"\bact\.", "active"),
        (r"\bimpf\.", "imperfect"),
        (r"\baor\.", "aorist"),
        (r"\bperf\.", "perfect"),
        (r"\bfut\.", "future"),
        (r"\bpl\.", "plural"),
        (r"\bsg\.", "singular"),
        (r"\bmasc\.", "masculine"),
        (r"\bfem\.", "feminine"),
        (r"\bneut\.", "neuter"),
        (r"\bgen\.", "genitive"),
        (r"\bdat\.", "dative"),
        (r"\bacc\.", "accusative"),
        (r"\bnom\.", "nominative"),
        (r"\bvoc\.", "vocative"),
        (r"\babl\.", "ablative"),
        (r"\btrop\.", "figuratively"),
        (r"\bmetaph\.", "metaphorically"),
        (r"\bin late Gk\.", "in late Greek"),
        (r"\bin cl\.", "in classical Greek"),
        (r"\bGk\.", "Greek"),
        (r"\bHeb\.", "Hebrew"),
        (r"\bAram\.", "Aramaic"),
        (r"\bLat\.", "Latin"),
        (r"\bin NT\b", "in the New Testament"),
        (r"\bin OT\b", "in the Old Testament"),
        (r"\bof all in NT\b", "of all in the New Testament"),
        (r"\bcf\.", "compare"),
    ]
    for pat, repl in replacements:
        s = re.sub(pat, repl, s)
    return s


def post_clean_gloss_id(raw: str) -> str:
    s = raw.strip()
    if "/" in s:
        parts = [p.strip() for p in DUP_SLASH_RE.split(s) if p.strip()]
        seen: set[str] = set()
        deduped: list[str] = []
        for p in parts:
            key = p.lower()
            if key not in seen:
                seen.add(key)
                deduped.append(p)
        s = "/".join(deduped)
    return s


def translate_text_gtx(text: str, retries: int = 5) -> str:
    url = "https://translate.googleapis.com/translate_a/single"
    payload = urllib.parse.urlencode(
        {
            "client": "gtx",
            "sl": "en",
            "tl": "id",
            "dt": "t",
            "q": text,
        }
    ).encode("utf-8")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
    }
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=25) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return "".join(seg[0] for seg in (data[0] or []) if seg and seg[0])
        except Exception as e:
            wait = min(18.0, (1.5 ** (attempt + 1)) + random.uniform(0.2, 0.9))
            if attempt == retries - 1:
                raise e
            time.sleep(wait)
    return text


def translate_short_batch(items: list[str]) -> dict[str, str]:
    """Translates a batch of short single-line strings using newline separation."""
    if not items:
        return {}
    # Replace any embedded newlines so line count matches 1:1
    cleaned = [it.replace("\n", " ").replace("\r", " ").strip() for it in items]
    joined = "\n".join(cleaned)
    translated = translate_text_gtx(joined)
    out_lines = [ln.strip() for ln in translated.splitlines()]
    if len(out_lines) == len(items):
        return {orig: post_clean_gloss_id(tr) for orig, tr in zip(items, out_lines)}
    # Fallback: split batch in half if line count drifted
    if len(items) == 1:
        return {items[0]: post_clean_gloss_id(translated.strip())}
    mid = len(items) // 2
    res = translate_short_batch(items[:mid])
    res.update(translate_short_batch(items[mid:]))
    return res


def translate_long_definition(raw_meaning: str) -> str:
    """Translates a multi-line lexicon meaning safely by chunking long texts."""
    prepared = pre_expand_lexicon_abbrevs(raw_meaning)
    if len(prepared) <= 2800:
        return translate_text_gtx(prepared).strip()
    chunks: list[str] = []
    cur: list[str] = []
    cur_len = 0
    for ln in prepared.splitlines():
        if cur and cur_len + len(ln) + 1 > 2600:
            chunks.append("\n".join(cur))
            cur = [ln]
            cur_len = len(ln)
        else:
            cur.append(ln)
            cur_len += len(ln) + 1
    if cur:
        chunks.append("\n".join(cur))
    out_chunks = [translate_text_gtx(ch).strip() for ch in chunks]
    return "\n".join(out_chunks)


def translate_meaning_batch(pairs: list[tuple[str, str]]) -> dict[str, str]:
    """Translates multiple short/medium lexicon definitions in one request via sentinel markers."""
    if not pairs:
        return {}
    if len(pairs) == 1:
        k, txt = pairs[0]
        return {k: translate_long_definition(txt)}

    # Use numeric bracket markers that survive translation intact
    parts = []
    for idx, (_, txt) in enumerate(pairs):
        parts.append(f"[[#{idx}#]]\n{pre_expand_lexicon_abbrevs(txt)}")
    joined = "\n".join(parts)
    translated = translate_text_gtx(joined)

    # Parse back by marker
    marker_re = re.compile(r"\[\[\s*#\s*(\d+)\s*#\s*\]\]")
    matches = list(marker_re.finditer(translated))
    if len(matches) == len(pairs):
        result: dict[str, str] = {}
        ok = True
        for i, m in enumerate(matches):
            idx = int(m.group(1))
            if idx != i:
                ok = False
                break
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(translated)
            result[pairs[i][0]] = translated[start:end].strip()
        if ok:
            return result

    # Fallback: split in half
    mid = len(pairs) // 2
    res = translate_meaning_batch(pairs[:mid])
    res.update(translate_meaning_batch(pairs[mid:]))
    return res


def load_cache(path: Path) -> dict[str, str]:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def save_cache(path: Path, data: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=None), encoding="utf-8")
    tmp.replace(path)


def run_short_batches(
    label: str,
    missing: list[str],
    cache: dict[str, str],
    cache_path: Path,
    max_chars: int = 1800,
    max_items: int = 80,
    workers: int = 6,
) -> None:
    if not missing:
        print(f"[{label}] Already 100% cached ({len(cache)} entries).")
        return
    batches: list[list[str]] = []
    cur: list[str] = []
    cur_len = 0
    for item in missing:
        if cur and (cur_len + len(item) + 1 > max_chars or len(cur) >= max_items):
            batches.append(cur)
            cur = [item]
            cur_len = len(item)
        else:
            cur.append(item)
            cur_len += len(item) + 1
    if cur:
        batches.append(cur)

    print(f"[{label}] Translating {len(missing)} strings in {len(batches)} batches ({workers} workers)...")
    lock = threading.Lock()
    done_batches = 0
    done_items = 0
    t0 = time.time()

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(translate_short_batch, b): b for b in batches}
        for fut in concurrent.futures.as_completed(futs):
            try:
                res = fut.result()
                with lock:
                    cache.update(res)
                    done_batches += 1
                    done_items += len(res)
                    if done_batches % 20 == 0 or done_batches == len(batches):
                        save_cache(cache_path, cache)
                        elapsed = time.time() - t0
                        print(f"[{label}] {done_batches}/{len(batches)} batches ({done_items}/{len(missing)}) in {elapsed:.1f}s")
            except Exception as exc:
                print(f"[{label}] Batch error (will remain resumable): {exc}", file=sys.stderr)
    save_cache(cache_path, cache)


def run_meaning_batches(
    missing: list[tuple[str, str]],
    cache: dict[str, str],
    cache_path: Path,
    max_chars: int = 2400,
    max_items: int = 12,
    workers: int = 6,
) -> None:
    if not missing:
        print(f"[lexicon_meaning] Already 100% cached ({len(cache)} entries).")
        return
    batches: list[list[tuple[str, str]]] = []
    cur: list[tuple[str, str]] = []
    cur_len = 0
    for strong, meaning in missing:
        m_len = len(meaning)
        if m_len > 1400:
            if cur:
                batches.append(cur)
                cur = []
                cur_len = 0
            batches.append([(strong, meaning)])
            continue
        if cur and (cur_len + m_len + 16 > max_chars or len(cur) >= max_items):
            batches.append(cur)
            cur = [(strong, meaning)]
            cur_len = m_len
        else:
            cur.append((strong, meaning))
            cur_len += m_len + 16
    if cur:
        batches.append(cur)

    print(f"[lexicon_meaning] Translating {len(missing)} entries in {len(batches)} batches ({workers} workers)...")
    lock = threading.Lock()
    done_batches = 0
    done_items = 0
    t0 = time.time()

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futs = {pool.submit(translate_meaning_batch, b): b for b in batches}
        for fut in concurrent.futures.as_completed(futs):
            try:
                res = fut.result()
                with lock:
                    cache.update(res)
                    done_batches += 1
                    done_items += len(res)
                    if done_batches % 40 == 0 or done_batches == len(batches):
                        save_cache(cache_path, cache)
                        elapsed = time.time() - t0
                        print(f"[lexicon_meaning] {done_batches}/{len(batches)} batches ({done_items}/{len(missing)}) in {elapsed:.1f}s")
            except Exception as exc:
                print(f"[lexicon_meaning] Batch error (resumable): {exc}", file=sys.stderr)
    save_cache(cache_path, cache)


def main() -> None:
    if not DB_PATH.is_file():
        raise SystemExit(f"Database not found: {DB_PATH}")
    con = sqlite3.connect(str(DB_PATH))
    cur = con.cursor()

    # 1. Lexicon glosses (all 13,138 distinct glosses covering all 19,570 Strong's entries)
    lex_gloss_cache = load_cache(LEXICON_GLOSS_CACHE)
    distinct_lex_glosses = [
        r[0] for r in cur.execute("SELECT DISTINCT gloss FROM lexicon WHERE gloss != '' ORDER BY gloss")
    ]
    missing_lex_glosses = [g for g in distinct_lex_glosses if g not in lex_gloss_cache]
    run_short_batches("lexicon_gloss", missing_lex_glosses, lex_gloss_cache, LEXICON_GLOSS_CACHE, workers=6)

    # 2. Top 15,000 most frequent token glosses (~80% of all 442,735 Bible word occurrences;
    # remaining rare tokens inherit their Strong's lexicon gloss_id cleanly)
    tok_gloss_cache = load_cache(TOKEN_GLOSS_CACHE)
    for k, v in CURATED_TOKEN_GLOSS_ID.items():
        tok_gloss_cache[k] = v
    top_token_glosses = [
        r[0]
        for r in cur.execute(
            "SELECT gloss FROM tokens WHERE gloss != '' GROUP BY gloss ORDER BY COUNT(*) DESC LIMIT 15000"
        )
    ]
    missing_tok_glosses = [g for g in top_token_glosses if g not in tok_gloss_cache and g not in lex_gloss_cache]
    run_short_batches("token_gloss", missing_tok_glosses, tok_gloss_cache, TOKEN_GLOSS_CACHE, workers=6)

    # 3. All active Strong's lexicon definitions (occurrences >= 1 first, then remaining)
    lex_meaning_cache = load_cache(LEXICON_MEANING_CACHE)
    lex_rows = cur.execute(
        "SELECT strong, meaning FROM lexicon WHERE meaning != '' ORDER BY occurrences DESC, strong ASC"
    ).fetchall()
    missing_meanings = [(s, m) for s, m in lex_rows if s not in lex_meaning_cache]
    run_meaning_batches(missing_meanings, lex_meaning_cache, LEXICON_MEANING_CACHE, workers=6)

    print(
        f"DONE! Cached: lexicon_gloss={len(lex_gloss_cache)}, "
        f"token_gloss={len(tok_gloss_cache)}, lexicon_meaning={len(lex_meaning_cache)}"
    )


if __name__ == "__main__":
    main()
