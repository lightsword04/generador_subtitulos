# Script de compilación e instalador para Windows (T14)
$ErrorActionPreference = "Stop"

Write-Host "1/2 Compilando ejecutable con PyInstaller..." -ForegroundColor Cyan
& ".venv\Scripts\pyinstaller.exe" --clean --noconfirm "generador_subtitulos.spec"

$iscc = "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if (Test-Path $iscc) {
    Write-Host "2/2 Generando instalador con Inno Setup 6..." -ForegroundColor Cyan
    & $iscc "installer.iss"
    Write-Host "Listo: dist\GeneradorSubtitulos_Setup.exe" -ForegroundColor Green
} else {
    Write-Host "Inno Setup 6 no encontrado. Ejecutable portable listo en dist\GeneradorSubtitulos\" -ForegroundColor Yellow
}
