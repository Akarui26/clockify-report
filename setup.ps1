# Setup /clockify-report untuk satu komputer.
#
# - Memeriksa Python 3.10+.
# - Meminta CLOCKIFY_API_KEY dan SLACK_USER_TOKEN dengan input TERSEMBUNYI
#   (tidak tampil di layar, tidak masuk riwayat PowerShell) lalu menyimpannya
#   sebagai environment variable akun Windows (scope User).
# - Menjalankan cek koneksi (tanpa mengirim pesan apa pun).
#
# Jalankan:
#   powershell -ExecutionPolicy Bypass -File "$HOME\.claude\skills\clockify-report\setup.ps1"

$ErrorActionPreference = 'Stop'
$SkillDir = $PSScriptRoot
$Runner = Join-Path $SkillDir 'scripts\run_attendance.py'

function Write-Step([string]$Text) { Write-Host ""; Write-Host "== $Text ==" -ForegroundColor Cyan }
function Write-Ok([string]$Text)   { Write-Host "  [OK] $Text" -ForegroundColor Green }
function Write-Warn([string]$Text) { Write-Host "  [!]  $Text" -ForegroundColor Yellow }

function Find-Python {
    foreach ($cmd in @('python', 'py')) {
        if (-not (Get-Command $cmd -ErrorAction SilentlyContinue)) { continue }
        try { $out = & $cmd --version } catch { continue }
        if ("$out" -match 'Python 3\.(\d+)' -and [int]$Matches[1] -ge 10) { return $cmd }
    }
    return $null
}

function Read-Secret {
    param([string]$Name, [string]$Prompt, [scriptblock]$Validate)
    $existing = [Environment]::GetEnvironmentVariable($Name, 'User')
    if ($existing) {
        $answer = Read-Host "  $Name sudah tersimpan. Ganti dengan yang baru? (y/N)"
        if ($answer -notmatch '^[yY]') { Write-Ok "$Name dipertahankan."; return }
    }
    while ($true) {
        $secure = Read-Host "  $Prompt" -AsSecureString
        $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
        try { $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr).Trim() }
        finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
        $problem = & $Validate $plain
        if (-not $problem) {
            [Environment]::SetEnvironmentVariable($Name, $plain, 'User')
            Write-Ok "$Name tersimpan."
            return
        }
        Write-Warn $problem
    }
}

Write-Host "Setup /clockify-report" -ForegroundColor Cyan
Write-Host "Folder skill: $SkillDir"

# 1. Python ------------------------------------------------------------------
Write-Step 'Cek Python'
$Python = Find-Python
if (-not $Python) {
    Write-Warn 'Python 3.10+ tidak ditemukan. Install dari https://www.python.org/downloads/ (centang "Add python.exe to PATH"), lalu jalankan setup ini lagi.'
    exit 1
}
Write-Ok "$(& $Python --version)"

# 2. Kredensial pribadi -----------------------------------------------------
Write-Step 'Clockify API key'
Write-Host '  Ambil di app.clockify.me > foto profil > Preferences > Advanced > Manage API keys > Generate new.'
Read-Secret -Name 'CLOCKIFY_API_KEY' -Prompt 'Tempel Clockify API key (input tersembunyi)' -Validate {
    param($v)
    if ($v.Length -lt 20) { return 'API key terlalu pendek. Salin ulang dari Clockify.' }
    if ($v -match '\s') { return 'API key tidak boleh mengandung spasi.' }
}

Write-Step 'Slack User OAuth Token'
Write-Host '  Ambil di api.slack.com/apps > app "Daily Report" > OAuth & Permissions > User OAuth Token (xoxp-...).'
Read-Secret -Name 'SLACK_USER_TOKEN' -Prompt 'Tempel Slack User OAuth Token (input tersembunyi)' -Validate {
    param($v)
    if ($v -like 'xoxp-*') { return }
    if ($v -like 'xoxe.*') { return 'Ini token dengan rotasi / App Configuration Token. Pakai "User OAuth Token" (xoxp-) dari halaman OAuth & Permissions.' }
    if ($v -like 'xoxb-*') { return 'Ini Bot token (xoxb-). Laporan harus atas nama Anda: pakai User OAuth Token (xoxp-).' }
    if ($v -like 'xapp-*') { return 'Ini App-level token (xapp-). Pakai User OAuth Token (xoxp-).' }
    return 'Token harus diawali xoxp-.'
}

# 3. Channel tujuan (pengaturan pribadi, bukan rahasia) ---------------------
Write-Step 'Channel Slack tujuan'
$current = & $Python -B $Runner --show-channel
Write-Host "  Saat ini: $current"
Write-Host '  Channel ID ada di Slack: klik nama channel > bagian paling bawah dialog (mis. C0123ABCD).'
while ($true) {
    $channel = (Read-Host '  Tekan Enter untuk memakai channel ini, ketik "bawaan" untuk channel tim, atau tempel Channel ID lain').Trim()
    if (-not $channel) { Write-Ok 'Channel tidak diubah.'; break }
    if ($channel -eq 'bawaan') { & $Python -B $Runner --reset-channel; break }
    $channelName = (Read-Host '  Nama channel untuk label (opsional, mis. #tim-a)').Trim()
    # PowerShell 5.1 membuang argumen string kosong ke program native, jadi --channel-name
    # hanya ditambahkan bila diisi.
    $channelArgs = @('--set-channel', $channel)
    if ($channelName) { $channelArgs += @('--channel-name', $channelName) }
    & $Python -B $Runner @channelArgs
    if ($LASTEXITCODE -eq 0) { break }
}

# 4. Cek koneksi (tanpa mengirim) ----------------------------------------
Write-Step 'Cek koneksi Clockify & Slack (tidak mengirim pesan)'
foreach ($name in @('CLOCKIFY_API_KEY', 'SLACK_USER_TOKEN', 'SLACK_CHANNEL_ID', 'REPORT_SENDER')) {
    $value = [Environment]::GetEnvironmentVariable($name, 'User')
    if ($value) { Set-Item "env:$name" $value }
}
& $Python -B $Runner --check
$code = $LASTEXITCODE

Write-Host ""
if ($code -eq 0) {
    Write-Ok 'Semua siap.'
    Write-Host "  1. Pastikan akun Slack Anda sudah bergabung ke channel tujuan: $(& $Python -B $Runner --show-channel)"
    Write-Host '  2. Tutup aplikasi Claude sepenuhnya lalu buka lagi (agar membaca env var baru).'
    Write-Host '  3. Ketik /clockify-report di Claude Code.'
} else {
    Write-Warn "Cek koneksi gagal (exit $code). Baca pesan di atas, perbaiki, lalu jalankan setup ini lagi."
}
exit $code
