#!/bin/bash
# Setup /clockify-report untuk macOS.
#
# - Memeriksa Python 3.9+.
# - Meminta CLOCKIFY_API_KEY dan SLACK_USER_TOKEN dengan input TERSEMBUNYI lalu
#   menyimpannya di macOS Keychain (bukan di file, bukan di ~/.zshrc).
#   Alasannya: aplikasi Claude yang dibuka dari Dock tidak membaca env var dari
#   ~/.zshrc, sedangkan script skill membaca Keychain secara langsung.
# - Menjalankan cek koneksi (tanpa mengirim pesan apa pun).
#
# Jalankan:
#   bash ~/.claude/skills/clockify-report/setup.sh
#
# Ditulis kompatibel dengan bash 3.2 bawaan macOS.

set -u

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNNER="$SKILL_DIR/scripts/run_attendance.py"
SERVICE_PREFIX="clockify-report."
ACCOUNT="${USER:-$(id -un)}"

step() { printf '\n\033[36m== %s ==\033[0m\n' "$1"; }
ok()   { printf '  \033[32m[OK]\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m[!]\033[0m  %s\n' "$1"; }

if [ "$(uname -s)" != "Darwin" ]; then
    warn "Script ini untuk macOS. Di Windows pakai setup.ps1."
    exit 1
fi

keychain_get() {
    security find-generic-password -a "$ACCOUNT" -s "$SERVICE_PREFIX$1" -w 2>/dev/null
}

keychain_set() {
    # Nilai dikirim lewat stdin ke 'security -i' supaya tidak terlihat di daftar
    # proses (argumen command line). Validator memastikan nilai hanya berisi
    # karakter aman [A-Za-z0-9._-], jadi tidak perlu escaping.
    printf 'add-generic-password -U -a %s -s %s%s -w %s\n' "$ACCOUNT" "$SERVICE_PREFIX" "$1" "$2" \
        | security -i >/dev/null 2>&1
}

validate_clockify() {
    case "$1" in
        *[!A-Za-z0-9._-]*) echo "API key hanya boleh berisi huruf, angka, titik, garis bawah, atau strip." ;;
        *) [ "${#1}" -lt 20 ] && echo "API key terlalu pendek. Salin ulang dari Clockify." ;;
    esac
}

validate_slack() {
    case "$1" in
        *[!A-Za-z0-9._-]*) echo "Token berisi karakter tidak valid. Salin ulang User OAuth Token." ;;
        xoxp-*) ;;
        xoxe.*) echo "Ini token dengan rotasi / App Configuration Token. Pakai \"User OAuth Token\" (xoxp-) dari OAuth & Permissions." ;;
        xoxb-*) echo "Ini Bot token (xoxb-). Laporan harus atas nama Anda: pakai User OAuth Token (xoxp-)." ;;
        xapp-*) echo "Ini App-level token (xapp-). Pakai User OAuth Token (xoxp-)." ;;
        *) echo "Token harus diawali xoxp-." ;;
    esac
}

store_secret() {
    # $1 = nama, $2 = teks prompt, $3 = fungsi validator
    local name="$1" prompt="$2" validator="$3" answer value problem
    if [ -n "$(keychain_get "$name")" ]; then
        printf '  %s sudah tersimpan di Keychain. Ganti dengan yang baru? (y/N) ' "$name"
        read -r answer
        case "$answer" in
            y|Y) ;;
            *) ok "$name dipertahankan."; return 0 ;;
        esac
    fi
    while true; do
        printf '  %s: ' "$prompt"
        IFS= read -rs value
        printf '\n'
        # buang spasi/baris baru di tepi (sering ikut saat menyalin)
        value="$(printf '%s' "$value" | tr -d '[:space:]')"
        problem="$("$validator" "$value")"
        if [ -n "$problem" ]; then
            warn "$problem"
            continue
        fi
        if keychain_set "$name" "$value" && [ "$(keychain_get "$name")" = "$value" ]; then
            ok "$name tersimpan di Keychain."
            return 0
        fi
        warn "Gagal menyimpan ke Keychain. Pastikan Keychain tidak terkunci, lalu coba lagi."
        return 1
    done
}

printf '\033[36mSetup /clockify-report (macOS)\033[0m\n'
echo "Folder skill: $SKILL_DIR"

# 1. Python ------------------------------------------------------------------
step "Cek Python"
PYTHON=""
for cmd in python3 python; do
    if command -v "$cmd" >/dev/null 2>&1 \
        && "$cmd" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' 2>/dev/null; then
        PYTHON="$cmd"
        break
    fi
done
if [ -z "$PYTHON" ]; then
    warn "Python 3.9+ tidak ditemukan. Jalankan 'xcode-select --install' atau install dari https://www.python.org/downloads/ lalu ulangi setup."
    exit 1
fi
ok "$("$PYTHON" --version 2>&1)"

# 2. Kredensial pribadi -----------------------------------------------------
step "Clockify API key"
echo "  Ambil di app.clockify.me > foto profil > Preferences > Advanced > Manage API keys > Generate new."
store_secret CLOCKIFY_API_KEY "Tempel Clockify API key (input tersembunyi)" validate_clockify || exit 1

step "Slack User OAuth Token"
echo "  Ambil di api.slack.com/apps > app \"Daily Report\" > OAuth & Permissions > User OAuth Token (xoxp-...)."
store_secret SLACK_USER_TOKEN "Tempel Slack User OAuth Token (input tersembunyi)" validate_slack || exit 1

# 3. Channel tujuan (pengaturan pribadi, bukan rahasia) ---------------------
step "Channel Slack tujuan"
echo "  Saat ini: $("$PYTHON" -B "$RUNNER" --show-channel)"
echo "  Channel ID ada di Slack: klik nama channel > bagian paling bawah dialog (mis. C0123ABCD)."
while true; do
    printf '  Tekan Enter untuk memakai channel ini, ketik "bawaan" untuk channel tim, atau tempel Channel ID lain: '
    read -r channel
    channel="$(printf '%s' "$channel" | tr -d '[:space:]')"
    if [ -z "$channel" ]; then ok "Channel tidak diubah."; break; fi
    if [ "$channel" = "bawaan" ]; then "$PYTHON" -B "$RUNNER" --reset-channel; break; fi
    printf '  Nama channel untuk label (opsional, mis. #tim-a): '
    read -r channel_name
    if "$PYTHON" -B "$RUNNER" --set-channel "$channel" --channel-name "$channel_name"; then break; fi
done

# 4. Cek koneksi (tanpa mengirim) ----------------------------------------
step "Cek koneksi Clockify & Slack (tidak mengirim pesan)"
"$PYTHON" -B "$RUNNER" --check
code=$?

echo
if [ "$code" -eq 0 ]; then
    ok "Semua siap."
    echo "  1. Pastikan akun Slack Anda sudah bergabung ke channel tujuan: $("$PYTHON" -B "$RUNNER" --show-channel)"
    echo "  2. Tutup aplikasi Claude sepenuhnya (Cmd+Q) lalu buka lagi."
    echo "  3. Ketik /clockify-report di Claude Code."
else
    warn "Cek koneksi gagal (exit $code). Baca pesan di atas, perbaiki, lalu jalankan setup ini lagi."
fi
exit "$code"
