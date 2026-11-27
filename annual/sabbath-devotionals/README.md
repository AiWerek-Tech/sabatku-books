# Renungan Buka Sabat (`sabatku-books/annual/sabbath-devotionals`)

Folder ini adalah sumber resmi **Renungan Buka Sabat** untuk aplikasi Android SabatKu.
Setiap file JSON yang ditempatkan di folder ini dengan pola nama `YYYY-id.json` atau `YYYY-en.json` (misalnya `2026-id.json`, `2026-en.json`, `2027-id.json`) akan otomatis:

1. Divalidasi & dikemas ke `public/annual/sabbath-devotionals/<tahun>/<sha256>.json` oleh `npm run build` (`scripts/build-content.mjs`).
2. Didaftarkan ke `public/annual/catalog.json` dengan `kind: "sabbath-devotional"` dan checksum `sha256`.
3. Dideteksi otomatis oleh aplikasi Android SabatKu melalui `AnnualContentUpdates` setiap kali diperbarui di GitHub, lalu diunduh dan disimpan untuk dibaca **100% offline**.

## Format File (`YYYY-id.json` / `YYYY-en.json`)

Lihat contoh lengkap pada `example-2026-id.json.template`.

- `schemaVersion`: `1`
- `id`: ID unik alfanumerik/dash (contoh: `sabbath-opening-2026-id`)
- `year`: tahun (2026–2100)
- `language`: `"id"` atau `"en"`
- `title`: judul koleksi (contoh: `"Renungan Buka Sabat 2026"`)
- `series`: nama seri (contoh: `"Renungan Buka Sabat"`)
- `author`: penyusun / tim redaksi
- `attribution`: atribusi sumber
- `rightsStatus`: `"verified"` atau `"public-domain"`
- `offlineAllowed`: `true`
- `entries`: daftar 1–53 edisi mingguan:
  - `week` (int 1–53): nomor Sabat dalam tahun
  - `fridayDate` (`YYYY-MM-DD`): tanggal Jumat Buka Sabat
  - `sabbathDate` (`YYYY-MM-DD`): tanggal hari Sabat (Sabtu)
  - `title`: judul renungan
  - `theme` (opsional): kategori tema (mis. `"Penciptaan"`, `"Perhentian"`, `"Keluarga"`, `"Pengharapan"`)
  - `verseRef`: label referensi ayat tema (mis. `"Kejadian 2:2-3"`)
  - `verseBook` / `verseChapter` / `verseNumber` (opsional, kode kitab 3 huruf seperti `GEN`, `EXO`, `ISA`, `MRK`, `HEB` agar ayat bisa diketuk langsung ke Alkitab!)
  - `verseText` (opsional): jika dikosongkan dan `verseBook`/`verseChapter`/`verseNumber` diisi, aplikasi otomatis memuat teks Alkitab offline (TB / KJV)
  - `paragraphs`: array paragraf isi renungan (teks bersih; mendukung sorotan & catatan di aplikasi)
  - `reflectionQuestions` (opsional): array pertanyaan refleksi / diskusi keluarga Jumat petang
  - `prayer` (opsional): teks doa pembukaan Sabat
  - `furtherReadings` (opsional): array `{ "title", "book", "chapter", "verse" }` untuk bacaan Alkitab lanjutan
  - `author` (opsional): penulis khusus pekan tersebut
