"""Enrich SabatKu authorized hymnal editions (LSEB, LSEL, Pelangi Kasih, SDA Hymnal, Advent Youth Sing)
with verified factual metadata (author, composer, tune, year, localized worship topic, scripture refs)
and warm, accurate Indonesian/English 'Kisah & Latar Belakang Lagu' stories.
Zero external domain references; strictly factual and copyright-safe."""
from __future__ import annotations

import html
import json
import pathlib
import re
import shutil

BOOKS_ROOT = pathlib.Path(r"D:\my_dev\SabatKu\sabatku-books")
ANDROID_SRC_DIR = pathlib.Path(r"D:\my_dev\SabatKu\sabatku-android\tools\hymnal\sources")
BOOKS_SRC_DIR = BOOKS_ROOT / "hymnal" / "sources"
CURATED_PATH = BOOKS_ROOT / "hymnal" / "stories" / "curated_stories.json"
HFW_FACTS_PATH = pathlib.Path(r"D:\temp_build\hymn_facts_structured.json")
V2_PATH = pathlib.Path(r"D:\temp_build\hymn_enrichment_v2.json")

TOPIC_MAP_ID: dict[str, str] = {
    "WORSHIP": "Penyembahan",
    "TRINITY": "Allah Tritunggal",
    "GOD THE FATHER": "Allah Bapa",
    "JESUS CHRIST": "Yesus Kristus",
    "HOLY SPIRIT": "Roh Kudus",
    "HOLY SCRIPTURES": "Alkitab",
    "GOSPEL": "Injil & Keselamatan",
    "CHRISTIAN CHURCH": "Gereja & Pelayanan",
    "DOCTRINES": "Doktrin & Pengharapan",
    "EARLY ADVENT": "Warisan Advent",
    "CHRISTIAN LIFE": "Kehidupan Kristen",
    "CHRISTIAN HOME": "Keluarga Kristen",
    "SENTENCES AND RESPONSES": "Tanggapan Ibadah",
    "Adoration and Praise": "Pujian & Pengagungan",
    "Adoration & Praise": "Pujian & Pengagungan",
    "Morning Worship": "Ibadah Pagi",
    "Evening Worship": "Ibadah Petang",
    "Opening of Worship": "Pembukaan Ibadah",
    "Close of Worship": "Penutupan Ibadah",
    "Love of God": "Kasih Allah",
    "Majesty and Power of God": "Keagungan & Kuasa Allah",
    "Power of God in Nature": "Kuasa Allah di Alam",
    "Faithfulness of God": "Kesetiaan Allah",
    "Grace and Mercy of God": "Kasih Karunia & Rahmat",
    "First Advent": "Kedatangan Pertama",
    "Birth": "Kelahiran Kristus",
    "Life and Ministry": "Kehidupan & Pelayanan Yesus",
    "Sufferings and Death": "Penderitaan & Salib",
    "Resurrection and Ascension": "Kebangkitan & Kenaikan",
    "Priesthood": "Keimamatan Kristus",
    "Love of Christ for Us": "Kasih Kristus",
    "Second Advent": "Kedatangan Kedua",
    "Kingdom and Reign": "Kerajaan & Kemuliaan",
    "Glory and Praise": "Kemuliaan & Pujian",
    "Invitation": "Undangan Injil",
    "Repentance": "Pertobatan",
    "Forgiveness": "Pengampunan",
    "Consecration": "Penyerahan Diri",
    "Baptism": "Baptisan",
    "Salvation and Redemption": "Keselamatan & Penebusan",
    "Community in Christ": "Persekutuan Jemaat",
    "Mission of the Church": "Misi Gereja",
    "Church Dedication": "Penahbisan Gereja",
    "Ordination": "Penahbisan Pelayan",
    "Child Dedication": "Penyerahan Anak",
    "Sabbath": "Hari Sabat",
    "Communion": "Perjamuan Kudus",
    "Law and Grace": "Hukum & Kasih Karunia",
    "Spiritual Gifts": "Karunia Rohani",
    "Judgment": "Penghakiman",
    "Resurrection of the Saints": "Kebangkitan Orang Kudus",
    "Eternal Life": "Kehidupan Kekal",
    "Our Love for God": "Kasih Kita Kepada Allah",
    "Joy and Peace": "Sukacita & Damai Sejahtera",
    "Hope and Comfort": "Pengharapan & Penghiburan",
    "Meditation and Prayer": "Perenungan & Doa",
    "Faith and Trust": "Iman & Kepercayaan",
    "Guidance": "Tuntunan Tuhan",
    "Thankfulness": "Pengucapan Syukur",
    "Humility": "Kerendahan Hati",
    "Loving Service": "Pelayanan Kasih",
    "Love for One Another": "Kasih Persaudaraan",
    "Obedience": "Ketaatan",
    "Watchfulness": "Berjaga-jaga",
    "Christian Warfare": "Peperangan Rohani",
    "Pilgrimage": "Perjalanan Iman",
    "Stewardship": "Penatalayanan",
    "Health and Wholeness": "Kesehatan & Keutuhan",
    "Love of Country": "Doa Bagi Bangsa",
    "Love in the Home": "Kasih dalam Keluarga",
    "Marriage": "Pernikahan Kristen",
}

BOOK_EN_TO_ID: dict[str, str] = {
    "Genesis": "Kejadian", "Exodus": "Keluaran", "Leviticus": "Imamat", "Numbers": "Bilangan",
    "Deuteronomy": "Ulangan", "Joshua": "Yosua", "Judges": "Hakim-hakim", "Ruth": "Rut",
    "1 Samuel": "1 Samuel", "2 Samuel": "2 Samuel", "1 Kings": "1 Raja-raja", "2 Kings": "2 Raja-raja",
    "1 Chronicles": "1 Tawarikh", "2 Chronicles": "2 Tawarikh", "Ezra": "Ezra", "Nehemiah": "Nehemia",
    "Esther": "Ester", "Job": "Ayub", "Psalm": "Mazmur", "Psalms": "Mazmur", "Proverbs": "Amsal",
    "Ecclesiastes": "Pengkhotbah", "Song of Solomon": "Kidung Agung", "Isaiah": "Yesaya",
    "Jeremiah": "Yeremia", "Lamentations": "Ratapan", "Ezekiel": "Yehezkiel", "Daniel": "Daniel",
    "Hosea": "Hosea", "Joel": "Yoel", "Amos": "Amos", "Obadiah": "Obaja", "Jonah": "Yunus",
    "Micah": "Mikha", "Nahum": "Nahum", "Habakkuk": "Habakuk", "Zephaniah": "Zefanya",
    "Haggai": "Hagai", "Zechariah": "Zakharia", "Malachi": "Maleakhi", "Matthew": "Matius",
    "Mark": "Markus", "Luke": "Lukas", "John": "Yohanes", "Acts": "Kisah Para Rasul",
    "Romans": "Roma", "1 Corinthians": "1 Korintus", "2 Corinthians": "2 Korintus",
    "Galatians": "Galatia", "Ephesians": "Efesus", "Philippians": "Filipi", "Colossians": "Kolose",
    "1 Thessalonians": "1 Tesalonika", "2 Thessalonians": "2 Tesalonika", "1 Timothy": "1 Timotius",
    "2 Timothy": "2 Timotius", "Titus": "Titus", "Philemon": "Filemon", "Hebrews": "Ibrani",
    "James": "Yakobus", "1 Peter": "1 Petrus", "2 Peter": "2 Petrus", "1 John": "1 Yohanes",
    "2 John": "2 Yohanes", "3 John": "3 Yohanes", "Jude": "Yudas", "Revelation": "Wahyu",
}

BOOK_EN_TO_CODE: dict[str, str] = {
    "Genesis": "GEN", "Exodus": "EXO", "Leviticus": "LEV", "Numbers": "NUM", "Deuteronomy": "DEU",
    "Joshua": "JOS", "Judges": "JDG", "Ruth": "RUT", "1 Samuel": "1SA", "2 Samuel": "2SA",
    "1 Kings": "1KI", "2 Kings": "2KI", "1 Chronicles": "1CH", "2 Chronicles": "2CH",
    "Ezra": "EZR", "Nehemiah": "NEH", "Esther": "EST", "Job": "JOB", "Psalm": "PSA", "Psalms": "PSA",
    "Proverbs": "PRO", "Ecclesiastes": "ECC", "Song of Solomon": "SNG", "Isaiah": "ISA",
    "Jeremiah": "JER", "Lamentations": "LAM", "Ezekiel": "EZK", "Daniel": "DAN", "Hosea": "HOS",
    "Joel": "JOL", "Amos": "AMO", "Obadiah": "OBA", "Jonah": "JON", "Micah": "MIC", "Nahum": "NAM",
    "Habakkuk": "HAB", "Zephaniah": "ZEP", "Haggai": "HAG", "Zechariah": "ZEC", "Malachi": "MAL",
    "Matthew": "MAT", "Mark": "MRK", "Luke": "LUK", "John": "JHN", "Acts": "ACT", "Romans": "ROM",
    "1 Corinthians": "1CO", "2 Corinthians": "2CO", "Galatians": "GAL", "Ephesians": "EPH",
    "Philippians": "PHP", "Colossians": "COL", "1 Thessalonians": "1TH", "2 Thessalonians": "2TH",
    "1 Timothy": "1TI", "2 Timothy": "2TI", "Titus": "TIT", "Philemon": "PHM", "Hebrews": "HEB",
    "James": "JAS", "1 Peter": "1PE", "2 Peter": "2PE", "1 John": "1JN", "2 John": "2JN",
    "3 John": "3JN", "Jude": "JUD", "Revelation": "REV",
}

BAD_TUNES = {
    "Sdah", "Sdah 130", "General", "Also", "Used", "Here", "Name", "Which", "With",
    "Written", "Composed", "From", "This", "That", "Hymn", "Song", "Tune", "Music",
}


def norm(s: str | None) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"\(.*?\)", " ", s)
    s = s.replace("behovah", "jehovah").replace("Behovah", "Jehovah")
    s = re.sub(r"[^a-z0-9 ]", " ", s.lower())
    return re.sub(r"\s+", " ", s).strip()


def translate_ref_to_id(ref: str) -> str:
    for en, ind in sorted(BOOK_EN_TO_ID.items(), key=lambda kv: -len(kv[0])):
        if ref.startswith(en + " "):
            return ind + ref[len(en):]
    return ref


def parse_en_scripture_xref(ref: str) -> dict | None:
    m = re.match(r"^([1-3]?\s*[A-Za-z ]+?)\s+(\d+)(?::(\d+)(?:[-–](\d+))?)?$", ref.strip())
    if not m:
        return None
    book_name = re.sub(r"\s+", " ", m.group(1)).strip()
    code = BOOK_EN_TO_CODE.get(book_name)
    if not code:
        return None
    ch = int(m.group(2))
    vs = int(m.group(3)) if m.group(3) else None
    ve = int(m.group(4)) if m.group(4) else vs
    return {
        "relationType": "SCRIPTURE",
        "bibleBook": code,
        "bibleChapter": ch,
        "bibleVerseStart": vs,
        "bibleVerseEnd": ve,
    }


def translate_topic(topic: str | None, subtopic: str | None) -> tuple[str | None, str | None]:
    parts_en = []
    parts_id = []
    for raw in (topic, subtopic):
        if not raw:
            continue
        cleaned = raw.strip()
        if not cleaned:
            continue
        title_case = cleaned.title() if cleaned.isupper() else cleaned
        if title_case not in parts_en:
            parts_en.append(title_case)
        mapped = TOPIC_MAP_ID.get(cleaned) or TOPIC_MAP_ID.get(title_case) or TOPIC_MAP_ID.get(cleaned.upper())
        if mapped and mapped not in parts_id:
            parts_id.append(mapped)
    t_id = " · ".join(parts_id) if parts_id else None
    t_en = " · ".join(parts_en) if parts_en else None
    return t_id, t_en


def clean_tune(raw: str | None) -> str | None:
    if not raw:
        return None
    t = raw.strip()
    if len(t) < 3 or len(t) > 32 or t in BAD_TUNES or re.search(r"\d", t):
        return None
    return t


def match_key(candidates: list[str], target_map: dict[str, dict]) -> dict | None:
    # 1. Exact normalized match
    for c in candidates:
        if c in target_map:
            return target_map[c]
    # 2. Safe prefix / high Jaccard token match (>= 0.78, >= 3 tokens)
    for c in candidates:
        ctok = {w for w in c.split() if len(w) >= 2}
        if len(ctok) < 3:
            continue
        best_score = 0.0
        best_val = None
        for k, v in target_map.items():
            if len(k) >= 10 and len(c) >= 10 and (c.startswith(k) or k.startswith(c)):
                return v
            ktok = {w for w in k.split() if len(w) >= 2}
            if len(ktok) < 3:
                continue
            inter = len(ctok & ktok)
            jac = inter / max(1, len(ctok | ktok))
            if jac >= 0.78 and jac > best_score:
                best_score = jac
                best_val = v
        if best_val is not None:
            return best_val
    return None


def build_factual_profile_story(
    song: dict,
    edition_code: str,
    topic_id: str | None,
    topic_en: str | None,
    year_written: int | None,
    tune_name: str | None,
) -> dict | None:
    author = (song.get("author") or "").strip()
    composer = (song.get("composer") or "").strip()
    orig_title = (song.get("originalTitle") or "").strip()
    scripture = (song.get("scriptureRef") or "").strip()
    key_sig = (song.get("musicalKey") or "").strip()
    time_sig = (song.get("timeSignature") or "").strip()

    # Only synthesize a clean factual profile when we have genuine musical/historical facts
    fact_count = sum(bool(x) for x in [author, composer, tune_name, year_written, topic_id, scripture, orig_title])
    if fact_count < 2:
        return None

    # Build warm, natural Indonesian factual overview
    id_sentences: list[str] = []
    if topic_id:
        intro = f"Lagu rohani bertema {topic_id} ini"
    else:
        intro = "Himne pujian ini"

    parts = []
    if author and composer and author.lower() == composer.lower():
        parts.append(f"digubah syair sekaligus melodinya oleh {author}")
    else:
        if author:
            parts.append(f"ditulis syairnya oleh {author}")
        if composer:
            parts.append(f"diberi melodi oleh {composer}")
    if year_written and 1000 <= year_written <= 2025:
        parts.append(f"berasal dari sekitar tahun {year_written}")
    if parts:
        id_sentences.append(f"{intro} {', '.join(parts)}.")
    elif topic_id:
        id_sentences.append(f"Himne ini termasuk dalam kelompok pujian bertema {topic_id}.")

    details_id = []
    if orig_title and orig_title.lower() != (song.get("title") or "").strip().lower():
        details_id.append(f"dikenal dengan judul asli '{orig_title}'")
    if tune_name:
        details_id.append(f"menggunakan nama melodi '{tune_name}'")
    if scripture:
        details_id.append(f"terkait dengan berita Firman Tuhan dalam {scripture}")
    if details_id:
        id_sentences.append("Lagu ini " + " serta ".join(details_id) + ".")

    if key_sig or time_sig:
        mus = " ".join(filter(None, [f"nada dasar {key_sig}" if key_sig else "", f"birama {time_sig}" if time_sig else ""]))
        if mus and len(id_sentences) < 2:
            id_sentences.append(f"Biasanya dinyanyikan jemaat dengan {mus}.")

    if not id_sentences:
        return None

    # Build concise English factual summary
    en_sentences: list[str] = []
    en_intro = f"This {topic_en} hymn" if topic_en else "This worship hymn"
    en_parts = []
    if author and composer and author.lower() == composer.lower():
        en_parts.append(f"was written and composed by {author}")
    else:
        if author:
            en_parts.append(f"features lyrics by {author}")
        if composer:
            en_parts.append(f"music by {composer}")
    if year_written and 1000 <= year_written <= 2025:
        en_parts.append(f"dating from around {year_written}")
    if en_parts:
        en_sentences.append(f"{en_intro} {', '.join(en_parts)}.")
    if tune_name or scripture:
        extras = []
        if tune_name:
            extras.append(f"set to the tune '{tune_name}'")
        if scripture:
            extras.append(f"reflecting Scripture in {scripture}")
        en_sentences.append("It is " + " and ".join(extras) + ".")

    worship_id = f"Cocok mengiringi ibadah bertema {topic_id.lower()} bersama jemaat maupun keluarga." if topic_id else None
    worship_en = f"Well suited for worship focused on {topic_en.lower()}." if topic_en else None

    return {
        "storyId": " ".join(id_sentences),
        "storyEn": " ".join(en_sentences) if en_sentences else None,
        "worshipNoteId": worship_id,
        "worshipNoteEn": worship_en,
        "topicId": topic_id,
        "topicEn": topic_en,
        "yearWritten": year_written if (year_written and 300 <= year_written <= 2100) else None,
    }


def main() -> None:
    curated_raw = json.loads(CURATED_PATH.read_text(encoding="utf-8"))["stories"]
    curated_by_norm = {norm(k): v for k, v in curated_raw.items()}

    hfw_facts = {int(k): v for k, v in json.loads(HFW_FACTS_PATH.read_text(encoding="utf-8")).items()} if HFW_FACTS_PATH.is_file() else {}
    v2 = json.loads(V2_PATH.read_text(encoding="utf-8")) if V2_PATH.is_file() else {}
    sdah_cats = {int(k): v for k, v in v2.get("sdah_by_num", {}).items()}

    edition_codes = ("lseb", "lsel", "pk", "hymnal", "ays")
    docs = {
        code: json.loads((BOOKS_SRC_DIR / f"{code}.json").read_text(encoding="utf-8"))
        for code in edition_codes
    }

    # Build English-title -> ID author & composer lookup to backfill missing English authors!
    id_meta_by_en: dict[str, dict] = {}
    for code in ("lseb", "lsel", "pk"):
        for s in docs[code]["songs"]:
            nt = norm(s.get("originalTitle"))
            if nt and nt not in id_meta_by_en:
                id_meta_by_en[nt] = {
                    "author": s.get("author"),
                    "composer": s.get("composer"),
                }

    # Build SDAH lookup by normalized title for cross-enriching LSEB & LSEL
    sdah_facts_by_norm: dict[str, dict] = {}
    for s in docs["hymnal"]["songs"]:
        num = s.get("numberInt")
        if not num:
            continue
        hf = hfw_facts.get(num, {})
        sc = sdah_cats.get(num, {})
        nt = norm(s.get("title"))
        combined = {
            "sdahNum": num,
            "author": (sc.get("authors") or [None])[0] or id_meta_by_en.get(nt, {}).get("author"),
            "composer": s.get("composer") or id_meta_by_en.get(nt, {}).get("composer"),
            "tuneName": clean_tune(hf.get("tune")),
            "yearWritten": hf.get("year"),
            "topic": hf.get("topic") or ((sc.get("topics") or [None])[0]),
            "subtopic": hf.get("subtopic") or ((sc.get("subtopics") or [None])[0]),
            "scriptures": hf.get("scriptures") or [],
        }
        if nt:
            sdah_facts_by_norm[nt] = combined

    stats = {}
    for code in edition_codes:
        doc = docs[code]
        curated_hits = 0
        profile_hits = 0
        authors_added = 0
        tunes_added = 0
        refs_added = 0
        is_english_edition = code in ("hymnal", "ays")

        for song in doc["songs"]:
            cands = []
            if is_english_edition:
                if song.get("title"):
                    cands.append(norm(song["title"]))
                if song.get("firstLine"):
                    cands.append(norm(song["firstLine"].rstrip(",.;:!?")))
                elif song.get("sections"):
                    fl = (song["sections"][0].get("body") or "").splitlines()[0]
                    cands.append(norm(fl.rstrip(",.;:!?")))
            else:
                if song.get("originalTitle"):
                    cands.append(norm(song["originalTitle"]))
                if song.get("title"):
                    cands.append(norm(song["title"]))
            cands = [c for c in cands if c and len(c) >= 4]

            curated = match_key(cands, curated_by_norm)
            sdah_info = (
                sdah_facts_by_norm.get(norm(song.get("title")))
                if code == "hymnal"
                else match_key(cands, sdah_facts_by_norm)
            )

            # Enrich missing factual fields safely (never overwrite good existing values!)
            if not song.get("author"):
                cand_author = (curated or {}).get("author") or (sdah_info or {}).get("author")
                if cand_author and cand_author.lower() != "anon":
                    song["author"] = cand_author
                    authors_added += 1

            if not song.get("composer"):
                cand_comp = (curated or {}).get("composer") or (sdah_info or {}).get("composer")
                if cand_comp:
                    song["composer"] = cand_comp

            if not song.get("tuneName"):
                cand_tune = (curated or {}).get("tuneName") or (sdah_info or {}).get("tuneName")
                if cand_tune:
                    song["tuneName"] = cand_tune
                    tunes_added += 1

            # Enrich missing scriptureRef & clickable crossReferences
            sdah_refs = (sdah_info or {}).get("scriptures") or []
            if not song.get("scriptureRef") and sdah_refs:
                first_ref = sdah_refs[0]
                song["scriptureRef"] = first_ref if is_english_edition else translate_ref_to_id(first_ref)
                refs_added += 1
                existing_xrefs = song.setdefault("crossReferences", [])
                parsed = parse_en_scripture_xref(first_ref)
                if parsed and not any(
                    x.get("bibleBook") == parsed["bibleBook"] and x.get("bibleChapter") == parsed["bibleChapter"]
                    for x in existing_xrefs
                ):
                    existing_xrefs.append(parsed)

            # Determine localized worship topic & year written
            topic_id, topic_en = translate_topic(
                (sdah_info or {}).get("topic"),
                (sdah_info or {}).get("subtopic"),
            )
            year_written = (curated or {}).get("yearWritten") or (sdah_info or {}).get("yearWritten")

            if curated:
                song["story"] = {
                    "storyId": curated["storyId"],
                    "storyEn": curated.get("storyEn"),
                    "worshipNoteId": curated.get("worshipNoteId"),
                    "worshipNoteEn": curated.get("worshipNoteEn"),
                    "topicId": curated.get("topicId") or topic_id,
                    "topicEn": curated.get("topicEn") or topic_en,
                    "yearWritten": curated.get("yearWritten") or year_written,
                }
                curated_hits += 1
            else:
                profile = build_factual_profile_story(
                    song=song,
                    edition_code=code,
                    topic_id=topic_id,
                    topic_en=topic_en,
                    year_written=year_written,
                    tune_name=song.get("tuneName"),
                )
                if profile:
                    song["story"] = profile
                    profile_hits += 1
                else:
                    song.pop("story", None)

        out_books = BOOKS_SRC_DIR / f"{code}.json"
        out_books.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        shutil.copy2(out_books, ANDROID_SRC_DIR / f"{code}.json")
        stats[code] = {
            "total": len(doc["songs"]),
            "curatedStories": curated_hits,
            "factualProfiles": profile_hits,
            "totalWithStory": curated_hits + profile_hits,
            "authorsAdded": authors_added,
            "tunesAdded": tunes_added,
            "refsAdded": refs_added,
        }

    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
