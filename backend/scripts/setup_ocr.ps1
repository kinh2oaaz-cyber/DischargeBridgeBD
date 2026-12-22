# Sets up local OCR for DischargeBridge BD (Tesseract + Bengali/English data).
# Safe to run repeatedly. Requires network access for the first run.
#
#   .\scripts\setup_ocr.ps1
#
# If this script cannot run (no admin rights / no network), document processing
# still works for PDFs with a text layer and for manually entered text; image
# OCR is then reported as unavailable instead of silently failing.

$ErrorActionPreference = "Stop"
$backendRoot = Split-Path -Parent $PSScriptRoot
$tessdataDir = Join-Path $backendRoot "tessdata"

$tesseract = (Get-Command tesseract -ErrorAction SilentlyContinue).Source
if (-not $tesseract -and (Test-Path "C:\Program Files\Tesseract-OCR\tesseract.exe")) {
    $tesseract = "C:\Program Files\Tesseract-OCR\tesseract.exe"
}

if (-not $tesseract) {
    Write-Host "Tesseract not found. Attempting install (winget)..."
    winget install -e --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements --disable-interactivity
    if (Test-Path "C:\Program Files\Tesseract-OCR\tesseract.exe") {
        $tesseract = "C:\Program Files\Tesseract-OCR\tesseract.exe"
    }
}

if (-not $tesseract) {
    Write-Warning "Tesseract could not be installed. Image OCR will be unavailable."
    exit 0
}

Write-Host "Tesseract: $tesseract"
New-Item -ItemType Directory -Force -Path $tessdataDir | Out-Null

# Copy the base English/OSD models that ship with the installer.
$installedTessdata = Join-Path (Split-Path -Parent $tesseract) "tessdata"
foreach ($model in @("eng.traineddata", "osd.traineddata")) {
    $src = Join-Path $installedTessdata $model
    $dst = Join-Path $tessdataDir $model
    if ((Test-Path $src) -and -not (Test-Path $dst)) {
        Copy-Item $src $dst -Force
    }
}

# Bengali model for Bangla discharge documents.
$ben = Join-Path $tessdataDir "ben.traineddata"
if (-not (Test-Path $ben)) {
    Write-Host "Downloading Bengali language data (ben.traineddata)..."
    Invoke-WebRequest -Uri "https://github.com/tesseract-ocr/tessdata_best/raw/main/ben.traineddata" `
        -OutFile $ben -UseBasicParsing
}

Write-Host "OCR data ready in $tessdataDir"
& $tesseract --list-langs
