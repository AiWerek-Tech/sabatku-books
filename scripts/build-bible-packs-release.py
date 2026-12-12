#!/usr/bin/env python3
"""
Builds verified pre-compiled SQLite + ZIP Bible packs (`bible-packs-v1`) and
`bible_catalog.json` for SabatKu (`AiWerek-Tech/sabatku-books`).

Sources:
  - Beblia/Holy-Bible-XML-Format (sparse git checkout or HTTPS raw fallback)
  - HelloAO Free Use Bible API (`bible.helloao.org/api/<id>/complete.simple.json`)
  - scrollmapper/bible_databases (`raw.githubusercontent.com/.../formats/json/*.json`)

Output (`bibles/dist/`):
  - bible-<id>.zip (contains single `bible-<id>.db` matching TbRuntime schema)
  - bible_catalog.json (synced to sabatku-android/app/src/main/assets/bible_catalog_seed.json)
"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import hashlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass
from pathlib import Path

ROOT_BOOKS = Path(__file__).resolve().parents[1]
REPO_PARENT = ROOT_BOOKS.parent
CACHE_DIR = ROOT_BOOKS / "bibles" / ".cache"
DIST_DIR = ROOT_BOOKS / "bibles" / "dist"
ANDROID_SEED = REPO_PARENT / "sabatku-android" / "app" / "src" / "main" / "assets" / "bible_catalog_seed.json"

RELEASE_TAG = "bible-packs-v1"
RELEASE_BASE_URL = f"https://github.com/AiWerek-Tech/sabatku-books/releases/download/{RELEASE_TAG}"

CANONICAL_CODES = (
    "GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB "
    "PSA PRO ECC SNG ISA JER LAM EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP "
    "HAG ZEC MAL MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI "
    "2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV"
).split()

BOOKS_ID = (
    "Kejadian|Keluaran|Imamat|Bilangan|Ulangan|Yosua|Hakim-hakim|Rut|"
    "1 Samuel|2 Samuel|1 Raja-raja|2 Raja-raja|1 Tawarikh|2 Tawarikh|Ezra|Nehemia|Ester|Ayub|"
    "Mazmur|Amsal|Pengkhotbah|Kidung Agung|Yesaya|Yeremia|Ratapan|Yeheskiel|Daniel|"
    "Hosea|Yoel|Amos|Obaja|Yunus|Mikha|Nahum|Habakuk|Zefanya|Hagai|Zakharia|Maleakhi|"
    "Matius|Markus|Lukas|Yohanes|Kisah Para Rasul|Roma|1 Korintus|2 Korintus|Galatia|"
    "Efesus|Filipi|Kolose|1 Tesalonika|2 Tesalonika|1 Timotius|2 Timotius|Titus|Filemon|"
    "Ibrani|Yakobus|1 Petrus|2 Petrus|1 Yohanes|2 Yohanes|3 Yohanes|Yudas|Wahyu"
).split("|")

BOOKS_EN = (
    "Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Ruth|"
    "1 Samuel|2 Samuel|1 Kings|2 Kings|1 Chronicles|2 Chronicles|Ezra|Nehemiah|Esther|Job|"
    "Psalms|Proverbs|Ecclesiastes|Song of Solomon|Isaiah|Jeremiah|Lamentations|Ezekiel|Daniel|"
    "Hosea|Joel|Amos|Obadiah|Jonah|Micah|Nahum|Habakkuk|Zephaniah|Haggai|Zechariah|Malachi|"
    "Matthew|Mark|Luke|John|Acts|Romans|1 Corinthians|2 Corinthians|Galatians|"
    "Ephesians|Philippians|Colossians|1 Thessalonians|2 Thessalonians|1 Timothy|2 Timothy|Titus|Philemon|"
    "Hebrews|James|1 Peter|2 Peter|1 John|2 John|3 John|Jude|Revelation"
).split("|")

CODE_TO_SORT = {c: i + 1 for i, c in enumerate(CANONICAL_CODES)}


@dataclass(frozen=True)
class BibleSpec:
    id: str
    abbreviation: str
    name: str
    native_name: str
    language_code: str
    language_label: str
    category: str  # id_national | id_regional | english | world
    region: str
    source_kind: str  # beblia | helloao | scrollmapper
    source_ref: str
    publisher: str
    license_badge: str
    rights_summary: str
    source_url: str


SPECS: list[BibleSpec] = [
    # ==================== 1. INDONESIA NASIONAL (Bundled: TB) ====================
    BibleSpec("ayt", "AYT", "Alkitab Yang Terbuka", "Alkitab Yang Terbuka (AYT)", "id", "Bahasa Indonesia", "id_national", "Indonesia", "helloao", "ind_ayt", "Yayasan Lembaga SABDA (YLSA)", "CC BY-NC-SA 4.0", "Alkitab Yang Terbuka (AYT) © Yayasan Lembaga SABDA. Terbuka untuk studi & penggunaan rohani.", "https://ebible.org/Scriptures/details.php?id=indayt"),
    BibleSpec("bis", "BIS", "Bahasa Indonesia Masa Kini (BIS)", "Alkitab Kabar Baik / BIS 1985", "id", "Bahasa Indonesia", "id_national", "Indonesia", "beblia", "IndonesianBISBible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Alkitab dalam Bahasa Indonesia Masa Kini (BIS/BIMK) © LAI.", "https://www.bible.com/bible/27"),
    BibleSpec("tl", "TL", "Alkitab Terjemahan Lama (1954)", "Terjemahan Lama 1954 (TL)", "id", "Bahasa Indonesia", "id_national", "Indonesia", "beblia", "IndonesianTLBible.xml", "Lembaga Alkitab Indonesia", "Klasik · LAI", "Alkitab Terjemahan Lama 1954 (LAI).", "https://www.bible.com/bible/2861"),
    BibleSpec("vmd", "VMD", "Versi Mudah Dibaca (VMD)", "Alkitab Versi Mudah Dibaca (VMD 2005)", "id", "Bahasa Indonesia", "id_national", "Indonesia", "beblia", "IndonesianVMDBible.xml", "World Bible Translation Center", "Izin WBTC", "Alkitab Versi Mudah Dibaca © 2005 World Bible Translation Center.", "https://alkitab.mobi/vmd"),
    BibleSpec("tsi", "TSI", "Terjemahan Sederhana Indonesia (Ed. 3)", "Terjemahan Sederhana Indonesia (TSI)", "id", "Bahasa Indonesia", "id_national", "Indonesia", "helloao", "ind_tsi", "Yayasan Alkitab Bahasa Kita & PBT", "CC BY-SA 4.0", "© Yayasan Alkitab Bahasa Kita dan Pioneer Bible Translators (CC BY-SA 4.0).", "https://ebible.org/Scriptures/details.php?id=ind"),
    BibleSpec("tb2", "TB2", "Terjemahan Baru Edisi 2 (PB)", "Perjanjian Baru Terjemahan Baru Ed. 2", "id", "Bahasa Indonesia", "id_national", "Indonesia", "beblia", "IndonesianPBTB2Bible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Perjanjian Baru Terjemahan Baru Edisi 2 (PBTB2) © LAI.", "https://www.bible.com/bible/2863"),
    BibleSpec("fayh", "FAYH", "Firman Allah Yang Hidup (PB)", "Firman Allah Yang Hidup (FAYH PB)", "id", "Bahasa Indonesia", "id_national", "Indonesia", "beblia", "IndonesianFAYHBible.xml", "Biblica, Inc.", "Izin Biblica", "Firman Allah Yang Hidup™, Perjanjian Baru © Biblica, Inc.", "https://www.bible.com/bible/2727"),
    BibleSpec("amd", "AMD", "Alkitab Mudah Dibaca 2021 (PB)", "Perjanjian Baru Alkitab Mudah Dibaca", "id", "Bahasa Indonesia", "id_national", "Indonesia", "beblia", "IndonesianAMD2021Bible.xml", "Bible League International", "Izin BLI", "Perjanjian Baru: Alkitab Mudah Dibaca © 2021 Bible League International.", "https://www.bible.com/bible/199"),
    BibleSpec("ags", "AGS", "Alkitab Gratis untuk Semua (PB)", "Alkitab Gratis untuk Semua (AGS)", "id", "Bahasa Indonesia", "id_national", "Indonesia", "beblia", "IndonesianAGSBible.xml", "Dr. Jonathan Gallagher", "CC BY-SA 4.0", "Alkitab Gratis untuk Semua (PB) — Lisensi Creative Commons BY-SA 4.0.", "https://ebible.org/Scriptures/details.php?id=indags"),
    BibleSpec("kkpb", "KKPB", "Kitab Kehidupan Perjanjian Baru", "Kitab Kehidupan (PB)", "id", "Bahasa Indonesia", "id_national", "Indonesia", "helloao", "ind_bib", "Biblica Open", "CC BY-SA 4.0", "Biblica® Open Kitab Kehidupan Perjanjian Baru (CC BY-SA 4.0).", "https://bible.helloao.org/"),
    BibleSpec("inotazi", "INOTAZI", "Kitab Suci Injil Catatan Studi (PB)", "Indonesian Tazi Study NT", "id", "Bahasa Indonesia", "id_national", "Indonesia", "beblia", "IndonesianINOTAZIBible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Kitab Suci Injil dengan Catatan Studi © LAI 2004.", "https://www.bible.com/bible/2862"),
    BibleSpec("bpj", "BPJ", "Perjanjian Baru (BPJ)", "Kitab Perjanjian Baru BPJ", "id", "Bahasa Indonesia", "id_national", "Indonesia", "beblia", "IndonesianBPJBible.xml", "World Bible Translation Center", "Izin WBTC", "Indonesian BPJ Perjanjian Baru — World Bible Translation Center.", "https://alkitab.mobi/bsd"),

    # ==================== 2. BAHASA DAERAH NUSANTARA ====================
    BibleSpec("ace", "ACE", "Alkitab Bahasa Aceh", "Alkitab Haba Get (Basa Acèh)", "ace", "Bahasa Aceh", "id_regional", "Aceh, Sumatra", "beblia", "AcehBible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Alkitab Bahasa Aceh (Haba Get) © LAI 1997.", "https://www.bible.com/bible/2835"),
    BibleSpec("sun", "SUN", "Alkitab Bahasa Sunda", "Kitab Suci Basa Sunda (1991)", "sun", "Bahasa Sunda", "id_regional", "Jawa Barat", "beblia", "SundaneseBible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Kitab Suci Basa Sunda © LAI 1991.", "https://www.bible.com/bible/2410"),
    BibleSpec("jav", "JAV", "Alkitab Bahasa Jawa (1981)", "Kitab Suci Basa Jawa", "jav", "Bahasa Jawa", "id_regional", "Jawa Tengah & Timur", "beblia", "JavaneseBible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Alkitab Basa Jawa © LAI 1981.", "https://www.bible.com/bible"),
    BibleSpec("jav_kjs", "KJS17", "Kitab Jawa Suriname (KJS17)", "Kitab Suci Basa Jawa Suriname", "jvn", "Bahasa Jawa Suriname", "id_regional", "Jawa / Diaspora Suriname", "beblia", "JavaneseKJS17Bible.xml", "Surinaams Bijbelgenootschap", "Resmi · SBG", "Kitab Jawa Suriname © Surinaams Bijbelgenootschap 2018.", "https://www.bible.com/bible/2964"),
    BibleSpec("jav_jvn", "JVN", "Jawa Karibia Perjanjian Baru", "Prejanjian Anyar Basa Jawa", "jvn", "Bahasa Jawa (Karibia)", "id_regional", "Jawa / Diaspora", "beblia", "JavaneseJVNBible.xml", "Wycliffe Bible Translators", "Izin WBT", "© 2009 Wycliffe Bible Translators, Inc.", "https://www.bible.com/bible/250"),
    BibleSpec("mad", "MAD", "Alkitab Bahasa Madura", "Kètab Soccè Bhâsa Madhurâ", "mad", "Bahasa Madura", "id_regional", "Madura & Jawa Timur", "beblia", "MadureseBible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Alkitab Bahasa Madura © LAI.", "https://www.bible.com/bible"),
    BibleSpec("ban", "BAN", "Alkitab Bahasa Bali", "Cakepan Suci Basa Bali", "ban", "Bahasa Bali", "id_regional", "Bali", "beblia", "BalineseBible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Cakepan Suci Bahasa Bali © LAI 1990.", "https://www.bible.com/bible/302"),
    BibleSpec("sas", "SAS", "Alkitab Bahasa Sasak", "Kitab Suci Basa Sasak", "sas", "Bahasa Sasak", "id_regional", "Lombok, NTB", "beblia", "SasakBible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Alkitab Bahasa Sasak © LAI.", "https://www.bible.com/bible"),
    BibleSpec("bug", "BUG", "Alkitab Bahasa Bugis", "Kitta Kareba Madeceng (Ugi)", "bug", "Bahasa Bugis", "id_regional", "Sulawesi Selatan", "beblia", "BugisBible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Kitta Kareba Madeceng (Bahasa Bugis) © LAI 1997.", "https://www.bible.com/bible/2847"),
    BibleSpec("iba", "IBN", "Alkitab Bahasa Dayak Iban", "Bup Kudus (Bansa Iban)", "iba", "Bahasa Iban (Dayak)", "id_regional", "Kalimantan Barat & Borneo", "beblia", "IbanBible.xml", "Bible Society of Malaysia", "Resmi · BSM", "Bup Kudus (Bahasa Iban) © 2011 Bible Society of Malaysia.", "https://www.bible.com/bible/171"),
    BibleSpec("mdo", "MDO", "Perjanjian Baru Bahasa Manado", "Perjanjian Baru Bahasa Manado", "xmm", "Bahasa Melayu Manado", "id_regional", "Sulawesi Utara", "beblia", "Malaysian2017Bible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Perjanjian Baru Bahasa Manado © LAI 2017.", "https://www.bible.com/bible/2749"),
    BibleSpec("mmu", "MMU", "PB Melayu Maluku Utara", "Perjanjian Baru Melayu Maluku Utara", "max", "Bahasa Melayu Maluku Utara", "id_regional", "Maluku Utara", "beblia", "Malaysian2020Bible.xml", "Lembaga Alkitab Indonesia", "Resmi · LAI", "Perjanjian Baru Bahasa Melayu Maluku Utara © LAI 2020.", "https://www.bible.com/bible/2975"),
    BibleSpec("mkn", "MKN", "Alkitab Melayu Kupang", "Kupang Malay Bible", "mkn", "Bahasa Melayu Kupang", "id_regional", "Kupang, NTT", "helloao", "mkn_ubb", "Unit Bahasa & Budaya (UBB)", "CC BY-ND 4.0", "Kupang Malay Bible © UBB-GMIT.", "https://ebible.org/Scriptures/details.php?id=mkn"),
    BibleSpec("aaz", "AAZ", "Alkitab Bahasa Amarasi", "Uisneno In Kabin ma Prenat", "aaz", "Bahasa Amarasi (Dawan)", "id_regional", "Timor Barat, NTT", "helloao", "aaz_ubb", "Unit Bahasa & Budaya (UBB)", "CC BY-ND 4.0", "Alkitab Bahasa Amarasi © UBB-GMIT.", "https://ebible.org/Scriptures/details.php?id=aaz"),
    BibleSpec("tet", "TET", "Alkitab Bahasa Tetun", "Tetun Alkitab", "tet", "Bahasa Tetun", "id_regional", "Belu & Timor, NTT", "helloao", "tet_ubb", "Unit Bahasa & Budaya (UBB)", "CC BY-ND 4.0", "Alkitab Bahasa Tetun © UBB-GMIT.", "https://ebible.org/Scriptures/details.php?id=tet"),
    BibleSpec("llg", "LLG", "Alkitab Bahasa Rote Lole", "Rote Lole Alkitab", "llg", "Bahasa Rote Lole", "id_regional", "Pulau Rote, NTT", "helloao", "llg_ubb", "Unit Bahasa & Budaya (UBB)", "CC BY-ND 4.0", "Alkitab Bahasa Rote Lole © UBB-GMIT.", "https://ebible.org/Scriptures/details.php?id=llg"),
    BibleSpec("nfa", "NFA", "Alkitab Bahasa Dhao (Ndao)", "Dhao Alkitab", "nfa", "Bahasa Dhao / Ndao", "id_regional", "Rote Ndao, NTT", "helloao", "nfa_ubb", "Unit Bahasa & Budaya (UBB)", "CC BY-ND 4.0", "Alkitab Bahasa Dhao © UBB-GMIT.", "https://ebible.org/Scriptures/details.php?id=nfa"),
    BibleSpec("row", "ROW", "Alkitab Bahasa Rote Dela-Oenale", "Rote Dela Alkitab", "row", "Bahasa Rote Dela", "id_regional", "Pulau Rote, NTT", "helloao", "row_ubb", "Unit Bahasa & Budaya (UBB)", "CC BY-SA 4.0", "Alkitab Bahasa Rote Dela-Oenale © UBB-GMIT (CC BY-SA 4.0).", "https://ebible.org/Scriptures/details.php?id=row"),
    BibleSpec("txq", "TXQ", "Alkitab Bahasa Rote Tii", "Rote Tii Alkitab", "txq", "Bahasa Rote Tii", "id_regional", "Pulau Rote, NTT", "helloao", "txq_ubb", "Unit Bahasa & Budaya (UBB)", "CC BY-ND 4.0", "Alkitab Bahasa Rote Tii © UBB-GMIT.", "https://ebible.org/Scriptures/details.php?id=txq"),
    BibleSpec("rgu", "RGU", "Alkitab Bahasa Rote Ringgou", "Rote Rikou Alkitab", "rgu", "Bahasa Rote Ringgou", "id_regional", "Pulau Rote, NTT", "helloao", "rgu_ubb", "Unit Bahasa & Budaya (UBB)", "CC BY-ND 4.0", "Alkitab Bahasa Rote Ringgou © UBB-GMIT.", "https://ebible.org/Scriptures/details.php?id=rgu"),
    BibleSpec("ptu", "PTU", "Alkitab Bahasa Bambam", "Suha' Maseho (Bambam)", "ptu", "Bahasa Bambam", "id_regional", "Mamasa, Sulawesi Barat", "helloao", "ptu_lai", "LAI & Wycliffe", "CC BY-ND 4.0", "Suha' Maseho: Kadadiam anna Pa'dandiam Bakahu © LAI.", "https://ebible.org/Scriptures/details.php?id=ptu"),
    BibleSpec("mqj", "MQJ", "Perjanjian Baru Bahasa Mamasa", "Buku Masero: Pa'dandi Bakaru", "mqj", "Bahasa Mamasa", "id_regional", "Mamasa, Sulawesi Barat", "helloao", "mqj_wbt", "Wycliffe Bible Translators", "CC BY-NC-ND 4.0", "Buku Masero Bahasa Mamasa (PB) © Wycliffe.", "https://ebible.org/Scriptures/details.php?id=mqjNT"),
    BibleSpec("blz", "BLZ", "Perjanjian Baru Bahasa Balantak", "Kitap Molinas (Balantak PB)", "blz", "Bahasa Balantak", "id_regional", "Banggai, Sulawesi Tengah", "helloao", "blz_lai", "LAI & Wycliffe", "CC BY-NC-ND 4.0", "Kitap Molinas Bahasa Balantak (PB) © LAI.", "https://ebible.org/Scriptures/details.php?id=blzNT"),
    BibleSpec("saj", "SAJ", "Alkitab Bahasa Sahu", "Sahu Bible", "saj", "Bahasa Sahu", "id_regional", "Halmahera Barat, Maluku Utara", "helloao", "saj_seed", "Seed Company", "CC BY-SA 4.0", "Alkitab Bahasa Sahu © Seed Company.", "https://ebible.org/Scriptures/details.php?id=saj"),
    BibleSpec("gbi", "GBI", "Perjanjian Baru Bahasa Galela", "Galela Bible (PB)", "gbi", "Bahasa Galela", "id_regional", "Halmahera Utara, Maluku Utara", "helloao", "gbi_seed", "Seed Company", "CC BY-SA 4.0", "Alkitab Bahasa Galela (PB).", "https://ebible.org/Scriptures/details.php?id=gbi"),
    BibleSpec("tby", "TBY", "Perjanjian Baru Bahasa Tabaru", "Bahasa Tabaru (PB)", "tby", "Bahasa Tabaru", "id_regional", "Halmahera Barat, Maluku Utara", "helloao", "tby_seed", "Seed Company", "CC BY-SA 4.0", "Alkitab Bahasa Tabaru (PB).", "https://bible.helloao.org/"),
    BibleSpec("lex", "LEX", "Alkitab Bahasa Luang", "Puka Lululi (Luang)", "lex", "Bahasa Luang", "id_regional", "Maluku Barat Daya, Maluku", "helloao", "lex_wbt", "Wycliffe Bible Translators", "CC BY-NC-ND 4.0", "Puka Lululi (Bahasa Luang) © Wycliffe.", "https://ebible.org/Scriptures/details.php?id=lex"),
    BibleSpec("yva", "YVA", "Alkitab Bahasa Yawa", "Yawa NT+", "yva", "Bahasa Yawa", "id_regional", "Kepulauan Yapen, Papua", "helloao", "yva_tbl", "Wycliffe / TBL", "CC BY-NC-ND 4.0", "Alkitab Bahasa Yawa (Kepulauan Yapen, Papua).", "https://ebible.org/Scriptures/details.php?id=yvaNT"),
    BibleSpec("nbq", "NBQ", "Kitab Bahasa Nggem", "Ala wene Nggem", "nbq", "Bahasa Nggem", "id_regional", "Lanny Jaya, Papua Pegunungan", "helloao", "nbq_wbt", "Wycliffe Bible Translators", "CC BY-NC-ND 4.0", "Ala wene Nggem (Papua Pegunungan).", "https://ebible.org/Scriptures/details.php?id=nbq"),
    BibleSpec("kkl", "KKL", "Kitab Bahasa Yale Kosarek", "Allah Yubu (Kosarek Yale)", "kkl", "Bahasa Yale Kosarek", "id_regional", "Yahukimo, Papua Pegunungan", "helloao", "kkl_wbt", "Wycliffe Bible Translators", "CC BY-NC-ND 4.0", "Allah Yubu Bahasa Kosarek Yale (Papua Pegunungan).", "https://ebible.org/Scriptures/details.php?id=kkl"),
    BibleSpec("mqo", "MQO", "Kitab Bahasa Modole", "Bahasa Modole", "mqo", "Bahasa Modole", "id_regional", "Halmahera Utara, Maluku Utara", "helloao", "mqo_seed", "Seed Company", "CC BY-SA 4.0", "Terjemahan Bahasa Modole (Halmahera).", "https://bible.helloao.org/"),

    # ==================== 3. BAHASA INGGRIS (Bundled: KJV) ====================
    BibleSpec("bsb", "BSB", "Berean Standard Bible (BSB)", "Berean Standard Bible", "en", "English", "english", "Global", "beblia", "EnglishBereanBible.xml", "Bible Hub / OpenBible", "Public Domain", "Berean Standard Bible (BSB), dedicated to the Public Domain.", "https://berean.bible/"),
    BibleSpec("web", "WEB", "World English Bible (WEB)", "World English Bible", "en", "English", "english", "Global", "helloao", "ENGWEBP", "eBible.org", "Public Domain", "World English Bible (WEB), Public Domain.", "https://ebible.org/Scriptures/details.php?id=engwebp"),
    BibleSpec("asv", "ASV", "American Standard Version (1901)", "American Standard Version", "en", "English", "english", "Global", "beblia", "EnglishASVBible.xml", "Public Domain", "Public Domain", "American Standard Version (1901), Public Domain.", "https://ebible.org/Scriptures/details.php?id=eng-asv"),
    BibleSpec("niv", "NIV", "New International Version (NIV)", "New International Version", "en", "English", "english", "Global", "beblia", "EnglishNIVBible.xml", "Biblica, Inc.", "Licensed", "Holy Bible, New International Version® (NIV®).", "https://www.bible.com/bible/111"),
    BibleSpec("nkjv", "NKJV", "New King James Version (NKJV)", "New King James Version", "en", "English", "english", "Global", "beblia", "EnglishNKJBible.xml", "Thomas Nelson", "Licensed", "The New King James Version (NKJV).", "https://www.bible.com/bible/114"),
    BibleSpec("esv", "ESV", "English Standard Version (ESV)", "English Standard Version", "en", "English", "english", "Global", "beblia", "EnglishESVBible.xml", "Crossway", "Licensed", "The Holy Bible, English Standard Version (ESV).", "https://www.bible.com/bible/59"),
    BibleSpec("nlt", "NLT", "New Living Translation (NLT)", "New Living Translation", "en", "English", "english", "Global", "beblia", "EnglishNLTBible.xml", "Tyndale House", "Licensed", "Holy Bible, New Living Translation (NLT).", "https://www.bible.com/bible/116"),
    BibleSpec("nasb", "NASB", "New American Standard Bible (NASB)", "New American Standard Bible", "en", "English", "english", "Global", "beblia", "EnglishNASBBible.xml", "Lockman Foundation", "Licensed", "New American Standard Bible (NASB).", "https://www.bible.com/bible/100"),
    BibleSpec("csb", "CSB", "Christian Standard Bible (CSB)", "Christian Standard Bible", "en", "English", "english", "Global", "beblia", "EnglishCSBBible.xml", "Holman Bible Publishers", "Licensed", "Christian Standard Bible (CSB).", "https://www.bible.com/bible/1713"),
    BibleSpec("lsb", "LSB", "Legacy Standard Bible (LSB)", "Legacy Standard Bible", "en", "English", "english", "Global", "beblia", "EnglishLSBBible.xml", "Three Sixteen Publishing", "Licensed", "Legacy Standard Bible (LSB).", "https://www.bible.com/bible/3345"),
    BibleSpec("gnt", "GNT", "Good News Translation (GNT)", "Good News Translation", "en", "English", "english", "Global", "beblia", "EnglishGNTBible.xml", "American Bible Society", "Licensed", "Good News Translation® (TEV) © American Bible Society.", "https://www.bible.com/bible/68"),
    BibleSpec("net", "NET", "New English Translation (NET)", "NET Bible", "en", "English", "english", "Global", "beblia", "EnglishNETBible.xml", "Biblical Studies Press", "Free Non-Commercial", "NET Bible® copyright © Biblical Studies Press, L.L.C.", "https://netbible.org/"),
    BibleSpec("rsv", "RSV", "Revised Standard Version (RSV)", "Revised Standard Version", "en", "English", "english", "Global", "beblia", "EnglishRSVBible.xml", "National Council of Churches", "Licensed", "Revised Standard Version of the Bible.", "https://www.bible.com/bible/2020"),
    BibleSpec("nrsv", "NRSV", "New Revised Standard Version (NRSV)", "New Revised Standard Version", "en", "English", "english", "Global", "beblia", "EnglishNRSVBible.xml", "National Council of Churches", "Licensed", "New Revised Standard Version Bible.", "https://www.bible.com/bible/2016"),
    BibleSpec("amp", "AMP", "Amplified Bible (AMP)", "Amplified Bible", "en", "English", "english", "Global", "beblia", "EnglishAmplifiedBible.xml", "Lockman Foundation", "Licensed", "Amplified Bible (AMP) © Lockman Foundation.", "https://www.bible.com/bible/1588"),
    BibleSpec("dby", "DBY", "Darby Translation (1890)", "Darby English Bible", "en", "English", "english", "Global", "beblia", "EnglishDarbyBible.xml", "Public Domain", "Public Domain", "John Nelson Darby Translation (1890), Public Domain.", "https://ebible.org/Scriptures/details.php?id=engDBY"),
    BibleSpec("ylt", "YLT", "Young's Literal Translation (1898)", "Young's Literal Translation", "en", "English", "english", "Global", "beblia", "EnglishYLTBible.xml", "Public Domain", "Public Domain", "Robert Young Literal Translation (1898), Public Domain.", "https://ebible.org/Scriptures/details.php?id=engylt"),
    BibleSpec("bbe", "BBE", "Bible in Basic English", "Bible in Basic English", "en", "English", "english", "Global", "scrollmapper", "BBE.json", "Public Domain", "Public Domain", "The Bible in Basic English (1949/1964), Public Domain.", "https://github.com/scrollmapper/bible_databases"),

    # ==================== 4. BAHASA DUNIA & TEKS ASLI ====================
    BibleSpec("bm", "BM", "Alkitab Berita Baik (Bahasa Malaysia)", "Alkitab Berita Baik (1996)", "zsm", "Bahasa Malaysia", "world", "Malaysia", "beblia", "Malaysian1996Bible.xml", "Bible Society of Malaysia", "Resmi · BSM", "Alkitab Berita Baik © Bible Society of Malaysia 1996.", "https://www.bible.com/bible/3074"),
    BibleSpec("zlm_ksz", "KSZ", "Kitab Suci Zabur dan Injil (Melayu)", "Kitab Suci Zabur dan Injil (PB)", "zlm", "Bahasa Melayu", "world", "Malaysia / Nusantara", "helloao", "zlm_ksz", "Open License", "CC BY-ND 4.0", "Kitab Suci Zabur dan Injil (Melayu Kontekstual PB).", "https://ebible.org/Scriptures/details.php?id=zlmKSZI"),
    BibleSpec("tgl", "ADB", "Ang Biblia (Tagalog / Filipino)", "Tagalog Ang Biblia (2005)", "tgl", "Tagalog (Filipino)", "world", "Filipina", "beblia", "TagalogRevised2005Bible.xml", "Philippine Bible Society", "Terbuka", "Ang Bagong Ang Biblia / Tagalog Bible.", "https://www.bible.com/bible"),
    BibleSpec("ceb", "CEB", "Cebuano Bugna / APSD", "Cebuano Bible (2011)", "ceb", "Bahasa Cebuano", "world", "Filipina", "beblia", "Cebuano2011Bible.xml", "Biblica / PBS", "Terbuka", "Cebuano Bible (2011).", "https://www.bible.com/bible"),
    BibleSpec("tha_tncv", "TNCV", "Thai New Contemporary (TNCV)", "พระคริสตธรรมคัมภีร์ TNCV", "tha", "Bahasa Thai", "world", "Thailand", "beblia", "ThaiTNCVBible.xml", "Biblica", "Licensed", "Thai New Contemporary Version.", "https://www.bible.com/bible"),
    BibleSpec("tha_kjv", "THKJV", "Thai King James Version", "พระคัมภีร์ภาษาไทย KJV", "tha", "Bahasa Thai", "world", "Thailand", "beblia", "ThaiKJVBible.xml", "Open Archive", "Public Domain / Open", "Thai King James Version.", "https://www.bible.com/bible"),
    BibleSpec("vie", "VIE", "Kinh Thánh Tiếng Việt (1934)", "Kinh Thánh 1934", "vie", "Bahasa Vietnam", "world", "Vietnam", "helloao", "vie_1934", "Public Domain / Open", "CC BY-SA / Open", "Kinh Thánh Tiếng Việt 1934.", "https://ebible.org/Scriptures/details.php?id=vie1934"),
    BibleSpec("mya", "MYA", "Burmese Judson Bible (1928)", "မြန်မာသမ္မာကျမ်း", "mya", "Bahasa Myanmar", "world", "Myanmar", "beblia", "Burmese1928Bible.xml", "Public Domain", "Public Domain", "Judson Burmese Bible (1928).", "https://www.bible.com/bible"),
    BibleSpec("khm", "KHM", "Khmer Standard Version (2005)", "ព្រះគម្ពីរបរិសុទ្ធ", "khm", "Bahasa Khmer", "world", "Kamboja", "beblia", "Khmer2005Bible.xml", "Bible Society in Cambodia", "Licensed", "Khmer Old Version / 2005 Bible.", "https://www.bible.com/bible"),
    BibleSpec("lao", "LAO", "Lao Bible (2012)", "ພຣະຄຳພີພາສາລາວ", "lao", "Bahasa Lao", "world", "Laos", "beblia", "Lao2012Bible.xml", "Lao Bible Society", "Licensed", "Lao Revised Bible (2012).", "https://www.bible.com/bible"),
    BibleSpec("tpi", "TPI", "Buk Baibel (Tok Pisin PNG)", "Tok Pisin Buk Baibel", "tpi", "Tok Pisin", "world", "Papua Nugini", "beblia", "PapuaNewGuineaTokPisinBible.xml", "Bible Society of PNG", "Terbuka", "Buk Baibel in Tok Pisin.", "https://www.bible.com/bible"),
    BibleSpec("mri", "MRI", "Te Paipera Tapu (Māori)", "Te Paipera Tapu", "mri", "Bahasa Māori", "world", "Selandia Baru", "beblia", "MaoriBible.xml", "Public Domain", "Public Domain", "Te Paipera Tapu (Māori Bible).", "https://www.bible.com/bible"),
    BibleSpec("zho_cuvs", "CUVS", "Mandarin Union Version Simplified (和合本)", "简体和合本 (CUNPSS)", "cmn", "中文（简体）Mandarin", "world", "Tiongkok / Global", "beblia", "ChineseCUNPSSBible.xml", "Public Domain / UBS", "Public Domain", "Chinese Union Version with New Punctuation (Simplified).", "https://www.bible.com/bible"),
    BibleSpec("zho_cuvt", "CUVT", "Mandarin Union Version Traditional (和合本)", "繁體和合本 (CUNPST)", "cmn", "中文（繁體）Mandarin", "world", "Taiwan / Global", "beblia", "ChineseCUNPSTBible.xml", "Public Domain / UBS", "Public Domain", "Chinese Union Version with New Punctuation (Traditional).", "https://www.bible.com/bible"),
    BibleSpec("kor", "NKRV", "Korean New Revised Version (개역개정)", "성경전서 개역개정", "kor", "한국어 (Korea)", "world", "Korea", "beblia", "KoreanNKRVBible.xml", "Korean Bible Society", "Licensed", "Korean NKRV Bible.", "https://www.bible.com/bible"),
    BibleSpec("jpn", "JPKO", "Japanese Colloquial Bible (口語訳)", "口語訳聖書", "jpn", "日本語 (Jepang)", "world", "Jepang", "beblia", "JapaneseCO1955Bible.xml", "Japan Bible Society", "Public Domain", "Japanese Colloquial Bible (1955, Public Domain).", "https://www.bible.com/bible"),
    BibleSpec("hin", "HIN", "Hindi Indian Revised Version (IRV)", "हिंदी बाइबल (IRV)", "hin", "हिन्दी (Hindi)", "world", "India", "beblia", "HindiIRVBible.xml", "Bridge Connectivity Solutions", "CC BY-SA 4.0", "Hindi Indian Revised Version (CC BY-SA 4.0).", "https://www.bible.com/bible"),
    BibleSpec("tam", "TAM", "Tamil Indian Revised Version (IRV)", "தமிழ் வேதாகமம் (IRV)", "tam", "தமிழ் (Tamil)", "world", "India & Asia Tenggara", "beblia", "TamilIRVBible.xml", "Bridge Connectivity Solutions", "CC BY-SA 4.0", "Tamil Indian Revised Version (CC BY-SA 4.0).", "https://www.bible.com/bible"),
    BibleSpec("tel", "TEL", "Telugu Bible (BSI)", "తెలుగు బైబిల్", "tel", "తెలుగు (Telugu)", "world", "India", "beblia", "TeluguBible.xml", "Bible Society of India", "Terbuka", "Telugu Bible.", "https://www.bible.com/bible"),
    BibleSpec("ben", "BEN", "Bengali Bible (2023)", "পবিত্র বাইবেল", "ben", "বাংলা (Bengali)", "world", "Bangladesh & India", "beblia", "Bengali2023Bible.xml", "Open Archive", "Terbuka", "Bengali Holy Bible (2023).", "https://www.bible.com/bible"),
    BibleSpec("pan", "PAN", "Punjabi Bible (2016)", "ਪੰਜਾਬੀ ਬਾਈਬਲ", "pan", "ਪੰਜਾਬੀ (Punjabi)", "world", "India & Pakistan", "beblia", "Punjabi2016Bible.xml", "Open Archive", "Terbuka", "Punjabi Holy Bible (2016).", "https://www.bible.com/bible"),
    BibleSpec("urd", "URD", "Urdu Indian Revised Version (IRV)", "اُردو بائبل", "urd", "اردو (Urdu)", "world", "Pakistan & India", "helloao", "urd_irv", "Bridge Connectivity Solutions", "CC BY-SA 4.0", "Urdu IRV (CC BY-SA 4.0).", "https://bible.helloao.org/"),
    BibleSpec("nep", "NEP", "Nepali Bible (2008)", "नेपाली पवित्र बाइबल", "nep", "नेपाली (Nepali)", "world", "Nepal", "beblia", "Nepali2008Bible.xml", "Nepal Bible Society", "Terbuka", "Nepali Holy Bible.", "https://www.bible.com/bible"),
    BibleSpec("sin", "SIN", "Sinhala NRSV Bible", "ශුද්ධ බයිබලය", "sin", "සිංහල (Sinhala)", "world", "Sri Lanka", "beblia", "SinhalaNRSVBible.xml", "Ceylon Bible Society", "Terbuka", "Sinhala Revised Holy Bible.", "https://www.bible.com/bible"),
    BibleSpec("mon", "MON", "Mongolian Standard Version (2013)", "Монгол Библи", "mon", "Монгол (Mongolia)", "world", "Mongolia", "beblia", "Mongolian2013Bible.xml", "Mongolian Bible Society", "Terbuka", "Mongolian Standard Bible (2013).", "https://www.bible.com/bible"),
    BibleSpec("ara", "SVD", "Arabic Smith & Van Dyck (فانديك)", "الكتاب المقدس (سميث وفاندايك)", "ara", "العربية (Arab)", "world", "Timur Tengah", "beblia", "ArabicSVDBible.xml", "Public Domain", "Public Domain", "Arabic Smith & Van Dyck (1865), Public Domain.", "https://www.bible.com/bible"),
    BibleSpec("heb", "WLC", "Hebrew Old Testament (WLC)", "תנ״ך עברי (Westminster Leningrad)", "heb", "עברית (Ibrani PL)", "world", "Teks Asli PL", "scrollmapper", "WLC.json", "Public Domain", "Public Domain", "Westminster Leningrad Codex Hebrew Old Testament.", "https://github.com/scrollmapper/bible_databases"),
    BibleSpec("grc", "BYZ", "Greek New Testament (Byzantine)", "Η Καινή Διαθήκη (Byzantine)", "grc", "Ἑλληνική (Yunani Koine PB)", "world", "Teks Asli PB", "beblia", "GreekBYZ18Bible.xml", "Public Domain", "Public Domain", "Byzantine Majority Greek New Testament.", "https://www.bible.com/bible"),
    BibleSpec("fas", "FAS", "Persian Holy Bible (2005)", "کتاب مقدس فارسی", "fas", "فارسی (Persia)", "world", "Iran", "beblia", "Persian2005Bible.xml", "Open Archive", "Terbuka", "Persian Holy Bible (2005).", "https://www.bible.com/bible"),
    BibleSpec("tur", "TUR", "Turkish Holy Bible", "Kutsal Kitap (Türkçe)", "tur", "Türkçe (Turki)", "world", "Turki", "beblia", "Turkish2018Bible.xml", "Turkish Bible Society", "Terbuka", "Kutsal Kitap (Turkish 2018).", "https://www.bible.com/bible"),
    BibleSpec("nld", "HSV", "Nederlands Herziene Statenvertaling", "Herziene Statenvertaling", "nld", "Nederlands (Belanda)", "world", "Belanda", "beblia", "DutchHSVBible.xml", "Stichting HSV", "Licensed", "Herziene Statenvertaling (HSV).", "https://www.bible.com/bible"),
    BibleSpec("fra_lsg", "LSG", "La Sainte Bible (Louis Segond 1910)", "Bible Louis Segond 1910", "fra", "Français (Prancis)", "world", "Prancis & Global", "beblia", "FrenchBible.xml", "Public Domain", "Public Domain", "Bible Louis Segond 1910, Public Domain.", "https://www.bible.com/bible"),
    BibleSpec("fra_jnd", "FJND", "Bible J.N. Darby (Français)", "Bible Darby en Français", "fra", "Français (Darby)", "world", "Prancis", "beblia", "FrenchDarbyBible.xml", "Public Domain", "Public Domain", "Bible John Nelson Darby en français, Public Domain.", "https://www.bible.com/bible"),
    BibleSpec("deu", "LUT", "Lutherbibel 1545 (Deutsch)", "Martin Luther Bibel 1545", "deu", "Deutsch (Jerman)", "world", "Jerman", "beblia", "German1545Bible.xml", "Public Domain", "Public Domain", "Martin Luther Übersetzung (1545), Public Domain.", "https://www.bible.com/bible"),
    BibleSpec("spa_rvr60", "RVR60", "Santa Biblia Reina-Valera 1960", "Reina-Valera 1960", "spa", "Español (Spanyol)", "world", "Spanyol & Amerika Latin", "beblia", "SpanishRVR1960Bible.xml", "Sociedades Bíblicas", "Licensed", "Reina-Valera 1960 (RVR1960).", "https://www.bible.com/bible"),
    BibleSpec("spa_rvg", "RVG", "Santa Biblia Reina-Valera Gómez", "Reina-Valera Gómez", "spa", "Español (RVG)", "world", "Spanyol & Amerika Latin", "beblia", "SpanishRVGBible.xml", "Open Archive", "Terbuka", "Santa Biblia Reina-Valera Gómez.", "https://www.bible.com/bible"),
    BibleSpec("por_arc", "ARC", "Almeida Revista e Corrigida (ARC)", "Bíblia Almeida ARC", "por", "Português (Portugis)", "world", "Brasil & Portugal", "beblia", "PortugueseARCBible.xml", "Sociedade Bíblica do Brasil", "Terbuka", "Almeida Revista e Corrigida (ARC).", "https://www.bible.com/bible"),
    BibleSpec("por_nvi", "PNVI", "Nova Versão Internacional (Português)", "Bíblia NVI Português", "por", "Português (NVI)", "world", "Brasil & Portugal", "beblia", "PortugueseNVIBible.xml", "Biblica", "Licensed", "Bíblia Sagrada Nova Versão Internacional (NVI).", "https://www.bible.com/bible"),
    BibleSpec("ita", "NR94", "La Sacra Bibbia Nuova Riveduta", "Nuova Riveduta 1994", "ita", "Italiano (Italia)", "world", "Italia", "beblia", "ItalianNR1994Bible.xml", "Società Biblica di Ginevra", "Terbuka", "La Sacra Bibbia Nuova Riveduta 1994.", "https://www.bible.com/bible"),
    BibleSpec("rus", "RUSV", "Синодальный перевод (Russian Synodal)", "Русский Синодальный перевод", "rus", "Русский (Rusia)", "world", "Rusia", "beblia", "RussianSynodalBible.xml", "Public Domain", "Public Domain", "Russian Synodal Translation (1876), Public Domain.", "https://www.bible.com/bible"),
    BibleSpec("ukr", "UKR", "Біблія Українською (1905 / Куліш)", "Українська Біблія", "ukr", "Українська (Ukraina)", "world", "Ukraina", "beblia", "Ukrainian1905Bible.xml", "Public Domain", "Public Domain", "Ukrainian Translation by P. Kulish (1905), Public Domain.", "https://www.bible.com/bible"),
    BibleSpec("pol", "UBG", "Biblia Gdańska (Polski 2017)", "Uwspółcześniona Biblia Gdańska", "pol", "Polski (Polandia)", "world", "Polandia", "beblia", "PolishGdansk2017Bible.xml", "Public Domain / Open", "Public Domain", "Uwspółcześniona Biblia Gdańska (2017).", "https://www.bible.com/bible"),
    BibleSpec("ron", "COR", "Biblia Cornilescu (1928)", "Biblia Dumitru Cornilescu", "ron", "Română (Rumania)", "world", "Rumania", "beblia", "Romanian1928Bible.xml", "Public Domain", "Public Domain", "Dumitru Cornilescu Romanian Bible (1928).", "https://www.bible.com/bible"),
    BibleSpec("hun", "KAR", "Szent Biblia (Károli Gáspár)", "Károli Biblia", "hun", "Magyar (Hongaria)", "world", "Hongaria", "beblia", "HungarianKaroliBible.xml", "Public Domain", "Public Domain", "Károli Gáspár Hungarian Bible, Public Domain.", "https://www.bible.com/bible"),
    BibleSpec("ces", "BKR", "Bible Kralická (Čeština)", "Bible Kralická 1613", "ces", "Čeština (Ceko)", "world", "Republik Ceko", "beblia", "CzechKralichka1613Bible.xml", "Public Domain", "Public Domain", "Bible Kralická (1613), Public Domain.", "https://www.bible.com/bible"),
    BibleSpec("swe", "SFB", "Svenska Folkbibeln", "Svenska Folkbibeln", "swe", "Svenska (Swedia)", "world", "Swedia", "beblia", "SwedishSFBBible.xml", "Stiftelsen Svenska Folkbibeln", "Terbuka", "Svenska Folkbibeln.", "https://www.bible.com/bible"),
    BibleSpec("nor", "N11", "Bibelen (Norsk 2011)", "Bibelen 2011 Bokmål", "nob", "Norsk (Norwegia)", "world", "Norwegia", "beblia", "Norwegian2011Bible.xml", "Bibelselskapet", "Terbuka", "Bibelen 2011 Bokmål.", "https://www.bible.com/bible"),
    BibleSpec("dan", "DN15", "Bibelen på Hverdagsdansk", "Bibelen Dansk 2015", "dan", "Dansk (Denmark)", "world", "Denmark", "beblia", "Danish2015Bible.xml", "Biblica", "Licensed", "Danish Bible (2015).", "https://www.bible.com/bible"),
    BibleSpec("fin", "FIN", "Raamattu (Suomi 1992)", "Pyhä Raamattu 1992", "fin", "Suomi (Finlandia)", "world", "Finlandia", "beblia", "Finnish1992Bible.xml", "Finnish Bible Society", "Terbuka", "Pyhä Raamattu (Finnish 1992).", "https://www.bible.com/bible"),
    BibleSpec("swa", "SUV", "Swahili Union Version (Biblia Takatifu)", "Biblia Takatifu (SUV)", "swa", "Kiswahili (Swahili)", "world", "Afrika Timur", "beblia", "SwahiliSUVBible.xml", "Bible Society of Kenya/Tanzania", "Terbuka", "Swahili Union Version (SUV).", "https://www.bible.com/bible"),
    BibleSpec("afr", "AFR", "Die Bybel (Afrikaans 1983)", "Afrikaans 1983 Vertaling", "afr", "Afrikaans", "world", "Afrika Selatan", "beblia", "Afrikaans1983Bible.xml", "Bible Society of SA", "Terbuka", "Die Bybel in Afrikaans (1983).", "https://www.bible.com/bible"),
    BibleSpec("amh", "AMH", "Amharic Holy Bible (መጽሐፍ ቅዱስ)", "መጽሐፍ ቅዱስ", "amh", "አማርኛ (Amharik)", "world", "Ethiopia", "beblia", "AmharicBible.xml", "Ethiopian Bible Society", "Terbuka", "Amharic Holy Bible.", "https://www.bible.com/bible"),
    BibleSpec("mlg", "MLG", "Ny Baiboly (Malagasi 1865)", "Ny Baiboly Malagasy", "mlg", "Malagasy (Madagaskar)", "world", "Madagaskar", "beblia", "Malagasy1865Bible.xml", "Public Domain", "Public Domain", "Malagasy Bible (1865), Public Domain.", "https://www.bible.com/bible"),
    BibleSpec("hau", "HAU", "Littafi Mai Tsarki (Hausa)", "Hausa Bible 2010", "hau", "Hausa", "world", "Afrika Barat", "beblia", "Hausa2010Bible.xml", "Bible Society of Nigeria", "Terbuka", "Hausa Holy Bible (2010).", "https://www.bible.com/bible"),
    BibleSpec("yor", "YOR", "Bíbélì Mímọ́ (Yoruba 2014)", "Yoruba Bible", "yor", "Yorùbá", "world", "Nigeria & Afrika Barat", "beblia", "Yoruba2014Bible.xml", "Bible Society of Nigeria", "Terbuka", "Yoruba Holy Bible.", "https://www.bible.com/bible"),
    BibleSpec("ibo", "IBO", "Baịbụlụ Nsọ (Igbo 2006)", "Igbo Holy Bible", "ibo", "Igbo", "world", "Nigeria", "beblia", "Igbo2006Bible.xml", "Bible Society of Nigeria", "Terbuka", "Igbo Holy Bible (2006).", "https://www.bible.com/bible"),
]


def prepare_git_sparse_repo(repo_url: str, target_dir: Path, files: list[str]) -> bool:
    """Clones or updates a sparse GitHub checkout containing only requested files."""
    if not files:
        return True
    target_dir.parent.mkdir(parents=True, exist_ok=True)
    if not (target_dir / ".git").is_dir():
        cmd = [
            "git", "clone", "--depth", "1", "--filter=blob:none", "--no-checkout",
            repo_url, str(target_dir),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(f"[WARN] git clone failed for {repo_url}: {res.stderr.strip()}")
            return False
    res = subprocess.run(
        ["git", "-C", str(target_dir), "sparse-checkout", "set", "--no-cone", *files],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        print(f"[WARN] sparse-checkout set failed: {res.stderr.strip()}")
        return False
    res = subprocess.run(
        ["git", "-C", str(target_dir), "checkout"],
        capture_output=True, text=True,
    )
    if res.returncode != 0:
        print(f"[WARN] git checkout failed: {res.stderr.strip()}")
        return False
    return True


def fetch_url_with_retry(url: str, dest: Path, retries: int = 3) -> Path:
    if dest.is_file() and dest.stat().st_size > 1024:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "SabatKu-BiblePackBuilder/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                raw = resp.read()
            tmp = dest.with_suffix(dest.suffix + ".tmp")
            tmp.write_bytes(raw)
            tmp.replace(dest)
            return dest
        except Exception as err:
            last_err = err
            time.sleep(1.5 * attempt)
    raise RuntimeError(f"Failed fetching {url}: {last_err}")


def clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    return re.sub(r"\s+", " ", raw).strip()


def canonical_book_name(spec: BibleSpec, sort_num: int, source_name: str | None = None) -> str:
    idx = sort_num - 1
    if source_name:
        cleaned = clean_text(source_name)
        if cleaned:
            # Normalize ALL CAPS HelloAO names (e.g. "KEJADIAN" -> "Kejadian") for clean UI titles
            if cleaned.isupper() and len(cleaned) > 3:
                return cleaned.title()
            return cleaned
    if spec.category in ("id_national", "id_regional"):
        return BOOKS_ID[idx]
    return BOOKS_EN[idx]


def parse_beblia_xml(spec: BibleSpec, xml_path: Path) -> tuple[list[tuple], list[tuple]]:
    raw = xml_path.read_text(encoding="utf-8-sig", errors="replace")
    root = ET.fromstring(raw)
    books_meta: dict[int, int] = {}
    verses_map: dict[tuple[str, int, int], str] = {}

    for book_el in root.findall(".//book"):
        num_str = book_el.attrib.get("number")
        if not num_str or not num_str.isdigit():
            continue
        sort_num = int(num_str)
        if sort_num < 1 or sort_num > 66:
            continue
        code = CANONICAL_CODES[sort_num - 1]
        max_ch = books_meta.get(sort_num, 0)
        for ch_el in book_el.findall("./chapter"):
            ch_str = ch_el.attrib.get("number")
            if not ch_str or not ch_str.isdigit():
                continue
            ch_num = int(ch_str)
            if ch_num < 1:
                continue
            ch_has_verses = False
            for v_el in ch_el.findall("./verse"):
                v_str = v_el.attrib.get("number")
                if not v_str or not v_str.isdigit():
                    continue
                v_num = int(v_str)
                if v_num < 1:
                    continue
                text = clean_text("".join(v_el.itertext()))
                if text:
                    verses_map[(code, ch_num, v_num)] = text
                    ch_has_verses = True
            if ch_has_verses and ch_num > max_ch:
                max_ch = ch_num
        if max_ch > 0:
            books_meta[sort_num] = max_ch

    books_rows = [
        (CANONICAL_CODES[s - 1], CANONICAL_CODES[s - 1], canonical_book_name(spec, s), "OT" if s <= 39 else "NT", s, ch)
        for s, ch in sorted(books_meta.items())
    ]
    verses_rows = [
        (b, c, v, t)
        for (b, c, v), t in sorted(verses_map.items(), key=lambda kv: (CODE_TO_SORT[kv[0][0]], kv[0][1], kv[0][2]))
    ]
    return books_rows, verses_rows


def extract_helloao_verse_text(item: dict) -> str:
    content = item.get("text")
    if isinstance(content, str):
        return clean_text(content)
    parts = item.get("content")
    if isinstance(parts, list):
        buf: list[str] = []
        for p in parts:
            if isinstance(p, str):
                buf.append(p)
            elif isinstance(p, dict) and "text" in p and isinstance(p["text"], str):
                buf.append(p["text"])
        return clean_text(" ".join(buf))
    return ""


def parse_helloao_json(spec: BibleSpec, json_path: Path) -> tuple[list[tuple], list[tuple]]:
    data = json.loads(json_path.read_text(encoding="utf-8"))
    books_meta: dict[int, tuple[str, int]] = {}
    verses_map: dict[tuple[str, int, int], str] = {}

    for book_obj in data.get("books", []):
        code = str(book_obj.get("id") or "").upper()
        if code not in CODE_TO_SORT:
            continue
        sort_num = CODE_TO_SORT[code]
        bname = canonical_book_name(spec, sort_num, book_obj.get("commonName") or book_obj.get("name"))
        max_ch = 0
        for ch_entry in book_obj.get("chapters", []):
            ch_body = ch_entry.get("chapter") if isinstance(ch_entry.get("chapter"), dict) else ch_entry
            ch_num = ch_body.get("number")
            if not isinstance(ch_num, int) or ch_num < 1:
                continue
            ch_has_verses = False
            for item in ch_body.get("content", []):
                if not isinstance(item, dict) or item.get("type") != "verse":
                    continue
                v_num = item.get("number")
                if not isinstance(v_num, int) or v_num < 1:
                    continue
                text = extract_helloao_verse_text(item)
                if text:
                    verses_map[(code, ch_num, v_num)] = text
                    ch_has_verses = True
            if ch_has_verses and ch_num > max_ch:
                max_ch = ch_num
        if max_ch > 0:
            books_meta[sort_num] = (bname, max_ch)

    books_rows = [
        (CANONICAL_CODES[s - 1], CANONICAL_CODES[s - 1], name, "OT" if s <= 39 else "NT", s, ch)
        for s, (name, ch) in sorted(books_meta.items())
    ]
    verses_rows = [
        (b, c, v, t)
        for (b, c, v), t in sorted(verses_map.items(), key=lambda kv: (CODE_TO_SORT[kv[0][0]], kv[0][1], kv[0][2]))
    ]
    return books_rows, verses_rows


def parse_scrollmapper_json(spec: BibleSpec, json_path: Path) -> tuple[list[tuple], list[tuple]]:
    data = json.loads(json_path.read_text(encoding="utf-8-sig"))
    raw_books = data.get("books", [])
    books_rows: list[tuple] = []
    verses_map: dict[tuple[str, int, int], str] = {}

    is_ot_only = len(raw_books) == 39
    is_nt_only = len(raw_books) == 27
    for idx, book_obj in enumerate(raw_books):
        if is_nt_only:
            sort_num = 40 + idx
        else:
            sort_num = idx + 1
        if sort_num < 1 or sort_num > 66:
            continue
        code = CANONICAL_CODES[sort_num - 1]
        bname = canonical_book_name(spec, sort_num, book_obj.get("name"))
        max_ch = 0
        for ch_obj in book_obj.get("chapters", []):
            ch_num = ch_obj.get("chapter")
            if not isinstance(ch_num, int) or ch_num < 1:
                continue
            ch_has_verses = False
            for v_obj in ch_obj.get("verses", []):
                v_num = v_obj.get("verse")
                if not isinstance(v_num, int) or v_num < 1:
                    continue
                text = clean_text(v_obj.get("text"))
                if text:
                    verses_map[(code, ch_num, v_num)] = text
                    ch_has_verses = True
            if ch_has_verses and ch_num > max_ch:
                max_ch = ch_num
        if max_ch > 0:
            books_rows.append((code, code, bname, "OT" if sort_num <= 39 else "NT", sort_num, max_ch))

    verses_rows = [
        (b, c, v, t)
        for (b, c, v), t in sorted(verses_map.items(), key=lambda kv: (CODE_TO_SORT[kv[0][0]], kv[0][1], kv[0][2]))
    ]
    return books_rows, verses_rows


def build_sqlite_and_zip(spec: BibleSpec, books_rows: list[tuple], verses_rows: list[tuple]) -> dict:
    assert 1 <= len(books_rows) <= 66, f"{spec.id}: invalid books count {len(books_rows)}"
    assert len(verses_rows) >= 500, f"{spec.id}: too few verses {len(verses_rows)}"

    work_dir = CACHE_DIR / "db_build"
    work_dir.mkdir(parents=True, exist_ok=True)
    db_path = work_dir / f"bible-{spec.id}.db"
    if db_path.exists():
        db_path.unlink()

    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        PRAGMA journal_mode=OFF;
        PRAGMA synchronous=OFF;
        PRAGMA page_size=4096;
        PRAGMA user_version=1;
        CREATE TABLE books(code TEXT PRIMARY KEY, osis TEXT, name TEXT, testament TEXT, sort INTEGER, chapters INTEGER);
        CREATE TABLE verses(book TEXT, chapter INTEGER, verse INTEGER, text TEXT, PRIMARY KEY(book, chapter, verse));
        CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT);
        CREATE VIRTUAL TABLE verse_search USING fts4(text, book, chapter, verse, tokenize=unicode61);
        """
    )
    conn.executemany("INSERT INTO books VALUES(?,?,?,?,?,?)", books_rows)
    conn.executemany("INSERT INTO verses VALUES(?,?,?,?)", verses_rows)
    conn.execute("INSERT INTO verse_search SELECT text, book, chapter, verse FROM verses")
    conn.executemany(
        "INSERT INTO metadata VALUES(?,?)",
        [
            ("translation", spec.id),
            ("abbreviation", spec.abbreviation),
            ("name", spec.name),
            ("language", spec.language_code),
            ("publisher", spec.publisher),
            ("copyright", spec.rights_summary),
        ],
    )
    assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    conn.commit()
    conn.close()

    db_bytes = db_path.read_bytes()
    db_sha = hashlib.sha256(db_bytes).hexdigest()
    installed_bytes = len(db_bytes)

    zip_path = DIST_DIR / f"bible-{spec.id}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        zf.write(db_path, arcname=f"bible-{spec.id}.db")
    db_path.unlink(missing_ok=True)

    zip_bytes = zip_path.read_bytes()
    zip_sha = hashlib.sha256(zip_bytes).hexdigest()

    book_sorts = {b[4] for b in books_rows}
    if len(books_rows) == 66:
        scope = "FULL_66"
    elif book_sorts.issubset(set(range(40, 67))) and len(books_rows) == 27:
        scope = "NT_27"
    elif book_sorts.issubset(set(range(1, 40))) and len(books_rows) == 39:
        scope = "OT_39"
    else:
        scope = "PARTIAL"

    return {
        "id": spec.id,
        "abbreviation": spec.abbreviation,
        "name": spec.name,
        "nativeName": spec.native_name,
        "languageCode": spec.language_code,
        "languageLabel": spec.language_label,
        "category": spec.category,
        "region": spec.region,
        "scope": scope,
        "bookCount": len(books_rows),
        "verseCount": len(verses_rows),
        "compressedBytes": len(zip_bytes),
        "installedBytes": installed_bytes,
        "zipSha256": zip_sha,
        "dbSha256": db_sha,
        "downloadUrl": f"{RELEASE_BASE_URL}/bible-{spec.id}.zip",
        "publisher": spec.publisher,
        "licenseBadge": spec.license_badge,
        "rightsSummary": spec.rights_summary,
        "sourceUrl": spec.source_url,
    }


def process_spec(spec: BibleSpec, beblia_dir: Path, scrollmapper_dir: Path, helloao_dir: Path) -> tuple[BibleSpec, dict | None, str | None]:
    try:
        if spec.source_kind == "beblia":
            p = beblia_dir / spec.source_ref
            if not p.is_file():
                p = fetch_url_with_retry(
                    f"https://raw.githubusercontent.com/Beblia/Holy-Bible-XML-Format/master/{spec.source_ref}",
                    beblia_dir / spec.source_ref,
                )
            books_rows, verses_rows = parse_beblia_xml(spec, p)
        elif spec.source_kind == "scrollmapper":
            rel = f"formats/json/{spec.source_ref}"
            p = scrollmapper_dir / rel
            if not p.is_file():
                p = fetch_url_with_retry(
                    f"https://raw.githubusercontent.com/scrollmapper/bible_databases/master/{rel}",
                    p,
                )
            books_rows, verses_rows = parse_scrollmapper_json(spec, p)
        elif spec.source_kind == "helloao":
            p = helloao_dir / f"{spec.source_ref}.simple.json"
            p = fetch_url_with_retry(
                f"https://bible.helloao.org/api/{spec.source_ref}/complete.simple.json",
                p,
            )
            books_rows, verses_rows = parse_helloao_json(spec, p)
        else:
            raise ValueError(f"Unknown source_kind: {spec.source_kind}")

        meta = build_sqlite_and_zip(spec, books_rows, verses_rows)
        return spec, meta, None
    except Exception as err:
        return spec, None, str(err)


def main() -> int:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)

    beblia_dir = CACHE_DIR / "beblia"
    scrollmapper_dir = CACHE_DIR / "scrollmapper"
    helloao_dir = CACHE_DIR / "helloao"
    helloao_dir.mkdir(parents=True, exist_ok=True)

    beblia_files = [s.source_ref for s in SPECS if s.source_kind == "beblia"]
    scrollmapper_files = [f"formats/json/{s.source_ref}" for s in SPECS if s.source_kind == "scrollmapper"]

    print(f"Preparing sparse checkout for {len(beblia_files)} Beblia XMLs...")
    prepare_git_sparse_repo("https://github.com/Beblia/Holy-Bible-XML-Format.git", beblia_dir, beblia_files)

    print(f"Preparing sparse checkout for {len(scrollmapper_files)} Scrollmapper JSONs...")
    prepare_git_sparse_repo("https://github.com/scrollmapper/bible_databases.git", scrollmapper_dir, scrollmapper_files)

    # First fetch HelloAO JSONs safely with bounded workers
    helloao_specs = [s for s in SPECS if s.source_kind == "helloao"]
    print(f"Fetching {len(helloao_specs)} HelloAO translations...")
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        futs = [
            ex.submit(
                fetch_url_with_retry,
                f"https://bible.helloao.org/api/{s.source_ref}/complete.simple.json",
                helloao_dir / f"{s.source_ref}.simple.json",
            )
            for s in helloao_specs
        ]
        for f in concurrent.futures.as_completed(futs):
            try:
                f.result()
            except Exception as err:
                print(f"[WARN] HelloAO prefetch issue: {err}")

    print(f"Compiling & verifying {len(SPECS)} Bible SQLite+ZIP packs...")
    results_by_id: dict[str, dict] = {}
    errors: list[tuple[str, str]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:
        for spec, meta, err in ex.map(lambda s: process_spec(s, beblia_dir, scrollmapper_dir, helloao_dir), SPECS):
            if meta is not None:
                results_by_id[spec.id] = meta
                mb = meta["compressedBytes"] / (1024 * 1024)
                print(f"  [OK] {spec.id:10} | {meta['abbreviation']:8} | {meta['bookCount']:2} books | {meta['verseCount']:5} verses | {mb:.2f} MB")
            else:
                errors.append((spec.id, err or "unknown error"))
                print(f"  [FAIL] {spec.id}: {err}")

    # Preserve deterministic SPECS order
    ordered_versions = [results_by_id[s.id] for s in SPECS if s.id in results_by_id]
    catalog = {
        "schemaVersion": 1,
        "releaseTag": RELEASE_TAG,
        "updatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(ordered_versions),
        "versions": ordered_versions,
    }
    catalog_text = json.dumps(catalog, ensure_ascii=False, indent=2)
    (DIST_DIR / "bible_catalog.json").write_text(catalog_text, encoding="utf-8")

    ANDROID_SEED.parent.mkdir(parents=True, exist_ok=True)
    ANDROID_SEED.write_text(catalog_text, encoding="utf-8")

    total_zip_mb = sum(v["compressedBytes"] for v in ordered_versions) / (1024 * 1024)
    print(f"\nDONE! Built {len(ordered_versions)} / {len(SPECS)} Bible packs ({total_zip_mb:.1f} MB total ZIP).")
    print(f"Catalog written to:\n  - {DIST_DIR / 'bible_catalog.json'}\n  - {ANDROID_SEED}")
    if errors:
        print(f"Failed ({len(errors)}): {errors}")
        return 1 if len(ordered_versions) < 50 else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
