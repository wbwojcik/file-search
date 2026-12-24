# Windows build (run in PowerShell) -> dist\FileSearch\, dist\FileSearch-windows.zip,
# and dist\FileSearch-Setup.exe when Inno Setup (iscc) is on PATH.
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
uv sync --group build
if ($LASTEXITCODE -ne 0) { throw "uv sync failed" }
uv run pyinstaller packaging/file-search.spec --noconfirm
if ($LASTEXITCODE -ne 0) { throw "pyinstaller failed" }
$zip = "dist\FileSearch-windows.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "dist\FileSearch" -DestinationPath $zip
Write-Host "built: $zip"
if (Get-Command iscc -ErrorAction SilentlyContinue) {
    $version = (uv run python -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])").Trim()
    iscc "/DAppVersion=$version" "packaging\windows-installer.iss"
    if ($LASTEXITCODE -ne 0) { throw "iscc failed" }
    Write-Host "built: dist\FileSearch-Setup.exe"
} else {
    Write-Host "Inno Setup (iscc) not on PATH: installer skipped."
}
