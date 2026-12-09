# /clockify-report — Daily Report Clockify → Slack

Skill Claude Code yang menyusun **Daily Report** harian dari data Clockify (zona waktu WIB) lalu
mengirimnya ke Slack **atas nama akun Slack Anda sendiri**, lengkap dengan screenshot report
Clockify di bawah pesan.

Ketik `/clockify-report` di Claude Code → jawab beberapa pertanyaan (lembur, task yang belum
selesai, kendala, rencana besok, screenshot) → periksa draf akhir → jawab `kirim`.

---

## Pemasangan (sekali per komputer, ±10 menit)

Bisa dipakai di **Windows** dan **macOS**. Repo ini public: tidak perlu akun GitHub untuk memasang.

### Yang dibutuhkan

| | Windows | macOS |
|---|---|---|
| Claude Code | Aplikasi Claude desktop (tab Code) | Aplikasi Claude desktop (tab Code) |
| Python | 3.10+ dari https://www.python.org/downloads/ (centang *Add python.exe to PATH*) | 3.9+ — sudah ada bila menjalankan `xcode-select --install`, atau dari python.org / Homebrew |
| Git | https://git-scm.com/download/win | Ikut terpasang lewat `xcode-select --install` |

Juga: akun **Clockify** dan akun **Slack** Mangcoding dengan **email yang sama**.

### Langkah 1 — Pasang skill

**Windows** (PowerShell):

```powershell
git clone https://github.com/Akarui26/clockify-report "$HOME\.claude\skills\clockify-report"
```

**macOS** (Terminal):

```bash
git clone https://github.com/Akarui26/clockify-report ~/.claude/skills/clockify-report
```

### Langkah 2 — Dapatkan Slack User Token
1. Pastikan Anda sudah ditambahkan sebagai **Collaborator** app **Daily Report** (minta ke pemilik app).
2. Buka https://api.slack.com/apps → pilih **Daily Report** → **OAuth & Permissions**.
3. Klik **Install to Workspace** → **Allow** (dengan akun Slack Anda sendiri).
4. Salin **User OAuth Token** (diawali `xoxp-`). Jangan dibagikan ke siapa pun.

### Langkah 3 — Dapatkan Clockify API key
app.clockify.me → foto profil → **Preferences** → **Advanced** → **Manage API keys** →
**Generate new** → salin.

### Langkah 4 — Jalankan setup

**Windows** (PowerShell):

```powershell
powershell -ExecutionPolicy Bypass -File "$HOME\.claude\skills\clockify-report\setup.ps1"
```

**macOS** (Terminal):

```bash
bash ~/.claude/skills/clockify-report/setup.sh
```

Setup meminta kedua kredensial dengan **input tersembunyi** (tidak tampil, tidak tersimpan di
riwayat terminal), lalu mengecek koneksi Clockify & Slack **tanpa mengirim pesan**.
- Windows: disimpan sebagai environment variable akun Windows Anda.
- macOS: disimpan di **Keychain** (item `clockify-report.CLOCKIFY_API_KEY` dan
  `clockify-report.SLACK_USER_TOKEN`), karena aplikasi Claude yang dibuka dari Dock tidak membaca
  env var dari `~/.zshrc`. Env var tetap bisa dipakai dan akan diutamakan bila di-set.

### Langkah 5 — Mulai pakai
1. Gabung ke channel tujuan di Slack (lihat `slack_channel_name` di `config.json`).
2. **Tutup aplikasi Claude sepenuhnya lalu buka lagi** (macOS: Cmd+Q).
3. Di Claude Code ketik **`/clockify-report`**.

---

## Pemakaian harian

| Pertanyaan | Contoh jawaban |
|---|---|
| Identitas & lembur | `benar, tidak lembur` |
| Lembur yang belum dicatat | `21:00-22:00 - IIHA - Cek bug form` |
| Task yang belum selesai | `FoodBunny - Halaman artikel Markdown - 60% - 10/12` (persen & tanggal opsional) |
| Kendala | `tidak ada` |
| Rencana besok | `Lanjut halaman Markdown FoodBunny` |
| Screenshot | tempel screenshot report Clockify hari ini di chat |
| Draf akhir | `kirim`, `ubah ...`, atau `batal` |

Contoh hasil:

```
Daily Report - Budi Santoso - 09/12/2026

Jam Masuk  : 08:15
Jam Pulang : 17:30
Total : 7 jam 40 min
Lembur     : Ya (18:30-20:30)
Jam lembur : 2 jam
alasan: deploy website klien

Tugas Selesai:
1. IIHA - Perbaikan form registrasi konferensi - 3 jam

Sedang Dikerjakan:
1. FoodBunny - Halaman artikel versi Markdown - progres 60% - estimasi selesai 10/12/2026

Kendala / Butuh Bantuan:
- Menunggu akses hosting dari klien IIHA

Rencana Besok:
- Lanjut halaman Markdown FoodBunny
```

Aturan laporan:
- Hari laporan = 00:00–23:59 WIB; task dihitung bila beririsan dengan hari itu.
- **Total** = jumlah jam kerja non-lembur dari Clockify (jam yang tumpang tindih dihitung sekali).
- **Lembur** = task yang tag atau nama proyeknya mengandung "lembur" — hanya itu yang dibaca
  sebagai lembur. Bila tidak lembur cukup `Lembur : Tidak`.
- Data tambahan bersifat **opsional**: proyek, progres, estimasi selesai, dan alasan lembur hanya
  ditulis bila tercatat di Clockify atau Anda sebutkan.
- Bagian yang kosong (Sedang Dikerjakan, Kendala, Rencana Besok) tidak ditulis.
- Nama di laporan diambil dari **nama lengkap akun Slack**. Laporan ditolak bila email Clockify dan
  Slack berbeda.
- Sebelum dikirim, Claude menampilkan **draf akhir**; laporan baru terkirim setelah Anda menjawab
  `kirim`.

## Update ke versi terbaru

```powershell
git -C "$HOME\.claude\skills\clockify-report" pull
```

macOS: `git -C ~/.claude/skills/clockify-report pull`

## Channel tujuan

Bawaan tim: **#daily-reports** (diatur di `config.json` repo). Setiap orang boleh memilih channel
sendiri; pilihan itu disimpan di komputernya (`~/.daily-report/config.json`) dan tidak mengubah repo.

Cara paling mudah: minta di Claude, mis. *"ganti channel daily report saya ke C0123ABCD"*. Atau
jalankan setup lagi (ada pertanyaan channel), atau langsung:

```powershell
python -B "$HOME\.claude\skills\clockify-report\scripts\run_attendance.py" --set-channel C0123ABCD --channel-name "#tim-a"
python -B "$HOME\.claude\skills\clockify-report\scripts\run_attendance.py" --show-channel
python -B "$HOME\.claude\skills\clockify-report\scripts\run_attendance.py" --reset-channel
```

(macOS: `python3` dan path `~/.claude/skills/clockify-report/...`.)

Channel ID ada di Slack: klik nama channel → bagian paling bawah dialog (diawali `C`). Akun Slack
Anda harus sudah bergabung ke channel itu.

Urutan prioritas: env var `SLACK_CHANNEL_ID` > pengaturan pribadi > `config.json` tim.

## Pengaturan tim (`config.json`)

| Kunci | Arti |
|---|---|
| `slack_channel_id` / `slack_channel_name` | Channel bawaan bila orang belum memilih sendiri |
| `report_sender` | `slack_user` (atas nama akun sendiri) |

**Jangan pernah** menaruh API key atau token di file mana pun di repo ini.

## Masalah umum

| Pesan | Solusi |
|---|---|
| `CLOCKIFY_API_KEY belum di-set` | Jalankan setup lagi, lalu buka ulang aplikasi Claude |
| `Token Slack belum punya scope: ...` | Pemilik app menambah scope lalu Anda klik **Reinstall/Install** lagi |
| `not_in_channel` | Gabung ke channel tujuan |
| `Email Clockify (...) berbeda dengan email Slack` | Samakan email kedua akun, atau periksa token/API key milik siapa |
| `invalid_auth` / `token_revoked` | Ambil User OAuth Token baru, jalankan setup lagi |
| macOS: `CERTIFICATE_VERIFY_FAILED` | Python dari python.org: buka Finder → Applications → Python 3.x → jalankan **Install Certificates.command** |
| macOS: `python: command not found` | Pakai `python3`, atau jalankan `xcode-select --install` |

## Struktur

```
clockify-report/
├── SKILL.md              instruksi skill (/clockify-report)
├── config.json           pengaturan bersama (tanpa rahasia)
├── setup.ps1             setup Windows (env var akun Windows) + cek koneksi
├── setup.sh              setup macOS (Keychain) + cek koneksi
└── scripts/
    ├── run_attendance.py CLI: --check / --detect / --dry-run / --send
    ├── clockify_client.py
    ├── report_builder.py
    ├── common.py
    └── senders/          slack_user (produksi), slack_webhook (uji), whatsapp (belum)
```

## Untuk pemilik app Slack

Scope **User Token** yang dibutuhkan: `chat:write`, `files:write`, `users:read`, `users:read.email`
(token rotation **nonaktif**). Manifest:

```json
{
  "display_information": { "name": "Daily Report" },
  "oauth_config": { "scopes": { "user": ["chat:write", "files:write", "users:read", "users:read.email"] } },
  "settings": { "org_deploy_enabled": false, "socket_mode_enabled": false, "token_rotation_enabled": false }
}
```

Tambahkan anggota tim lewat **Basic Information → Collaborators** agar mereka bisa menekan
**Install to Workspace** dan mendapat token milik sendiri.
