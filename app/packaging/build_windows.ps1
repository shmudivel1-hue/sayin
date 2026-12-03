# Build Skazal on Windows (CI or a developer PC): PyInstaller (packaging\skazal.spec) -> Inno Setup
# (packaging\installer.iss) -> Skazal-Setup.exe + Skazal-Setup.exe.sha256 + release-notes.txt.
#
#   powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -ModelsDir models [-Version 1.2.3] [-OutDir dist]
#
# The spec and the installer script are used as they are. Version defaults to VERSION in diktovka\__init__.py.
# ISCC.exe is taken from $env:ISCC, PATH or the usual Inno Setup folders. Prints KEY=value lines.
param(
    [Parameter(Mandatory = $true)][string]$ModelsDir,
    [string]$Version = "",
    [string]$OutDir = "dist",
    [string]$WorkDir = "build"
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = if ($env:PYTHON) { $env:PYTHON } else { "python" }

function Fail([string]$message) { Write-Output "ERROR=$message"; exit 1 }

if (-not $Version) {
    $match = Select-String -Path "diktovka\__init__.py" -Pattern '^VERSION = "([\d.]+)"'
    if (-not $match) { Fail "no_version_in_init" }
    $Version = $match.Matches[0].Groups[1].Value
}
$ModelsDir = (Resolve-Path $ModelsDir).Path
New-Item -ItemType Directory -Force -Path $OutDir, $WorkDir | Out-Null
$OutDir = (Resolve-Path $OutDir).Path
$WorkDir = (Resolve-Path $WorkDir).Path
Write-Output "VERSION=$Version"

# Inno Setup compiler
$Iscc = $env:ISCC
if (-not $Iscc) {
    $found = Get-Command iscc.exe -ErrorAction SilentlyContinue
    if ($found) { $Iscc = $found.Source }
}
if (-not $Iscc) {
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\InnoSetup7\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 7\ISCC.exe",
        "${env:ProgramFiles}\Inno Setup 7\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 7\ISCC.exe",
        "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
        "${env:ProgramFiles}\Inno Setup 6\ISCC.exe"
    )
    $Iscc = $candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
}
if (-not $Iscc) { Fail "iscc_not_found (install Inno Setup or set ISCC)" }
Write-Output "ISCC=$Iscc"

# PyInstaller: the UI Automation wrapper of comtypes is generated first so the build can bundle it
Write-Output "STEP=pyinstaller"
& $Python -c "import comtypes.client as c; c.GetModule('UIAutomationCore.dll')"
if ($LASTEXITCODE -ne 0) { Fail "comtypes_uia_module" }
& $Python -m PyInstaller --noconfirm --log-level WARN --distpath "$WorkDir\dist" --workpath "$WorkDir\work" packaging\skazal.spec
if ($LASTEXITCODE -ne 0) { Fail "pyinstaller" }
$AppDir = Join-Path $WorkDir "dist\Skazal"
if (-not (Test-Path (Join-Path $AppDir "Skazal.exe"))) { Fail "no_Skazal.exe" }
Write-Output "APP_DIR=$AppDir"

# Inno Setup
Write-Output "STEP=inno"
$Setup = Join-Path $OutDir "Skazal-Setup.exe"
Remove-Item -Force -ErrorAction SilentlyContinue $Setup
Push-Location packaging
& $Iscc /Q "/DAppVersion=$Version" "/DDistDir=$AppDir" "/DModelsDir=$ModelsDir" "/DOutDir=$OutDir" installer.iss
$code = $LASTEXITCODE
Pop-Location
if ($code -ne 0 -or -not (Test-Path $Setup)) { Fail "inno_setup" }

# checksum and release notes: first line "<name> X.Y.Z", then SHA256: and Size: (the updater reads them)
$Size = (Get-Item $Setup).Length
$Sha = (Get-FileHash -Algorithm SHA256 $Setup).Hash.ToLower()
[IO.File]::WriteAllText("$Setup.sha256", "$Sha  Skazal-Setup.exe`n")
$WhatsNew = Get-Content -Encoding UTF8 "packaging\whats_new.txt"
$WhatsNewEn = Get-Content -Encoding UTF8 "packaging\whats_new_en.txt"
$Notes = @("Сказал $Version", "SHA256: $Sha", "Size: $Size", "Что нового:") + $WhatsNew + @("What's new:") + $WhatsNewEn
$Utf8 = New-Object System.Text.UTF8Encoding($false)
[IO.File]::WriteAllText((Join-Path $OutDir "release-notes.txt"), (($Notes -join "`n") + "`n"), $Utf8)

Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $WorkDir "work")
Write-Output "SETUP=$Setup"
Write-Output "SIZE=$Size"
Write-Output "SHA256=$Sha"
Write-Output "NOTES=$(Join-Path $OutDir 'release-notes.txt')"
Write-Output "RESULT=ok"
