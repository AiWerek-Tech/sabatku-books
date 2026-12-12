#!/usr/bin/env python3
"""
Builds and validates the SabatKu Sacred Horizons release pack (sabatku-horizons-v1).
Supports BOTH CSV spreadsheets (Excel / Google Sheets) AND JSON manifests, and
searches raw photos across horizons/raw/{,kecamatan,kabupaten,provinsi,nusantara}/.

Usage:
    python scripts/build-horizons-release.py --csv horizons/horizons_catalog.csv --require-license
    python scripts/build-horizons-release.py --manifest horizons/horizons_manifest.json
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import shutil
import subprocess
import sys
from pathlib import Path

SUPPORTED_EXTS = (".webp", ".jpg", ".jpeg", ".png")
RAW_SUBFOLDERS = ("", "kecamatan", "kabupaten", "provinsi", "nusantara", "district", "regency", "province", "national")
VALID_LEVELS = {"district", "regency", "province", "national"}
TARGET_WIDTH = 1280
TARGET_HEIGHT = 800
WEBP_QUALITY = 82
DEFAULT_BASE_URL = "https://github.com/AiWerek-Tech/sabatku-books/releases/download/sabatku-horizons-v1/"


def convert_to_webp(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        from PIL import Image, ImageOps  # type: ignore

        with Image.open(src) as img:
            img = ImageOps.exif_transpose(img).convert("RGB")
            fitted = ImageOps.fit(img, (TARGET_WIDTH, TARGET_HEIGHT), method=Image.Resampling.LANCZOS)
            fitted.save(dst, format="WEBP", quality=WEBP_QUALITY, method=6)
            return
    except ImportError:
        pass

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError(
            "Neither Pillow (PIL) nor ffmpeg is installed. Install Pillow (`pip install pillow`) or ensure ffmpeg is on PATH."
        )
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(src),
        "-vf",
        f"scale={TARGET_WIDTH}:{TARGET_HEIGHT}:force_original_aspect_ratio=increase,crop={TARGET_WIDTH}:{TARGET_HEIGHT}",
        "-c:v",
        "libwebp",
        "-quality",
        str(WEBP_QUALITY),
        str(dst),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {src.name}: {proc.stderr.strip()}")


def find_source_photo(raw_dir: Path, scene_id: str, declared_file: str) -> Path | None:
    stem = Path(declared_file).stem or scene_id
    search_dirs = [raw_dir / sub if sub else raw_dir for sub in RAW_SUBFOLDERS]
    for folder in search_dirs:
        if not folder.is_dir():
            continue
        direct = folder / declared_file
        if direct.is_file():
            return direct
        for base in dict.fromkeys([scene_id, stem]):
            for ext in SUPPORTED_EXTS:
                candidate = folder / f"{base}{ext}"
                if candidate.is_file():
                    return candidate
    return None


def split_tags(raw: str) -> list[str]:
    if not raw:
        return []
    parts = [p.strip().lower() for p in raw.replace(",", ";").split(";")]
    return [p for p in parts if p]


def parse_float(raw: str, default: float | None = None) -> float | None:
    text = (raw or "").strip()
    if not text:
        return default
    try:
        return float(text)
    except ValueError:
        return default


def load_from_csv(csv_path: Path) -> dict:
    scenes: list[dict] = []
    default_fallback_id: str | None = None
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            sid = (row.get("id") or "").strip()
            if not sid or sid.startswith("#"):
                continue
            level = (row.get("level") or "regency").strip().lower()
            level_map = {
                "kecamatan": "district",
                "distrik": "district",
                "kabupaten": "regency",
                "kota": "regency",
                "provinsi": "province",
                "nusantara": "national",
            }
            level = level_map.get(level, level)
            if level not in VALID_LEVELS:
                raise ValueError(f"Scene '{sid}': level tidak dikenal '{level}' (gunakan district/regency/province/national)")

            lat = parse_float(row.get("lat", ""))
            lon = parse_float(row.get("lon", ""))
            radius_km = parse_float(row.get("radius_km", ""))
            focal_y = parse_float(row.get("focal_y", ""), 0.42) or 0.42

            match_obj: dict = {
                "districts": split_tags(row.get("districts", "")),
                "regencies": split_tags(row.get("regencies", "")),
                "provinces": split_tags(row.get("provinces", "")),
                "country": (row.get("country") or "ID").strip().upper() or "ID",
            }
            if lat is not None and lon is not None:
                match_obj["lat"] = lat
                match_obj["lon"] = lon
            if radius_km is not None and radius_km > 0:
                match_obj["radiusKm"] = radius_km

            scene = {
                "id": sid,
                "level": level,
                "titleId": (row.get("title_id") or "").strip(),
                "titleEn": (row.get("title_en") or "").strip() or (row.get("title_id") or "").strip(),
                "locationLabel": (row.get("location_label") or "").strip(),
                "file": (row.get("file") or f"{sid}.webp").strip(),
                "focalY": max(0.15, min(0.85, focal_y)),
                "credit": (row.get("credit") or "").strip(),
                "license": (row.get("license") or "").strip(),
                "sourceUrl": (row.get("source_url") or "").strip(),
                "match": match_obj,
            }
            scenes.append(scene)
            if level == "national" and default_fallback_id is None:
                default_fallback_id = sid

    return {
        "schemaVersion": 2,
        "baseUrl": DEFAULT_BASE_URL,
        "defaultFallbackId": default_fallback_id,
        "scenes": scenes,
    }


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Build SabatKu Sacred Horizons release assets (CSV or JSON).")
    parser.add_argument("--csv", type=Path, default=None, help="Input CSV catalog (Excel / Google Sheets export).")
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Input manifest JSON (used if --csv is not supplied).",
    )
    parser.add_argument("--raw", type=Path, default=repo_root / "horizons" / "raw", help="Root folder of raw location photos.")
    parser.add_argument("--out", type=Path, default=repo_root / "horizons" / "dist", help="Output release folder.")
    parser.add_argument("--strict", action="store_true", help="Fail if any catalog scene is missing its photo in --raw.")
    parser.add_argument(
        "--require-license",
        action="store_true",
        help="Fail if any published scene is missing credit or license attribution.",
    )
    args = parser.parse_args()

    default_csv = repo_root / "horizons" / "horizons_catalog.csv"
    default_json = repo_root / "horizons" / "horizons_manifest.json"
    example_json = repo_root / "horizons" / "horizons_manifest.example.json"

    if args.csv is not None:
        if not args.csv.is_file():
            print(f"[ERROR] File CSV tidak ditemukan: {args.csv}", file=sys.stderr)
            return 1
        data = load_from_csv(args.csv)
    elif args.manifest is not None:
        if not args.manifest.is_file():
            print(f"[ERROR] File manifest JSON tidak ditemukan: {args.manifest}", file=sys.stderr)
            return 1
        data = json.loads(args.manifest.read_text(encoding="utf-8"))
    elif default_csv.is_file():
        print(f"[INFO] Menggunakan katalog CSV: {default_csv}")
        data = load_from_csv(default_csv)
    elif default_json.is_file():
        print(f"[INFO] Menggunakan manifest JSON: {default_json}")
        data = json.loads(default_json.read_text(encoding="utf-8"))
    elif example_json.is_file():
        print(f"[INFO] Menggunakan contoh manifest: {example_json}")
        data = json.loads(example_json.read_text(encoding="utf-8"))
    else:
        print("[ERROR] Tidak ada file CSV atau manifest JSON ditemukan.", file=sys.stderr)
        return 1

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        print("[ERROR] Field 'scenes' kosong atau bukan array.", file=sys.stderr)
        return 1

    args.out.mkdir(parents=True, exist_ok=True)
    seen_ids: set[str] = set()
    published_scenes: list[dict] = []
    missing_photos: list[str] = []

    for scene in scenes:
        sid = str(scene.get("id", "")).strip()
        if not sid:
            print("[ERROR] Ada scene tanpa 'id'.", file=sys.stderr)
            return 1
        if sid in seen_ids:
            print(f"[ERROR] Duplikat scene id: {sid}", file=sys.stderr)
            return 1
        seen_ids.add(sid)

        declared_file = str(scene.get("file", f"{sid}.webp")).strip()
        out_name = f"{Path(declared_file).stem}.webp"
        src = find_source_photo(args.raw, sid, declared_file)

        if src is None:
            missing_photos.append(sid)
            if args.strict:
                print(f"[ERROR] Foto tidak ditemukan di {args.raw} untuk scene '{sid}' ({declared_file})", file=sys.stderr)
                return 1
            continue

        credit = str(scene.get("credit", "")).strip()
        license_text = str(scene.get("license", "")).strip()
        if args.require_license and (not credit or not license_text):
            print(f"[ERROR] Scene '{sid}' wajib memiliki 'credit' dan 'license' yang lengkap.", file=sys.stderr)
            return 1

        dst = args.out / out_name
        convert_to_webp(src, dst)
        kb = dst.stat().st_size / 1024.0
        level = str(scene.get("level", "regency"))
        print(f"[OK] [{level:8s}] {sid:22s} <- {src.name:28s} -> {out_name} ({kb:.1f} KB)")

        entry = dict(scene)
        entry["file"] = out_name
        published_scenes.append(entry)

    out_manifest = dict(data)
    out_manifest["schemaVersion"] = 2
    out_manifest["updatedAt"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out_manifest["scenes"] = published_scenes

    out_manifest_path = args.out / "horizons_manifest.json"
    out_manifest_path.write_text(json.dumps(out_manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print("")
    print(f"Manifest siap: {out_manifest_path} ({len(published_scenes)} scene aktif, {len(missing_photos)} belum ada foto)")
    if missing_photos:
        print(f"Belum ada foto di {args.raw}: {', '.join(missing_photos)}")
    print("")
    print("Perintah unggah ke GitHub Release:")
    print(
        '  gh release create sabatku-horizons-v1 horizons/dist/* --repo AiWerek-Tech/sabatku-books '
        '--title "SabatKu Sacred Horizons v1" --notes "Database foto lanskap multi-wilayah SabatKu"'
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
