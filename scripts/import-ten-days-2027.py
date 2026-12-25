#!/usr/bin/env python3
"""
Converts the audited 17-part Ten Days of Prayer 2027 DOCX packages (ID & EN)
into SabatKu Week of Prayer (WOP) JSON payloads for both:
  - sabatku-android/app/src/main/assets/wop/
  - sabatku-books/annual/wop/

Usage:
  python scripts/import-ten-days-2027.py
"""

import json
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

NS = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
W = f"{{{NS['w']}}}"

SRC_ID = Path(r"D:\SABATKU-KONTEN\Pekan Doa\1O HARI BERDOA\FINAL\10-Hari-Berdoa-2027-17-Bagian-DOCX-A4")
SRC_EN = Path(r"D:\SABATKU-KONTEN\Pekan Doa\1O HARI BERDOA\2027 Ten Days of Prayer Materials (Word Files)")

ANDROID_WOP_DIR = Path(r"d:\my_dev\SabatKu\sabatku-android\app\src\main\assets\wop")
BOOKS_WOP_DIR = Path(r"d:\my_dev\SabatKu\sabatku-books\annual\wop")

RELEASE_BASE = "https://github.com/AiWerek-Tech/sabatku-books/releases/download/wop-ten-days-2027-v1"

ID_PDF_URL = f"{RELEASE_BASE}/sabatku-wop-2027-ten-days-of-prayer-id-a4.pdf"
EN_PDF_URL = f"{RELEASE_BASE}/sabatku-wop-2027-ten-days-of-prayer-en-a4.pdf"

ID_DAY_TITLES = [
    ("03-Hari-1-Kehidupan-Doa-Daniel.docx", "Kehidupan Doa Daniel", "Daniel 6:11"),
    ("04-Hari-2-Menantikan-Jawaban-Allah.docx", "Menantikan Jawaban Allah", "Daniel 9:2"),
    ("05-Hari-3-Doa-Daniel.docx", "Doa Daniel", "Daniel 9:19"),
    ("06-Hari-4-Jawaban-Allah-yang-Menakjubkan.docx", "Jawaban Allah yang Menakjubkan", "Daniel 9:25"),
    ("07-Hari-5-Kepastian-Firman-Nubuat.docx", "Kepastian Firman Nubuat", "2 Petrus 1:19"),
    ("08-Hari-6-Israel-dan-Nubuat.docx", "Israel dan Nubuat", "Matius 21:44"),
    ("09-Hari-7-Nubuat-Waktu-Terpanjang.docx", "Nubuat Waktu Terpanjang", "Daniel 8:14"),
    ("10-Hari-8-Kitab-Kecil-dalam-Nubuat.docx", "Kitab Kecil dalam Nubuat", "Daniel 12:10"),
    ("11-Hari-9-Tiga-Malaikat-pada-Akhir-Zaman.docx", "Tiga Malaikat pada Akhir Zaman", "Wahyu 14:14–16"),
    ("12-Hari-10-Segala-Sesuatu-Baru.docx", "Segala Sesuatu Baru", "Wahyu 21:4–5"),
]

EN_DAY_TITLES = [
    ("H Day 1 2027.docx", "Daniel’s Life of Prayer", "Daniel 6:10"),
    ("I Day 2, 2027.docx", "Waiting on God for Answers", "Daniel 9:2"),
    ("J Day 3, 2027.docx", "Daniel’s Prayer", "Daniel 9:19"),
    ("K Day 4, 2027.docx", "God’s Amazing Answer", "Daniel 9:25"),
    ("L Day 5, 2027.docx", "The Sure Word of Prophecy", "2 Peter 1:19"),
    ("M Day 6, 2027.docx", "Israel and Prophecy", "Matthew 21:44"),
    ("N Day 7, 2027.docx", "The Longest Time Prophecy", "Daniel 8:14"),
    ("O Day 8, 2027.docx", "The Prophetic Little Book", "Daniel 12:10"),
    ("P Day 9, 2027.docx", "Three Angels at the End", "Revelation 14:14–16"),
    ("Q Day 10, 2027.docx", "All Things New", "Revelation 21:4–5"),
]


def extract_docx_paragraphs(path: Path) -> list[tuple[str, bool, str]]:
    """Return list of (style_name, is_list_item, clean_text)."""
    with zipfile.ZipFile(path) as z:
        root = ET.fromstring(z.read("word/document.xml"))
    body = root.find("w:body", NS)
    out: list[tuple[str, bool, str]] = []
    for child in body:
        if child.tag != f"{W}p":
            continue
        parts: list[str] = []
        for elem in child.iter():
            tag = elem.tag.split("}")[-1]
            if tag == "t":
                parts.append(elem.text or "")
            elif tag in ("br", "cr", "tab"):
                parts.append(" ")
        raw = "".join(parts).replace("\u00a0", " ")
        text = re.sub(r"[ \t]+", " ", raw).strip()
        if not text:
            continue
        # Fix missing space after punctuation before www. or URL
        text = re.sub(r"([a-zA-Z])(www\.)", r"\1 \2", text)
        p_style = child.find("w:pPr/w:pStyle", NS)
        style = p_style.attrib.get(f"{W}val", "") if p_style is not None else ""
        num_pr = child.find("w:pPr/w:numPr", NS)
        is_list = (num_pr is not None) or (style.lower() == "listparagraph")
        out.append((style, is_list, text))
    return out


def strip_verse_trailing_ref(verse_text: str) -> str:
    """Remove trailing scripture reference in parentheses since scriptureRef is rendered separately."""
    cleaned = re.sub(r"\s*\([^)]+\)\.?$", "", verse_text).strip()
    return cleaned.strip("“”\"' ")


def normalize_numbered_item(text: str) -> str:
    """Normalize '01Text' or '01 Text' or '1.Text' into clean '1. Text'."""
    m = re.match(r"^0*(\d{1,2})\.?\s+(.+)$", text)
    if m:
        return f"{int(m.group(1))}. {m.group(2).strip()}"
    m2 = re.match(r"^0*(\d{1,2})\.([A-Z\u00C0-\u024F“\"])(.*)$", text)
    if m2:
        return f"{int(m2.group(1))}. {m2.group(2)}{m2.group(3).strip()}"
    return text


def parse_daily_devotional(
    path: Path,
    day_number: int,
    day_date: date,
    title: str,
    scripture_ref: str,
    lang: str,
) -> dict:
    raw_paras = extract_docx_paragraphs(path)
    texts = [t for _, _, t in raw_paras]

    # Strip running header lines ("WWW.TENDAYSOFPRAYER.ORG...", series banner, "HARI X — ..." / "DAY X—...")
    idx = 0
    while idx < len(texts):
        upper = texts[idx].upper()
        if (
            "TENDAYSOFPRAYER.ORG" in upper
            or texts[idx] in (
                "Segala Sesuatu Baru: Harapan Dimulai dari Sini",
                "Prayers and Prophecy: God’s Sure Word",
                "All Things New: Hope Starts Here",
            )
            or re.match(r"^(HARI|DAY)\s+\d+\s*[—–-]", upper)
        ):
            idx += 1
        else:
            break

    # Opening scripture verse
    scripture_verse = ""
    if idx < len(texts):
        scripture_verse = strip_verse_trailing_ref(texts[idx])
        idx += 1

    remaining = texts[idx:]

    # Locate sections: Waktu Berdoa / Prayer Time, Mendoakan Firman Allah / Praying God's Word,
    # Pokok Doa Tambahan / More Prayer Suggestions, Saran Lagu / Song Suggestions
    prayer_time_idx = next(
        (i for i, t in enumerate(remaining) if re.match(r"^(Waktu Berdoa|Prayer Time)\b", t, re.I)),
        len(remaining),
    )
    praying_word_idx = next(
        (i for i, t in enumerate(remaining) if re.match(r"^(Mendoakan Firman Allah|Praying God[’']s Word)\b", t, re.I)),
        len(remaining),
    )
    more_prayer_idx = next(
        (i for i, t in enumerate(remaining) if re.match(r"^(Pokok Doa Tambahan|More Prayer Suggestions)\b", t, re.I)),
        len(remaining),
    )
    songs_idx = next(
        (i for i, t in enumerate(remaining) if re.match(r"^(Saran Lagu|Song Suggestions)\b", t, re.I)),
        len(remaining),
    )

    body_paras: list[str] = []
    footnotes: list[str] = []

    # 1. Devotional body before Prayer Time
    for t in remaining[:prayer_time_idx]:
        if re.match(r"^[¹²³1-9]\s*Catatan penerjemah", t, re.I):
            footnotes.append(re.sub(r"^[¹²³]\s*", "1. ", t))
        else:
            body_paras.append(t)

    # 2. Praying God's Word (kept in main reading paragraphs so headings & scripture links shine!)
    if praying_word_idx < more_prayer_idx:
        for t in remaining[praying_word_idx:more_prayer_idx]:
            body_paras.append(t)

    # 3. Song Suggestions (formatted cleanly as heading + bullet card)
    if songs_idx < len(remaining):
        song_heading = remaining[songs_idx]
        song_lines = remaining[songs_idx + 1 :]
        if song_lines:
            body_paras.append(song_heading)
            body_paras.append("\n".join(f"• {line}" for line in song_lines))

    # 4. Footnotes card if any (e.g. Day 9 translator note)
    if footnotes:
        prefix = "Catatan kaki:\n" if lang == "id" else "Footnotes:\n"
        body_paras.append(prefix + "\n".join(footnotes))

    # 5. Guided Prayer Focus card: Prayer Time intro + More Prayer Suggestions
    prayer_sections: list[str] = []
    if prayer_time_idx < praying_word_idx:
        pt_block = remaining[prayer_time_idx:praying_word_idx]
        if pt_block:
            prayer_sections.append("\n".join(pt_block))
    if more_prayer_idx < songs_idx:
        mp_heading = remaining[more_prayer_idx]
        mp_items = remaining[more_prayer_idx + 1 : songs_idx]
        if mp_items:
            prayer_sections.append(mp_heading + "\n" + "\n".join(f"• {item}" for item in mp_items))

    prayer_focus = "\n\n".join(prayer_sections).strip()

    return {
        "dayNumber": day_number,
        "date": day_date.isoformat(),
        "dayLabel": f"Hari ke-{day_number}" if lang == "id" else f"Day {day_number}",
        "title": title,
        "author": "Dr. Clinton Wahlen",
        "scriptureRef": scripture_ref,
        "scriptureVerse": scripture_verse,
        "paragraphs": body_paras,
        "reflectionQuestions": [],
        "prayerFocus": prayer_focus,
        "resources": [],
    }


def parse_front_matter(path: Path, lang: str) -> dict:
    raw = extract_docx_paragraphs(path)
    texts = [t for _, _, t in raw]
    # Drop first line ("Pendahuluan" / "Introduction")
    intro_title = texts[0] if texts else ("Pendahuluan" if lang == "id" else "Introduction")
    body = texts[1:]

    about_idx = next(
        (i for i, t in enumerate(body) if re.match(r"^(Tentang Penulis|About the Author)$", t, re.I)),
        len(body),
    )

    intro_paras: list[str] = []
    bullet_buf: list[str] = []

    def flush_bullets():
        if bullet_buf:
            intro_paras.append("\n".join(bullet_buf))
            bullet_buf.clear()

    for idx_in_body, t in enumerate(body[:about_idx]):
        style, is_list, _ = raw[idx_in_body + 1]
        if t.startswith("•") or is_list:
            line = t if t.startswith("•") else f"• {t}"
            bullet_buf.append(line)
        else:
            flush_bullets()
            intro_paras.append(t)
    flush_bullets()

    author_bio_lines = body[about_idx + 1 :] if about_idx < len(body) else []
    author_bio = "\n\n".join(author_bio_lines).strip()

    return {
        "introductionTitle": intro_title,
        "introductionParagraphs": intro_paras,
        "authorBio": author_bio,
    }


def parse_supplement_entry(
    path: Path,
    day_number: int,
    day_label: str,
    title: str,
    lang: str,
    entry_date: date | None = None,
    numbered_list: bool = False,
) -> dict:
    raw = extract_docx_paragraphs(path)
    # Drop first title line if it matches/duplicates the document heading
    start_idx = 1 if raw else 0

    paragraphs: list[str] = []
    bullet_buf: list[str] = []
    list_counter = 0

    def flush_bullets():
        if bullet_buf:
            paragraphs.append("\n".join(bullet_buf))
            bullet_buf.clear()

    for idx in range(start_idx, len(raw)):
        style, is_list, text = raw[idx]
        # Preserve editorial notes cleanly as footnotes
        if re.match(r"^(Catatan penyusun naskah asli|We are still working on the updates)", text, re.I):
            flush_bullets()
            if lang == "id":
                paragraphs.append(f"Catatan kaki:\n{text}")
            else:
                paragraphs.append(f"Footnotes:\nOriginal editorial note — {text}.")
            continue

        if text.startswith("•"):
            bullet_buf.append(text)
            continue

        if is_list and numbered_list:
            flush_bullets()
            list_counter += 1
            if re.match(r"^\d+\.\s", text):
                paragraphs.append(text)
            else:
                paragraphs.append(f"{list_counter}. {text}")
            continue

        if is_list and not numbered_list:
            bullet_buf.append(f"• {text}")
            continue

        flush_bullets()
        if numbered_list and re.match(r"^0?\d{1,2}\.?(?:\s+|[A-Z\u00C0-\u024F“\"])", text):
            paragraphs.append(normalize_numbered_item(text))
        else:
            paragraphs.append(text)
    flush_bullets()

    return {
        "dayNumber": day_number,
        "date": entry_date.isoformat() if entry_date else "",
        "dayLabel": day_label,
        "title": title,
        "author": "Asosiasi Kependetaan General Conference GMAHK" if lang == "id" else "General Conference Ministerial Association",
        "scriptureRef": "",
        "scriptureVerse": "",
        "paragraphs": paragraphs,
        "reflectionQuestions": [],
        "prayerFocus": "",
        "resources": [],
    }


def build_edition(lang: str) -> tuple[dict, dict]:
    """Return (android_payload_dict, sabatku_books_package_dict)."""
    start = date(2027, 1, 6)
    end = date(2027, 1, 16)

    if lang == "id":
        fm = parse_front_matter(SRC_ID / "01-Pendahuluan.docx", "id")
        days = []
        for i, (fname, title, ref) in enumerate(ID_DAY_TITLES, start=1):
            days.append(parse_daily_devotional(SRC_ID / fname, i, start + timedelta(days=i - 1), title, ref, "id"))
        # Day 11 = Perayaan Sabat (2027-01-16)
        days.append(
            parse_supplement_entry(
                SRC_ID / "13-Perayaan-Sabat.docx",
                day_number=11,
                day_label="Perayaan Sabat",
                title="Perayaan Sabat Penutupan",
                lang="id",
                entry_date=end,
                numbered_list=False,
            )
        )
        # Entries 12-16 = Permohonan Doa Gereja Sedunia + Lampiran A-D
        days.append(
            parse_supplement_entry(
                SRC_ID / "02-Permohonan-Doa-Gereja-Sedunia.docx",
                day_number=12,
                day_label="Doa Sedunia",
                title="Permohonan Doa Gereja Sedunia",
                lang="id",
                entry_date=None,
                numbered_list=True,
            )
        )
        days.append(
            parse_supplement_entry(
                SRC_ID / "14-Lampiran-A-Panduan-bagi-Pemimpin.docx",
                day_number=13,
                day_label="Lampiran A",
                title="Panduan bagi Pemimpin",
                lang="id",
                entry_date=None,
                numbered_list=False,
            )
        )
        days.append(
            parse_supplement_entry(
                SRC_ID / "15-Lampiran-B-Janji-Alkitab.docx",
                day_number=14,
                day_label="Lampiran B",
                title="Janji Alkitab yang Dapat Kita Klaim dalam Doa",
                lang="id",
                entry_date=None,
                numbered_list=False,
            )
        )
        days.append(
            parse_supplement_entry(
                SRC_ID / "16-Lampiran-C-Malam-Doa.docx",
                day_number=15,
                day_label="Lampiran C",
                title="Malam Doa",
                lang="id",
                entry_date=None,
                numbered_list=True,
            )
        )
        days.append(
            parse_supplement_entry(
                SRC_ID / "17-Lampiran-D-Tantangan-Jangkauan.docx",
                day_number=16,
                day_label="Lampiran D",
                title="Tantangan Jangkauan untuk Sepuluh Hari Berdoa",
                lang="id",
                entry_date=None,
                numbered_list=True,
            )
        )

        edition_id = "wop-ten-days-of-prayer-2027-id"
        resources = [
            {
                "id": "tdop-2027-pdf-a4-id",
                "title": "Panduan 10 Hari Berdoa 2027 Lengkap — A4 (PDF)",
                "type": "pdf",
                "url": ID_PDF_URL,
                "language": "id",
                "offlineAllowed": True,
                "durationLabel": "44 halaman · 6,6 MB",
                "notes": "Buku panduan lengkap 17 bagian format A4 Bahasa Indonesia (terjemahan SabatKu). Dapat dibuka online atau diunduh offline.",
            },
            {
                "id": "tdop-2027-portal-id",
                "title": "Portal Resmi Ten Days of Prayer (GC)",
                "type": "link",
                "url": "https://www.tendaysofprayer.org/",
                "language": "id",
                "offlineAllowed": False,
                "notes": "Situs resmi Sepuluh Hari Berdoa Asosiasi Kependetaan General Conference GMAHK.",
            },
            {
                "id": "tdop-2027-onevoice27-id",
                "title": "Prakarsa Penginjilan Sedunia OneVoice27",
                "type": "link",
                "url": "https://onevoice27.org/",
                "language": "id",
                "offlineAllowed": False,
                "notes": "Sepuluh Hari Berdoa 2027 menjadi awal gerakan doa global bagi OneVoice27.",
            },
        ]
        meta = {
            "id": edition_id,
            "year": 2027,
            "language": "id",
            "title": "Segala Sesuatu Baru: Harapan Dimulai dari Sini",
            "subtitle": "Sepuluh Hari Berdoa 2027 · 10 Hari Renungan, Perayaan Sabat & 5 Lampiran",
            "series": "Sepuluh Hari Berdoa",
            "theme": "Doa dan Nubuat: Firman Allah yang Pasti (#AllThingsNew · OneVoice27)",
            "author": "Dr. Clinton Wahlen",
            "audience": "prayer",
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "calendarEventId": "GC-2027-ten-days-of-prayer",
            "coverUrl": "",
            "notes": "Seluruh 17 bagian materi Sepuluh Hari Berdoa 2027 (Pengantar, Hari 1–10, Perayaan Sabat, Doa Sedunia, dan Lampiran A–D) tersedia 100% offline dalam Bahasa Indonesia.",
            "description": "Materi lengkap Sepuluh Hari Berdoa 2027 (6–16 Januari 2027) bertema Segala Sesuatu Baru: Harapan Dimulai dari Sini karya Dr. Clinton Wahlen.",
            "attribution": "Asosiasi Kependetaan General Conference GMAHK — Sepuluh Hari Berdoa 2027 (Dr. Clinton Wahlen); Terjemahan Bahasa Indonesia oleh SabatKu; Kutipan Alkitab TB © LAI 1974",
            "rightsStatus": "verified",
            "offlineAllowed": True,
            "resources": resources,
        }
    else:
        fm = parse_front_matter(SRC_EN / "B Introduction 10 Days 2027.docx", "en")
        days = []
        for i, (fname, title, ref) in enumerate(EN_DAY_TITLES, start=1):
            days.append(parse_daily_devotional(SRC_EN / fname, i, start + timedelta(days=i - 1), title, ref, "en"))
        days.append(
            parse_supplement_entry(
                SRC_EN / "F Sabbath Celebration 10 Days 2027.docx",
                day_number=11,
                day_label="Sabbath Celebration",
                title="Sabbath Celebration",
                lang="en",
                entry_date=end,
                numbered_list=False,
            )
        )
        days.append(
            parse_supplement_entry(
                SRC_EN / "G World Church Prayer Requests 10 Days 2027.docx",
                day_number=12,
                day_label="World Prayer",
                title="World Church Prayer Requests",
                lang="en",
                entry_date=None,
                numbered_list=True,
            )
        )
        days.append(
            parse_supplement_entry(
                SRC_EN / "A Leader's Guide 10 Days 2027.docx",
                day_number=13,
                day_label="Appendix A",
                title="Leader’s Guide",
                lang="en",
                entry_date=None,
                numbered_list=False,
            )
        )
        days.append(
            parse_supplement_entry(
                SRC_EN / "E Prayer Promises 10 Days 2027.docx",
                day_number=14,
                day_label="Appendix B",
                title="Bible Promises to Claim in Prayer",
                lang="en",
                entry_date=None,
                numbered_list=False,
            )
        )
        days.append(
            parse_supplement_entry(
                SRC_EN / "C Night of Prayer 10 Days 2027.docx",
                day_number=15,
                day_label="Appendix C",
                title="Night of Prayer",
                lang="en",
                entry_date=None,
                numbered_list=True,
            )
        )
        days.append(
            parse_supplement_entry(
                SRC_EN / "D Outreach Challenge 10 Days 2027.docx",
                day_number=16,
                day_label="Appendix D",
                title="Outreach Challenge for Ten Days of Prayer",
                lang="en",
                entry_date=None,
                numbered_list=True,
            )
        )

        edition_id = "wop-ten-days-of-prayer-2027-en"
        resources = [
            {
                "id": "tdop-2027-pdf-a4-en",
                "title": "Ten Days of Prayer 2027 Complete Guide — A4 (PDF)",
                "type": "pdf",
                "url": EN_PDF_URL,
                "language": "en",
                "offlineAllowed": True,
                "durationLabel": "39 pages · 2.1 MB",
                "notes": "Complete official 17-part Ten Days of Prayer 2027 English PDF booklet. Opens online by default with an optional offline download.",
            },
            {
                "id": "tdop-2027-portal-en",
                "title": "Official Ten Days of Prayer Portal (GC)",
                "type": "link",
                "url": "https://www.tendaysofprayer.org/",
                "language": "en",
                "offlineAllowed": False,
                "notes": "Official Ten Days of Prayer resources from the General Conference Ministerial Association.",
            },
            {
                "id": "tdop-2027-onevoice27-en",
                "title": "OneVoice27 Global Mission Initiative",
                "type": "link",
                "url": "https://onevoice27.org/",
                "language": "en",
                "offlineAllowed": False,
                "notes": "Ten Days of Prayer 2027 serves as the worldwide prayer launch pad for OneVoice27.",
            },
        ]
        meta = {
            "id": edition_id,
            "year": 2027,
            "language": "en",
            "title": "All Things New: Hope Starts Here",
            "subtitle": "Ten Days of Prayer 2027 · 10 Daily Readings, Sabbath Celebration & 5 Guides",
            "series": "Ten Days of Prayer",
            "theme": "Prayers and Prophecy: God’s Sure Word (#AllThingsNew · OneVoice27)",
            "author": "Dr. Clinton Wahlen",
            "audience": "prayer",
            "startDate": start.isoformat(),
            "endDate": end.isoformat(),
            "calendarEventId": "GC-2027-ten-days-of-prayer",
            "coverUrl": "",
            "notes": "All 17 parts of Ten Days of Prayer 2027 (Introduction, Days 1–10, Sabbath Celebration, World Church Prayer Requests & Appendices A–D) available 100% offline in English.",
            "description": "Complete Ten Days of Prayer 2027 (January 6–16, 2027) readings and prayer guides by Dr. Clinton Wahlen.",
            "attribution": "General Conference Ministerial Association — Ten Days of Prayer 2027 (Dr. Clinton Wahlen); Scripture quoted from NKJV/KJV/ESV",
            "rightsStatus": "verified",
            "offlineAllowed": True,
            "resources": resources,
        }

    android_payload = {
        "editionId": edition_id,
        "language": lang,
        "introductionTitle": fm["introductionTitle"],
        "introductionParagraphs": fm["introductionParagraphs"],
        "authorBio": fm["authorBio"],
        "backCoverTitle": "",
        "backCoverParagraphs": [],
        "days": days,
    }

    books_package = {
        **meta,
        "introductionTitle": fm["introductionTitle"],
        "introductionParagraphs": fm["introductionParagraphs"],
        "authorBio": fm["authorBio"],
        "backCoverTitle": "",
        "backCoverParagraphs": [],
        "days": days,
    }
    return android_payload, books_package


def main():
    ANDROID_WOP_DIR.mkdir(parents=True, exist_ok=True)
    BOOKS_WOP_DIR.mkdir(parents=True, exist_ok=True)

    for lang in ("id", "en"):
        android_payload, books_package = build_edition(lang)
        fname = f"2027-ten-days-of-prayer-{lang}.json"

        android_path = ANDROID_WOP_DIR / fname
        books_path = BOOKS_WOP_DIR / fname

        android_json = json.dumps(android_payload, ensure_ascii=False, indent=2) + "\n"
        books_json = json.dumps(books_package, ensure_ascii=False, indent=2) + "\n"

        android_path.write_text(android_json, encoding="utf-8")
        books_path.write_text(books_json, encoding="utf-8")

        # Sanity audit
        days = android_payload["days"]
        dated = [d for d in days if d["date"]]
        undated = [d for d in days if not d["date"]]
        total_paras = sum(len(d["paragraphs"]) for d in days) + len(android_payload["introductionParagraphs"])
        glued_check = [
            (d["dayNumber"], p[:60])
            for d in days
            for p in d["paragraphs"]
            if "TENDAYSOFPRAYER.ORG" in p.upper()
        ]
        print(
            f"[{lang.upper()}] days={len(days)} (dated={len(dated)}, guides={len(undated)}), "
            f"intro_paras={len(android_payload['introductionParagraphs'])}, total_paras={total_paras}, "
            f"android={len(android_json.encode('utf-8'))/1024:.1f} KB, "
            f"header_leaks={len(glued_check)}"
        )
        if glued_check:
            print("  WARNING header leaks:", glued_check)


if __name__ == "__main__":
    main()
