# Unggah paket rilis SabatKu Sacred Horizon (horizons_manifest.json + semua foto WebP regional)
# ke GitHub Release `sabatku-horizons-v1` pada repositori AiWerek-Tech/sabatku-books.
# Dilengkapi pemeriksaan login GitHub CLI, unggah bertahap anti rate-limit, dan verifikasi live URL.

param(
    [switch]$ForceAll
)

$ErrorActionPreference = "Continue"
$repo = "AiWerek-Tech/sabatku-books"
$tag = "sabatku-horizons-v1"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$distDir = Join-Path $scriptDir "dist"
$manifestPath = Join-Path $distDir "horizons_manifest.json"
$catalogPath = Join-Path $scriptDir "horizons_catalog.csv"

Write-Host "=== SabatKu Sacred Horizon Release Uploader ($tag) ===" -ForegroundColor Cyan

# 1. Verifikasi berkas siap unggah
if (-not (Test-Path $manifestPath)) {
    Write-Host "ERROR: $manifestPath tidak ditemukan. Jalankan build-horizons-release.py terlebih dahulu." -ForegroundColor Red
    exit 1
}

$webpFiles = @(Get-ChildItem $distDir -Filter "*.webp" | Sort-Object Name)
if ($webpFiles.Count -eq 0) {
    Write-Host "ERROR: Tidak ada berkas .webp di $distDir." -ForegroundColor Red
    exit 1
}
Write-Host "Berkas siap unggah: 1 manifest + $($webpFiles.Count) foto WebP HD." -ForegroundColor Gray

# 2. Verifikasi autentikasi GitHub CLI
$authOut = gh auth status 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Sesi login GitHub CLI (gh) sudah kedaluwarsa atau belum aktif." -ForegroundColor Yellow
    Write-Host "Silakan perbarui autentikasi terlebih dahulu dengan menjalankan:" -ForegroundColor White
    Write-Host "  gh auth refresh -h github.com" -ForegroundColor Green
    Write-Host "  (atau jika diminta login ulang: gh auth login)" -ForegroundColor DarkGray
    Write-Host ""
    Write-Host "Setelah berhasil login, jalankan ulang skrip ini:" -ForegroundColor White
    Write-Host "  powershell -ExecutionPolicy Bypass -File `"$($MyInvocation.MyCommand.Path)`"" -ForegroundColor Green
    exit 1
}
Write-Host "Autentikasi GitHub CLI aktif." -ForegroundColor Green

function Get-ExistingAssetNames($releaseTag) {
    $names = @{}
    $out = gh release view $releaseTag --repo $repo --json assets --jq ".assets[].name" 2>$null
    if ($LASTEXITCODE -eq 0 -and $out) {
        foreach ($line in ($out -split "`r?`n")) {
            $trimmed = $line.Trim()
            if ($trimmed) { $names[$trimmed] = $true }
        }
    }
    return $names
}

function Invoke-GhWithRetry([scriptblock]$action, [string]$label) {
    $maxRetries = 5
    for ($attempt = 1; $attempt -le $maxRetries; $attempt++) {
        $output = & $action 2>&1 | Out-String
        if ($LASTEXITCODE -eq 0) {
            return $true
        }
        Write-Host "[$label] Percobaan $attempt/$maxRetries gagal: $($output.Trim())" -ForegroundColor Yellow
        $waitSec = if ($output -match "secondary rate limit|HTTP 403|HTTP 429") { 70 } else { 12 }
        Write-Host "[$label] Menunggu $waitSec detik sebelum mencoba ulang..." -ForegroundColor DarkYellow
        Start-Sleep -Seconds $waitSec
    }
    throw "Gagal mengunggah setelah $maxRetries percobaan pada $label."
}

# 3. Buat atau perbarui GitHub Release
$releaseTitle = "SabatKu Sacred Horizon Location Pack v1 ($($webpFiles.Count) Indonesian Horizons)"
$releaseNotes = @"
Koleksi resmi $($webpFiles.Count) foto lanskap ikonik Nusantara (tingkat Kecamatan, Kabupaten/Kota, Provinsi, dan Nasional) berlisensi terbuka (CC0 / Public Domain / CC BY / CC BY-SA) lengkap dengan atribusi fotografer dan sumber.

Digunakan otomatis oleh dashboard SabatKu Sanctuary 3.5+ untuk slideshow latar lokasi Sacred Horizon sesuai lokasi Waktu Sabat pengguna.

- Manifest: ``horizons_manifest.json`` (schema v2)
- Katalog atribusi & lisensi: ``horizons_catalog.csv``
- Format gambar: WebP 1280x800 teroptimasi
"@

$coreFiles = @($manifestPath)
if (Test-Path $catalogPath) {
    $coreFiles += $catalogPath
}

gh release view $tag --repo $repo *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Membuat GitHub Release $tag di $repo..." -ForegroundColor Cyan
    Invoke-GhWithRetry {
        gh release create $tag $coreFiles --repo $repo --target main --title $releaseTitle --notes $releaseNotes
    } "create:${tag}" | Out-Null
    Start-Sleep -Seconds 4
} else {
    Write-Host "Release $tag sudah ada. Memperbarui manifest & katalog utama..." -ForegroundColor Cyan
    Invoke-GhWithRetry {
        gh release upload $tag $coreFiles --repo $repo --clobber
    } "core:${tag}" | Out-Null
    Start-Sleep -Seconds 4
}

# 4. Unggah seluruh berkas WebP dalam batch aman (15 berkas per batch)
$existing = if ($ForceAll) { @{} } else { Get-ExistingAssetNames $tag }
$remaining = @($webpFiles | Where-Object { -not $existing.ContainsKey($_.Name) })
$already = $webpFiles.Count - $remaining.Count
Write-Host "[$tag] Total WebP=$($webpFiles.Count), sudah ada=$already, akan diunggah=$($remaining.Count)" -ForegroundColor Cyan

$batchSize = 15
for ($i = 0; $i -lt $remaining.Count; $i += $batchSize) {
    $end = [Math]::Min($i + $batchSize - 1, $remaining.Count - 1)
    $batch = @($remaining[$i..$end] | ForEach-Object { $_.FullName })
    $doneSoFar = $already + $end + 1
    $rangeLabel = "${tag}:$($i + 1)-$($end + 1)"
    Write-Host "[$tag] Mengunggah $($already + $i + 1)..$doneSoFar / $($webpFiles.Count)..."
    Invoke-GhWithRetry {
        gh release upload $tag $batch --repo $repo --clobber
    } $rangeLabel | Out-Null
    if ($end -lt $remaining.Count - 1) {
        Start-Sleep -Seconds 10
    }
}

# 5. Verifikasi live URL manifest
$manifestUrl = "https://github.com/$repo/releases/download/$tag/horizons_manifest.json"
Write-Host ""
Write-Host "Memverifikasi live URL manifest: $manifestUrl" -ForegroundColor Cyan
try {
    $resp = Invoke-WebRequest -Uri $manifestUrl -Method Head -MaximumRedirection 5 -TimeoutSec 20 -UseBasicParsing
    Write-Host "OK! HTTP $($resp.StatusCode) - Manifest aktif dan siap dipakai otomatis oleh aplikasi SabatKu!" -ForegroundColor Green
} catch {
    Write-Host "Peringatan: Verifikasi HEAD belum berhasil ($($_.Exception.Message)). Periksa halaman release di GitHub." -ForegroundColor Yellow
}

$finalAssets = Get-ExistingAssetNames $tag
Write-Host ""
Write-Host "SELESAI! Release $tag aktif di https://github.com/$repo/releases/tag/$tag ($($finalAssets.Count) aset terpublikasi)." -ForegroundColor Green
