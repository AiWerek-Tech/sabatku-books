# SabatKu Announcements (`announcements/`)

Semua pengumuman resmi, sorotan fitur, undangan kegiatan, kampanye pelayanan, dan pesan rohani SabatKu dikelola dari folder ini — tanpa perlu merilis ulang APK Android.

## Struktur Folder
- `announcements/items/<id>.json` — 1 berkas JSON per pengumuman.
- `announcements/assets/<file>.(png|jpg|webp)` — Gambar poster/banner/ilustrasi (maks 2 MiB; otomatis divalidasi & di-hash SHA-256 ke `public/announcements/assets/`).

## Template Cerdas (`template`)
1. `hero_poster` — Poster besar 16:9 dengan badge & overlay rapi (cocok untuk acara spesial / rilis besar).
2. `official_notice` — Pengumuman resmi dengan garis aksen prioritas (`normal` / `important` / `urgent`).
3. `feature_spotlight` — Sorotan fitur baru SabatKu dengan daftar manfaat & tombol deep-link.
4. `campaign_support` — Kampanye dukungan/pelayanan dengan `copyBox` terstruktur (1-ketuk salin nomor).
5. `event_invitation` — Undangan kegiatan/KKR/webinar dengan `eventMeta` (tanggal, jam, lokasi, penyelenggara).
6. `quote_message` — Pesan rohani / kutipan ayat bertipografi editorial serif.

## Opsi Pengiriman (`delivery`)
- `inbox` — Masuk ke halaman Notifikasi & Pengumuman + badge.
- `notification` — Masuk daftar + kirim Notifikasi Panel HP Android (mendukung `BigPictureStyle` bila ada gambar).
- `modal_and_notification` — Notifikasi Panel HP + Floating Modal Popup 1× saat pengguna membuka aplikasi (khusus info sangat penting).

## Deep-Link Internal yang Didukung (`primaryAction.target`)
`sabatku://today`, `sabatku://learn`, `sabatku://books`, `sabatku://bible`, `sabatku://sabbath`, `sabatku://sabbath-devotional`, `sabatku://church-calendar`, `sabatku://one-chapter`, `sabatku://prayer-777`, `sabatku://wop`, `sabatku://devotional`, `sabatku://dashboard-layout`, `sabatku://settings/notifications`, `sabatku://settings/app-update`.

## Build & Validasi
```bash
npm run build:content
npm test
```
