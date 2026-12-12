# Unggah seluruh paket rilis Alkitab (`bible_catalog.json` + `bible-*.zip`)
# ke GitHub Release `bible-packs-v1` pada repositori AiWerek-Tech/sabatku-books.
# Memakai REST API GitHub via token `gh auth token` + Invoke-RestMethod (Schannel TLS).

param(
    [switch]$ForceAll
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$repo = "AiWerek-Tech/sabatku-books"
$tag = "bible-packs-v1"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$distDir = Join-Path $scriptDir "dist"
$catalogPath = Join-Path $distDir "bible_catalog.json"

Write-Host "=== SabatKu Bible Packs Release Uploader ($tag) ===" -ForegroundColor Cyan

if (-not (Test-Path $catalogPath)) {
    throw "ERROR: $catalogPath tidak ditemukan. Jalankan scripts/build-bible-packs-release.py terlebih dahulu."
}

$zipFiles = @(Get-ChildItem $distDir -Filter "bible-*.zip" | Sort-Object Name)
if ($zipFiles.Count -eq 0) {
    throw "ERROR: Tidak ada berkas bible-*.zip di $distDir."
}

$token = (gh auth token 2>$null | Out-String).Trim()
if (-not $token) {
    throw "Token GitHub CLI tidak ditemukan. Jalankan `gh auth login` atau `gh auth refresh -h github.com`."
}

$apiHeaders = @{
    Authorization = "Bearer $token"
    Accept        = "application/vnd.github+json"
    "User-Agent"  = "SabatKu-Release-Uploader/1.0"
}

function Invoke-ApiRetry([scriptblock]$Action, [string]$Label) {
    $maxAttempts = 5
    for ($attempt = 1; $attempt -le $maxAttempts; $attempt++) {
        try {
            return (& $Action)
        } catch {
            $msg = $_.Exception.Message
            Write-Host "[$Label] Percobaan $attempt/$maxAttempts gagal: $msg" -ForegroundColor Yellow
            if ($attempt -eq $maxAttempts) { throw }
            $wait = if ($msg -match "403|429") { 45 } else { 8 }
            Start-Sleep -Seconds $wait
        }
    }
}

# 1. Dapatkan atau buat release tag `bible-packs-v1`
$release = $null
try {
    $release = Invoke-RestMethod -Uri "https://api.github.com/repos/$repo/releases/tags/$tag" -Headers $apiHeaders -TimeoutSec 30
    Write-Host "Release $tag ditemukan (ID=$($release.id))." -ForegroundColor Green
} catch {
    Write-Host "Membuat release baru $tag di $repo..." -ForegroundColor Cyan
    $bodyJson = @{
        tag_name         = $tag
        target_commitish = "main"
        name             = "SabatKu Multi-Version Bible Packs v1 ($($zipFiles.Count) Translations)"
        body             = @"
Koleksi lengkap $($zipFiles.Count) terjemahan Alkitab siap unduh offline untuk SabatKu (Indonesia Nasional, Bahasa Daerah Nusantara, Inggris, & Bahasa Dunia).

- Format: SQLite siap-pakai (``bible-<id>.db`` dengan FTS4 ``verse_search``) terkompresi ZIP + verifikasi ganda SHA-256
- Katalog manifest: ``bible_catalog.json``
"@
        draft            = $false
        prerelease       = $false
    } | ConvertTo-Json -Depth 4
    $release = Invoke-ApiRetry {
        Invoke-RestMethod -Uri "https://api.github.com/repos/$repo/releases" -Method Post -Headers $apiHeaders -ContentType "application/json; charset=utf-8" -Body ([System.Text.Encoding]::UTF8.GetBytes($bodyJson)) -TimeoutSec 45
    } "create-release"
}

$releaseId = $release.id
$uploadBase = ($release.upload_url -replace '\{\?.*\}$', '')

# Daftar aset existing
$existingAssets = @{}
$page = 1
while ($true) {
    $rawPage = Invoke-RestMethod -Uri "https://api.github.com/repos/$repo/releases/$releaseId/assets?per_page=100&page=$page" -Headers $apiHeaders -TimeoutSec 30
    if ($null -eq $rawPage) { break }
    $pageAssets = @($rawPage | Where-Object { $_ -and $_.name })
    if ($pageAssets.Count -eq 0) { break }
    foreach ($a in $pageAssets) {
        $existingAssets[$a.name] = $a
    }
    if ($pageAssets.Count -lt 100) { break }
    $page++
}

function Upload-SingleAsset([string]$FilePath, [string]$ContentType) {
    $name = [System.IO.Path]::GetFileName($FilePath)
    if ($existingAssets.ContainsKey($name)) {
        $old = $existingAssets[$name]
        $localLen = (Get-Item $FilePath).Length
        if (-not $ForceAll -and $name -ne "bible_catalog.json" -and $old.size -eq $localLen) {
            return "skipped"
        }
        Invoke-ApiRetry {
            Invoke-RestMethod -Uri "https://api.github.com/repos/$repo/releases/assets/$($old.id)" -Method Delete -Headers $apiHeaders -TimeoutSec 30 | Out-Null
        } "delete:$name" | Out-Null
    }
    $bytes = [System.IO.File]::ReadAllBytes($FilePath)
    $uri = "${uploadBase}?name=$([Uri]::EscapeDataString($name))"
    $headers = $apiHeaders.Clone()
    $headers["Content-Type"] = $ContentType
    Invoke-ApiRetry {
        Invoke-RestMethod -Uri $uri -Method Post -Headers $headers -Body $bytes -TimeoutSec 120 | Out-Null
    } "upload:$name" | Out-Null
    return "uploaded"
}

# 2. Unggah bible_catalog.json
Write-Host "Mengunggah bible_catalog.json..." -ForegroundColor Cyan
Upload-SingleAsset -FilePath $catalogPath -ContentType "application/json" | Out-Null

# 3. Unggah semua bible-*.zip
$uploaded = 0
$skipped = 0
for ($i = 0; $i -lt $zipFiles.Count; $i++) {
    $f = $zipFiles[$i]
    $res = Upload-SingleAsset -FilePath $f.FullName -ContentType "application/zip"
    if ($res -eq "uploaded") {
        $uploaded++
        Write-Host ("  [{0}/{1}] Uploaded {2} ({3:N2} MB)" -f ($i + 1), $zipFiles.Count, $f.Name, ($f.Length / 1MB)) -ForegroundColor Green
        Start-Sleep -Milliseconds 400
    } else {
        $skipped++
        Write-Host ("  [{0}/{1}] Skipped (sudah ada, ukuran sama): {2}" -f ($i + 1), $zipFiles.Count, $f.Name) -ForegroundColor DarkGray
    }
}

# 4. Verifikasi live URL bible_catalog.json
$liveUrl = "https://github.com/$repo/releases/download/$tag/bible_catalog.json"
Write-Host ""
Write-Host "Memverifikasi live URL: $liveUrl" -ForegroundColor Cyan
$head = Invoke-WebRequest -Uri $liveUrl -Method Head -MaximumRedirection 5 -TimeoutSec 20 -UseBasicParsing
Write-Host "OK! HTTP $($head.StatusCode) - Katalog & paket Alkitab siap dipakai oleh aplikasi SabatKu!" -ForegroundColor Green
Write-Host "Ringkasan: $uploaded diunggah, $skipped dilewati, total ZIP=$($zipFiles.Count)." -ForegroundColor Cyan
