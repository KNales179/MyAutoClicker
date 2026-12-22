# Builds dist\AutoClicker.exe (one file, no Python needed to run it).
# Run from this folder:  powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --quiet --disable-pip-version-check pyinstaller pillow

.\.venv\Scripts\python -m unittest test_clicker
if ($LASTEXITCODE -ne 0) { throw "Tests failed; not building." }

$here = $PSScriptRoot
$pyiArgs = @(
    "--noconfirm", "--clean", "--onefile", "--noconsole",
    "--name", "AutoClicker",
    "--icon", "$here\icon.ico",
    "--add-data", "$here\fonts;fonts",
    "--add-data", "$here\icon.ico;.",
    "--distpath", "$here\dist", "--workpath", "$here\build", "--specpath", "$here\build",
    "$here\auto_clicker.py"
)
.\.venv\Scripts\pyinstaller @pyiArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }

Get-Item dist\AutoClicker.exe | Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } }
