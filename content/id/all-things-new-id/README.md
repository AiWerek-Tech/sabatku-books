# Segala Sesuatu Menjadi Baru — Nubuat Pengharapan (*All Things New—Prophecies of Hope*)

Edisi terjemahan Bahasa Indonesia lengkap standar **Gereja Masehi Advent Hari Ketujuh (GMAHK / IPH)** untuk buku misi resmi **OneVoice27 (#AllThingsNew)**.

## Status Pengerjaan

- **Status Naskah Terjemahan:** **100% Selesai** (`43/43` node, `63.835` kata, `438,3 KB`, `0` bagian pending)
- **Status Publikasi Katalog (`edition.json`):** `published` (`rights.status: "verified"`, `offlineAllowed: true`)
- **Teks Alkitab:** Seluruh 34 pasal Alkitab (Daniel 1–12 & Wahyu 1–22) menggunakan teks resmi **Alkitab Terjemahan Baru (TB) © Lembaga Alkitab Indonesia (LAI)** sesuai standar GMAHK di Indonesia.
- **Standar Istilah GMAHK:** Konsisten dengan literatur resmi *Indonesia Publishing House (IPH)* (*Kaabah/Bait Suci*, *Hari Pendamaian*, *Penghakiman pemeriksaan*, *Tanduk kecil*, *Pekabaran Tiga Malaikat*, *Injil yang kekal*, *Tanda binatang*, *Meterai Allah*, *Patung binatang*, *Babel rohani*, *Umat yang sisa*, *Sabat hari ketujuh*, penanggalan `SM`/`M`, serta pelestarian penanda paragraf kanonis `[ATN X.Y]`).

## Informasi Sumber Resmi

- **Judul Inggris:** *All Things New—Prophecies of Hope* (Kode: `ATN`)
- **Penulis:** Shane Anderson
- **Penerbit Asli:** Review and Herald Publishing Association, Silver Spring, MD (2027)
- **Sumber EGW Writings:** https://m.egwwritings.org/en/book/14894/info (Daftar Isi: https://m.egwwritings.org/en/book/14894/toc)
- **Halaman Resmi OneVoice27:** https://onevoice27.org/allthingsnewbook
- **Work ID SabatKu:** `work:all-things-new` (terhubung ke `egw-writings:14894`)
- **Edition ID SabatKu:** `edition:all-things-new:id:sabatku`
- **Sampul Publik:** `assets/covers/all-things-new.jpg` → `https://aiwerek-tech.github.io/sabatku-books/assets/covers/all-things-new.jpg`

## Struktur Berkas (`43` node — Terjemahan Penuh)

| Bagian | Rentang Berkas | Cakupan & Referensi EGW `paraId` |
|---|---|---|
| Informasi Buku | `nodes/00-informasi-buku.md` | Informasi edisi, penulis, & atribusi Alkitab TB LAI |
| Bagian I — Kitab Daniel | `nodes/01-bagian-daniel.md` s.d. `nodes/daniel-12.md` | Pendahuluan, Cara Menggunakan Buku Ini, Daniel 1–12 lengkap (TB LAI + semua Catatan Tambahan & Tafsiran, `14894.17` – `14894.585`) |
| Bagian II — Kitab Wahyu | `nodes/20-bagian-wahyu.md` s.d. `nodes/wahyu-22.md` | Pendahuluan, Tentang Kitab Wahyu, Struktur Kiastik Wahyu, Wahyu 1–22 lengkap (TB LAI + semua Catatan Tambahan & Tafsiran, `14894.619` – `14894.1680`) |
| Glosarium Istilah & Simbol | `nodes/99-glosarium.md` | Seluruh 60 entri glosarium istilah & lambang Daniel–Wahyu (`14894.1707` – `14894.1775`) |

## Langkah Aktivasi Publikasi ke Aplikasi SabatKu

Setelah izin penerbitan resmi terverifikasi:

1. Di `edition.json`, ubah:
   - `"status": "published"`
   - `"rights.status": "verified"`
   - `"rights.offlineAllowed": true`
2. Jalankan validasi & pengujian penuh:
   ```bash
   npm run validate
   npm run build:content
   npm test
   ```
3. Commit dan push ke branch `main`. GitHub Actions (`content.yml`) akan menerbitkannya ke GitHub Pages, dan aplikasi SabatKu otomatis menampilkan edisi Bahasa Indonesia ini bagi pengguna Bahasa Indonesia di **Perpustakaan Buku** maupun **OneVoice27**.
