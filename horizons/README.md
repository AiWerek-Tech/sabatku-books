# SabatKu Sacred Horizons — Kerangka Pengumpulan Foto Lokasi

Dokumen ini adalah kerangka resmi untuk mengumpulkan foto pemandangan ikonik dari berbagai wilayah Indonesia agar **Sacred Horizon Header** di Beranda SabatKu dapat **berganti otomatis tiap 8,5 detik** menampilkan beberapa sudut keindahan wilayah pengguna — mulai dari tingkat **Kecamatan/Distrik → Kabupaten/Kota → Provinsi**.

---

## 1. Struktur Folder Foto Mentah (`horizons/raw/`)

Simpan foto asli (`.jpg`, `.jpeg`, `.png`, atau `.webp`) ke folder sesuai tingkat wilayahnya:

```text
sabatku-books/horizons/
├── horizons_catalog.template.csv    <-- Template Excel / Google Sheets (salin ke horizons_catalog.csv)
├── horizons_manifest.example.json   <-- Contoh manifest JSON hasil akhir
└── raw/
    ├── kecamatan/                   <-- Foto tingkat Kecamatan/Distrik (mis. papua_sogokmo_01.jpg)
    ├── kabupaten/                   <-- Foto tingkat Kabupaten/Kota (mis. papua_jayawijaya_01.jpg)
    ├── provinsi/                    <-- Foto tingkat Provinsi (mis. papua_pegunungan_01.jpg)
    └── nusantara/                   <-- Foto umum Nusantara (fallback jika daerah belum ada foto)
```

> **Tip agar rotasi menarik & tidak membosankan:**
> Kumpulkan minimal **2–3 foto berbeda per wilayah** (misalnya: 1 foto kecamatan/kota + 1 foto ikon kabupaten + 1 foto ikon provinsi). Aplikasi SabatKu otomatis menggabungkan seluruh foto yang cocok dengan lokasi Waktu Sabat pengguna menjadi *playlist slideshow* hingga 8 foto!

---

## 2. Format Tabel Katalog (`horizons_catalog.csv`)

Salin [horizons_catalog.template.csv](./horizons_catalog.template.csv) menjadi **`horizons/horizons_catalog.csv`**, lalu buka dengan **Microsoft Excel** atau **Google Sheets**. Berikut arti setiap kolom:

| Kolom | Wajib? | Contoh Isi | Keterangan |
|---|---|---|---|
| `id` | **Wajib** | `papua_sogokmo_01` | ID unik huruf kecil + angka + `_` (tanpa spasi). |
| `level` | **Wajib** | `district` / `regency` / `province` / `national` | Tingkat wilayah: `district` (Kecamatan), `regency` (Kab/Kota), `province` (Provinsi), `national` (Umum). |
| `file` | **Wajib** | `papua_sogokmo_01.jpg` | Nama file foto di dalam `raw/` (atau subfolder-nya). |
| `title_id` | **Wajib** | `Perbukitan Sogokmo, Asotipo` | Nama tempat/pemandangan (Bahasa Indonesia). |
| `title_en` | Opsional | `Sogokmo Hills, Asotipo` | Nama tempat/pemandangan (Bahasa Inggris). |
| `location_label` | Opsional | `Sogokmo · Asotipo` | Label singkat yang muncul di chip kanan atas foto (maks ~24 karakter). |
| `districts` | Sesuai level | `sogokmo;asotipo;hubikosi` | Daftar nama kecamatan/distrik dipisah titik koma (`;`), huruf kecil. |
| `regencies` | Sesuai level | `jayawijaya;tolikara` | Daftar nama kabupaten/kota dipisah `;`, tanpa awalan `Kab.`/`Kota`. |
| `provinces` | Sesuai level | `papua pegunungan` | Nama provinsi dipisah `;`. |
| `country` | Wajib | `ID` | Kode negara ISO-2 (`ID`). |
| `lat`, `lon` | Disarankan | `-4.1150`, `138.9750` | Koordinat GPS pusat landmark (membantu pencocokan otomatis berbasis radius!). |
| `radius_km` | Opsional | `35` / `140` / `250` | Radius kecocokan GPS (km): ~30–50 km untuk kecamatan, ~120–160 km untuk kabupaten, ~200–300 km untuk provinsi. |
| `focal_y` | Opsional | `0.42` | Titik fokus vertikal (`0.15` = fokus langit atas, `0.42` = seimbang, `0.75` = fokus daratan bawah). |
| `credit` | **Wajib** | `Budi Santoso` / `Koleksi SabatKu` | Nama fotografer / pemilik foto / sumber untuk atribusi di aplikasi. |
| `license` | **Wajib** | `CC BY-SA 4.0` / `CC0` / `Koleksi SabatKu (Izin Resmi)` | Status hak cipta/lisensi foto. |
| `source_url` | Disarankan | `https://commons.wikimedia.org/...` | Tautan sumber asli foto (wajib HTTPS jika diisi). |
| `notes` | Opsional | `Pagi berkabut` | Catatan kurasi internal (tidak dikirim ke aplikasi). |

---

## 3. Standar Kualitas & Aturan Hak Cipta (Aman untuk Google Play)

### Standar Visual Foto Terbaik untuk Efek Lebur 4 Sisi:
- **Orientasi:** Wajib **Lanskap (Horizontal)**, ideal rasio **16:10 atau 16:9** dengan lebar minimal **1280 px**.
- **Komposisi:** Sisakan **langit/awan/kabut yang tenang di 35% bagian atas** (agar logo SabatKu & ikon status bar selalu jelas) dan pemandangan utama di tengah (`30%–70%`).
- **Hindari:** Teks/watermark di foto, kolase, foto vertikal (portrait), atau wajah manusia close-up.

### Lisensi Hak Cipta yang Aman Digunakan:
1. **Foto Pribadi / Tim SabatKu / Kontributor dengan Izin Tertulis** → isi `license`: `Koleksi SabatKu (Izin Resmi)`.
2. **Public Domain / CC0** (mis. Unsplash, Pexels, Pixabay, Wikimedia CC0) → isi `credit` nama fotografer + `license`: `CC0 / Public Domain` + `source_url`.
3. **Creative Commons Attribution (`CC BY 4.0` / `CC BY-SA 4.0`)** (mis. Wikimedia Commons / Openverse) → **WAJIB** isi `credit` nama fotografer, `license` persis seperti sumbernya, dan `source_url` asli!
4. **DILARANG:** Mengambil foto dari Google Images tanpa lisensi jelas, media berita, blog wisata berhak cipta, atau stok berbayar tanpa izin komersial.

---

## 4. Cara Build Otomatis & Unggah ke GitHub Release (`sabatku-horizons-v1`)

1. Taruh foto Anda di `horizons/raw/kecamatan/`, `kabupaten/`, `provinsi/`, atau `nusantara/`.
2. Isi daftar foto di `horizons/horizons_catalog.csv`.
3. Jalankan skrip builder otomatis:
   ```powershell
   python scripts/build-horizons-release.py --csv horizons/horizons_catalog.csv --require-license
   ```
   *(Skrip otomatis mengubah setiap foto menjadi **WebP 1280×800 ~65–90 KB**, mengecek kelengkapan lisensi/hak cipta, dan menghasilkan `horizons/dist/horizons_manifest.json` + seluruh file `.webp`!)*
4. Unggah ke GitHub Release:
   ```powershell
   gh release create sabatku-horizons-v1 horizons/dist/* --repo AiWerek-Tech/sabatku-books --title "SabatKu Sacred Horizons v1" --notes "Foto lanskap ikonik lokasi untuk Sacred Horizon Header SabatKu"
   ```
   *(Untuk pembaruan berikutnya, gunakan `gh release upload sabatku-horizons-v1 horizons/dist/* --repo AiWerek-Tech/sabatku-books --clobber`.)*
