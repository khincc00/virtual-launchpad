# Virtual Launchpad - installer Windows
#
# Menyalin file launchpad ke %LOCALAPPDATA%\VirtualLaunchpad, membuat .venv,
# dan memasang python-rtmidi. Setelah itu script OBS tinggal ditambahkan lewat
# Tools > Scripts. Jalankan lewat install.bat (klik dua kali).
#
# Uninstall: install.bat -Uninstall

param([switch]$Uninstall)

$ErrorActionPreference = "Stop"

$SourceDir = Split-Path -Parent $PSScriptRoot
$TargetDir = Join-Path $env:LOCALAPPDATA "VirtualLaunchpad"
$VenvDir = Join-Path $TargetDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"

function Write-Step([string]$Message) {
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Stop-WithError([string]$Message) {
    Write-Host ""
    Write-Host "GAGAL: $Message" -ForegroundColor Red
    Read-Host "Tekan Enter untuk keluar"
    exit 1
}

if ($Uninstall) {
    Write-Step "Menghapus $TargetDir"
    if (Test-Path $TargetDir) { Remove-Item $TargetDir -Recurse -Force }
    Write-Host "Selesai. Hapus juga script dari OBS: Tools > Scripts > pilih script > tombol -."
    Read-Host "Tekan Enter untuk keluar"
    exit 0
}

Write-Step "Mencari Python 3"

function Find-Python {
    # Pencarian ini boleh gagal per kandidat (mis. py -3.11 belum ada), jadi jangan dihentikan.
    $ErrorActionPreference = "SilentlyContinue"
    # Urutan: Python 3.11 (paling aman untuk OBS), lalu Python 3 apa pun, lalu python di PATH.
    $candidates = @(
        @{ Exe = "py"; Args = @("-3.11") },
        @{ Exe = "py"; Args = @("-3") },
        @{ Exe = "python"; Args = @() }
    )
    foreach ($c in $candidates) {
        if (-not (Get-Command $c.Exe -ErrorAction SilentlyContinue)) { continue }
        $ver = & $c.Exe @($c.Args) -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $ver -and ([version]$ver.Trim() -ge [version]"3.9")) {
            return @{ Exe = $c.Exe; Args = $c.Args; Version = $ver.Trim() }
        }
    }
    return $null
}

$Py = Find-Python
if (-not $Py) {
    Write-Host "Python 3 belum terpasang atau belum masuk PATH." -ForegroundColor Yellow
    Write-Host "Pasang Python 3.11 (64-bit) dari https://www.python.org/downloads/"
    Write-Host "Centang 'Add python.exe to PATH' saat instalasi, lalu jalankan install.bat lagi."
    Start-Process "https://www.python.org/downloads/"
    Stop-WithError "Python 3 tidak ditemukan."
}

Write-Host "Ditemukan Python $($Py.Version)"
if ($Py.Version -ne "3.11") {
    Write-Host "Catatan: OBS di Windows sering bermasalah dengan Python selain 3.11." -ForegroundColor Yellow
    Write-Host "Untuk script OBS, pasang Python 3.11 (64-bit) dan atur folder-nya di OBS: Tools > Scripts > Python Settings."
}

Write-Step "Menyalin file ke $TargetDir"
New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $TargetDir "sounds") | Out-Null

$Files = @(
    "index.html", "styles.css", "config.js", "obs.js", "app.js",
    "server.py", "virtual_launchpad_obs.py"
)
foreach ($File in $Files) {
    Copy-Item (Join-Path $SourceDir $File) $TargetDir -Force
}
Copy-Item (Join-Path $SourceDir "sounds\*") (Join-Path $TargetDir "sounds") -Recurse -Force

Write-Step "Menyiapkan virtual environment"
if (-not (Test-Path $VenvPython)) {
    & $Py.Exe @($Py.Args) -m venv $VenvDir
    if ($LASTEXITCODE -ne 0) { Stop-WithError "Gagal membuat .venv." }
}

Write-Step "Memasang python-rtmidi (butuh internet)"
& $VenvPython -m pip install --upgrade pip python-rtmidi
if ($LASTEXITCODE -ne 0) { Stop-WithError "pip gagal memasang python-rtmidi. Periksa koneksi internet." }

& $VenvPython -c "import rtmidi; print('python-rtmidi OK')"
if ($LASTEXITCODE -ne 0) { Stop-WithError "python-rtmidi terpasang tetapi tidak bisa di-import." }

Write-Step "Selesai"
Write-Host "Launchpad terpasang di: $TargetDir" -ForegroundColor Green
Write-Host ""
Write-Host "Langkah terakhir:"
Write-Host "  1. MIDI untuk Advanced Scene Switcher (opsional):"
Write-Host "     Pasang loopMIDI dari https://www.tobias-erichsen.de/software/loopmidi.html"
Write-Host "     Buat port baru, beri nama persis: Virtual Launchpad"
Write-Host "  2. Di OBS: Tools > Scripts > tab Python Settings, pilih folder Python 3.11."
Write-Host "  3. Di OBS: Tools > Scripts > tombol + > pilih:"
Write-Host "     $(Join-Path $TargetDir 'virtual_launchpad_obs.py')"
Write-Host "  4. Izinkan Python di Windows Firewall jika ditanya."
Write-Host ""

Start-Process explorer.exe $TargetDir
Read-Host "Tekan Enter untuk keluar"
