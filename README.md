# /clockify-report — Daily Report Clockify → Slack

Skill Claude Code yang menyusun **Daily Report** harian dari data Clockify (zona waktu WIB) lalu
mengirimnya ke Slack **atas nama akun Slack Anda sendiri**, lengkap dengan screenshot report
Clockify di bawah pesan.

Ketik `/clockify-report` di Claude Code → jawab beberapa pertanyaan (lembur, task yang belum
selesai, kendala, rencana besok, screenshot) → laporan langsung terkirim.

---

## Pemasangan (sekali per komputer, ±10 menit)

### Yang dibutuhkan
- **Claude Code** (aplikasi Claude desktop, tab Code).
- **Python 3.10+** — https://www.python.org/downloads/ (centang *Add python.exe to PATH*).
- **Git** — https://git-scm.com/download/win
- Akun **Clockify** dan akun **Slack** Mangcoding dengan **email yang sama**.
- Akses ke repo GitHub skill ini (minta diundang sebagai collaborator).

### Langkah 1 — Pasang skill
Buka PowerShell, lalu:

```powershell
git clone https://github.com/Akarui26/clockify-report "$HOME\.claude\skills\clockify-report"
```

Saat pertama kali, Git akan membuka jendela login GitHub di browser.

### Langkah 2 — Dapatkan Slack User Token
1. Pastikan Anda sudah ditambahkan sebagai **Collaborator** app **Daily Report** (minta ke pemilik app).
2. Buka https://api.slack.com/apps → pilih **Daily Report** → **OAuth & Permissions**.
3. Klik **Install to Workspace** → **Allow** (dengan akun Slack Anda sendiri).
4. Salin **User OAuth Token** (diawali `xoxp-`). Jangan dibagikan ke siapa pun.

### Langkah 3 — Dapatkan Clockify API key
app.clockify.me → foto profil → **Preferences** → **Advanced** → **Manage API keys** →
**Generate new** → salin.

### Langkah 4 — Jalankan setup

```powershell
powershell -ExecutionPolicy Bypass -File "$HOME\.claude\skills\clockify-report\setup.ps1"
```

Setup meminta kedua kredensial dengan **input tersembunyi** (tidak tampil, tidak tersimpan di
riwayat terminal), menyimpannya sebagai environment variable akun Windows Anda, lalu mengecek
koneksi Clockify & Slack **tanpa mengirim pesan**.

### Langkah 5 — Mulai pakai
1. Gabung ke channel tujuan di Slack (lihat `slack_channel_name` di `config.json`).
2. **Tutup aplikasi Claude sepenuhnya lalu buka lagi.**
3. Di Claude Code ketik **`/clockify-report`**.

---

## Pemakaian harian

| Pertanyaan | Contoh jawaban |
|---|---|
| Identitas & lembur | `benar, tidak lembur` |
| Lembur yang belum dicatat | `21:00-22:00 - IIHA - Cek bug form` |
| Task yang belum selesai | `FoodBunny - Halaman artikel Markdown - 60% - 10/12` |
| Kendala | `tidak ada` |
| Rencana besok | `Lanjut halaman Markdown FoodBunny` |
| Screenshot | tempel screenshot report Clockify hari ini di chat |

Aturan laporan:
- Hari laporan = 00:00–23:59 WIB; task dihitung bila beririsan dengan hari itu.
- **Lembur** = task yang tag atau nama proyeknya mengandung "lembur" — hanya itu yang dibaca
  sebagai lembur. Ditulis dalam satu baris (rentang jam, total, alasan rangkuman).
- Bagian yang kosong (Sedang Dikerjakan, Kendala, dst.) tidak ditulis; baris Lembur selalu ada.
- Nama di laporan diambil dari **nama lengkap akun Slack**. Laporan ditolak bila email Clockify dan
  Slack berbeda.
- Laporan langsung terkirim setelah semua pertanyaan terjawab. Salah kirim? Edit/hapus pesannya di
  Slack.

## Update ke versi terbaru

```powershell
git -C "$HOME\.claude\skills\clockify-report" pull
```

## Pengaturan bersama (`config.json`)

| Kunci | Arti |
|---|---|
| `slack_channel_id` / `slack_channel_name` | Channel tujuan laporan |
| `report_sender` | `slack_user` (atas nama akun sendiri) |

Pindah channel cukup dengan mengubah `config.json` di repo; anggota tim mendapat perubahan lewat
`git pull`. Env var `SLACK_CHANNEL_ID` / `REPORT_SENDER` di komputer seseorang akan mengalahkan
nilai di `config.json` (untuk pengujian).

**Jangan pernah** menaruh API key atau token di file mana pun di repo ini.

## Masalah umum

| Pesan | Solusi |
|---|---|
| `CLOCKIFY_API_KEY belum di-set` | Jalankan setup lagi, lalu buka ulang aplikasi Claude |
| `Token Slack belum punya scope: ...` | Pemilik app menambah scope lalu Anda klik **Reinstall/Install** lagi |
| `not_in_channel` | Gabung ke channel tujuan |
| `Email Clockify (...) berbeda dengan email Slack` | Samakan email kedua akun, atau periksa token/API key milik siapa |
| `invalid_auth` / `token_revoked` | Ambil User OAuth Token baru, jalankan setup lagi |

## Struktur

```
clockify-report/
├── SKILL.md              instruksi skill (/clockify-report)
├── config.json           pengaturan bersama (tanpa rahasia)
├── setup.ps1             setup kredensial + cek koneksi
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
