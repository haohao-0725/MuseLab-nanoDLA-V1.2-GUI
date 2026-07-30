param(
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$venvPython = Join-Path $projectRoot ".venv\Scripts\python.exe"

if (-not (Test-Path -LiteralPath $venvPython)) {
    py -3.10 -m venv (Join-Path $projectRoot ".venv")
}

if (-not $SkipInstall) {
    & $venvPython -m pip install --upgrade pip
    & $venvPython -m pip install -r (Join-Path $projectRoot "requirements-dev.txt")
}

& $venvPython -m pytest (Join-Path $projectRoot "tests")
& $venvPython -m PyInstaller `
    --noconfirm `
    --clean `
    (Join-Path $projectRoot "nanoDLA.spec")

$distRoot = Join-Path $projectRoot "dist\nanoDLA Studio"
Copy-Item -LiteralPath (Join-Path $projectRoot "README.md") -Destination $distRoot -Force
Copy-Item -LiteralPath (Join-Path $projectRoot "THIRD_PARTY_NOTICES.md") -Destination $distRoot -Force
Copy-Item -LiteralPath (Join-Path $projectRoot "快速開始.txt") -Destination $distRoot -Force
Copy-Item -LiteralPath (Join-Path $projectRoot "drivers") -Destination $distRoot -Recurse -Force
Copy-Item -LiteralPath (Join-Path $projectRoot "docs") -Destination $distRoot -Recurse -Force

$exeHash = (Get-FileHash -LiteralPath (Join-Path $distRoot "nanoDLA Studio.exe") -Algorithm SHA256).Hash
$zadigHash = (Get-FileHash -LiteralPath (Join-Path $distRoot "drivers\Zadig-2.9.exe") -Algorithm SHA256).Hash
@(
    "$exeHash  nanoDLA Studio.exe"
    "$zadigHash  drivers/Zadig-2.9.exe"
) | Set-Content -LiteralPath (Join-Path $distRoot "SHA256SUMS.txt") -Encoding ASCII

Write-Host ""
Write-Host "Build complete:"
Write-Host (Join-Path $projectRoot "dist\nanoDLA Studio\nanoDLA Studio.exe")
