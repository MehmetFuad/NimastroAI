# Nimastro paketleme (Windows)
# 1) pip install -r requirements.txt
# 2) pip install pyinstaller
# 3) Inno Setup 6 kur (istege bagli)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Push-Location $Root
try {
    python -m pip install --quiet pyinstaller
    python -m PyInstaller packaging\nimastro.spec --noconfirm
    Write-Host "PyInstaller tamam: dist\Nimastro\Nimastro.exe" -ForegroundColor Green
    $Iscc = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($Iscc) {
        & $Iscc.Source "packaging\nimastro.iss"
        Write-Host "Inno Setup tamam: packaging\output" -ForegroundColor Green
    } else {
        Write-Host "Inno Setup bulunamadi; yalnizca dist\Nimastro olusturuldu." -ForegroundColor Yellow
    }
} finally {
    Pop-Location
}
