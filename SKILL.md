---
name: clockify-report
description: Susun dan kirim Daily Report harian dari Clockify ke Slack (WIB) beserta screenshot report Clockify, memakai script Python deterministik. Pakai untuk "daily report", "laporan harian", "absensi Clockify", kecuali pengguna meminta metode AI / tanpa script.
---

# Daily Report Clockify → Slack (metode script)

Script `scripts/run_attendance.py` (di folder skill ini) mengambil data Clockify, menghitung jam
dan lembur secara deterministik, lalu menyusun teks sesuai template Daily Report kantor.
Tugasmu: menjalankan script, menanyakan hal yang tidak ada di Clockify, lalu **langsung mengirim
setelah semua pertanyaan (P0–P5) terjawab** — tidak ada pertanyaan konfirmasi "kirim?" lagi.
Memanggil skill ini dan menjawab semua pertanyaannya adalah persetujuan pengguna untuk mengirim.

## Aturan keras

- Jangan pernah menulis, menampilkan, atau meminta nilai `CLOCKIFY_API_KEY`, `SLACK_WEBHOOK_URL`,
  `SLACK_USER_TOKEN`. Script membacanya sendiri dari environment.
- Jalankan `--send` hanya bila: semua pertanyaan P0–P5 sudah dijawab, identitas tidak bermasalah,
  screenshot ada, dan `--dry-run` tidak menyebut isian kosong/masalah lampiran. Bila salah satu
  belum terpenuhi, tanyakan dulu — jangan kirim.
- Kirim hanya sekali per laporan; jangan mengulang `--send` setelah sukses.
- Satu laporan = satu hari. Jangan membawa jawaban/laporan hari lain.
- Jangan menambah atau mengarang task yang tidak ada di Clockify atau tidak disebut pengguna.

## Perintah

Bisa dijalankan dari folder mana pun. `<SKILL_DIR>` = folder skill ini (selalu beri tanda kutip).
`<FOLDER_KERJA>` = nilai `folder_kerja` dari `--detect` (`~/.daily-report`), tempat answers.json dan
salinan screenshot hari ini. `--dry-run`/`--send` otomatis membaca `<FOLDER_KERJA>/answers.json`.

```bash
python -B "<SKILL_DIR>/scripts/run_attendance.py" --check     # cek koneksi, tanpa kirim
python -B "<SKILL_DIR>/scripts/run_attendance.py" --detect    # JSON deteksi
python -B "<SKILL_DIR>/scripts/run_attendance.py" --dry-run   # validasi teks laporan
python -B "<SKILL_DIR>/scripts/run_attendance.py" --send      # kirim
```

Di macOS pakai `python3` (bukan `python`) untuk semua perintah di atas.

Channel tujuan bisa diatur per orang (disimpan di `~/.daily-report/config.json`, bukan rahasia).
Bawaan tim ada di `config.json` repo. Bila pengguna minta ganti channel, jalankan:

```bash
python -B "<SKILL_DIR>/scripts/run_attendance.py" --show-channel                       # channel yang berlaku
python -B "<SKILL_DIR>/scripts/run_attendance.py" --set-channel C0123ABCD --channel-name "#nama"
python -B "<SKILL_DIR>/scripts/run_attendance.py" --reset-channel                      # kembali ke bawaan tim
```

Channel ID ada di Slack: klik nama channel → bagian paling bawah dialog. Nama `#channel` saja tidak
cukup; minta pengguna menyalin ID-nya. Tampilkan `channel_tujuan` dari `--detect` di P0.

Opsi: `--date YYYY-MM-DD` (laporan tanggal lain), `--answers PATH`, `--sender slack_webhook|slack_user`.
Exit code: 0 OK, 2 env var/konfigurasi, 3 Clockify, 4 Slack, 5 isian kosong / jawaban tidak valid /
identitas tidak cocok / screenshot belum ada. Bila exit 2 atau error scope/token, sampaikan env var
atau scope yang kurang (tanpa nilainya) dan sarankan pengguna menjalankan setup sendiri di terminal
(input rahasia tidak boleh lewat chat):
- Windows: `powershell -ExecutionPolicy Bypass -File "<SKILL_DIR>/setup.ps1"`
- macOS: `bash "<SKILL_DIR>/setup.sh"`

Lihat `<SKILL_DIR>/README.md`.

## Alur

### 1. Deteksi
Jalankan `--detect`. Simpan hasilnya dalam ingatan percakapan: `nama`, `tanggal`, `tugas` (id `T1..`),
`lembur` (id `L1..`), `lembur_rentang_tercatat`, `timer_berjalan_non_lembur`, `pengirim`.

### 2. P0 — Identitas
`nama` sudah berupa nama lengkap akun Slack bila `nama_sumber` = `slack` (sender `slack_user`);
bila `clockify`, nama diambil dari profil Clockify (mode webhook/uji coba). Tampilkan:
> Laporan atas nama: **{nama}** (sumber: {nama_sumber}) — tanggal {tanggal}
> Akan dikirim lewat: {pengirim.label} sebagai **{pengirim.nama}** ke **{channel_tujuan}**
> Benar?

- Jika `pengirim.error` ada, tampilkan pesannya.
- Jika `identitas_cocok` false, tampilkan `masalah_identitas` (mis. email Clockify ≠ email Slack) dan
  jangan lanjut sebelum pengguna menegaskan.
- Jika pengguna menjawab tidak benar → berhenti.

### 3. P1 — Lembur
Selalu tampilkan catatan ini dulu (dari `catatan_lembur`):
> ℹ️ Hanya task dengan TAG atau NAMA PROYEK yang mengandung "lembur" yang dibaca sebagai lembur.
> Task lain dianggap jam kerja biasa.

- Jika `lembur` tidak kosong, daftar task-nya (jam · proyek - tugas · durasi), lalu tanya:
  > Apakah ada lembur yang **belum dicatat** di Clockify, atau sudah semua?
- Jika kosong:
  > Tidak ada task lembur yang tercatat. Apakah hari ini ada lembur yang belum dicatat? (ya/tidak)

**P1a** (bila ada yang belum dicatat):
> Sebutkan lembur yang belum tercatat, satu per baris: `Jam - Proyek - Tugas`
> contoh: `21:00-22:00 - IIHA - Cek bug form`

**P1b** (bila total lembur ≥ 1 task, tercatat + manual) — tanyakan dalam satu pesan:
> Dari task lembur berikut, mana yang sudah selesai? Yang belum, sebutkan progresnya.
> 1. … 2. …   — contoh jawaban: `1 selesai, 2 belum 50%`

Lalu **rangkum alasan lembur menjadi satu kalimat** yang rapi berbahasa Indonesia, diawali "karena",
berdasarkan deskripsi semua task lembur (tercatat + manual). Status yang belum selesai cukup jadi
informasi di dalam kalimat itu. Contoh: deskripsi "Tugas IIha" & "deploy damnshoes" (belum, 50%) →
`karena mengerjakan tugas IIHA dan deploy website Damnshoes yang masih berjalan (progres 50%)`.
Tampilkan baris lembur yang akan dipakai dan beri tahu bahwa alasan bisa dikoreksi sekarang
(sebelum pertanyaan berikutnya), karena laporan akan langsung dikirim setelah semua terjawab.
Lembur TIDAK dimasukkan ke Tugas Selesai maupun Sedang Dikerjakan.

### 4. P2 — Task non-lembur yang belum selesai
> Apa masih ada task yang belum selesai hari ini?

Jika `timer_berjalan_non_lembur` true, sebutkan task yang timernya masih berjalan dan tanyakan juga
jam pulang (`HH:MM`).

**P2b** (bila ya):
> Sebutkan pekerjaan, sudah berapa persen, dan estimasi tanggal selesai. Satu per baris:
> `Proyek - Tugas - Persen - Tanggal`   contoh: `FoodBunny - Halaman artikel Markdown - 60% - 10/12`

Tahun boleh dihilangkan; "besok"/"lusa" diterima. Cocokkan tiap jawaban dengan daftar `tugas`:
task yang sama/mirip dipindah dari Tugas Selesai (masukkan id-nya ke `pindah_ke_sedang_dikerjakan`).
Jika ragu task mana yang dimaksud, tanyakan.

### 5. P3 & P4
> Ada kendala atau butuh bantuan? (jawab "tidak ada" bila tidak ada)

> Apa rencana besok?

Untuk P4 tawarkan saran dari isi Sedang Dikerjakan dan lembur yang belum selesai.

### 5b. P5 — Screenshot report Clockify (WAJIB)
> 📎 Lampirkan screenshot report Clockify hari ini: tempel gambarnya di chat ini, atau tulis lokasi
> filenya (PNG/JPG).

- Gambar yang ditempel di chat tersedia sebagai file; pakai path dari keterangan sumber gambarnya
  (mis. `[Image: source: C:\...\images\1.png]`). Bila path tidak terlihat, minta pengguna menulis
  lokasi filenya.
- Laporan tidak bisa dikirim tanpa screenshot. Jika pengguna belum bisa melampirkan, tunda
  pengiriman; jangan pernah mengirim tanpa gambar.
- Lihat gambarnya; bila jelas bukan halaman Clockify atau bukan tanggal laporan, beri tahu pengguna
  dan minta konfirmasi (jangan kirim sebelum dijawab).
- Salin gambar ke `<FOLDER_KERJA>/screenshot-<YYYY-MM-DD>.<ext>` (file sementara chat bisa terhapus)
  dan pakai path salinan itu di answers.json.
- Pertanyaan P2–P5 boleh ditanyakan dalam satu pesan agar cepat.

### 6. Tulis answers.json
Tulis ke `<FOLDER_KERJA>/answers.json` (timpa bila ada):

```json
{
  "lembur_manual": [{"jam": "21:00-22:00", "proyek": "IIHA", "tugas": "Cek bug form"}],
  "lembur_alasan": "karena mengerjakan tugas IIHA dan deploy website Damnshoes yang masih berjalan (progres 50%)",
  "pindah_ke_sedang_dikerjakan": ["T3"],
  "sedang_dikerjakan": [
    {"proyek": "FoodBunny", "tugas": "Halaman artikel versi Markdown", "progres": 60, "estimasi": "10/12/2026"}
  ],
  "kendala": ["Menunggu akses hosting dari klien IIHA"],
  "rencana_besok": ["Lanjut halaman Markdown FoodBunny"],
  "jam_pulang": "17:30",
  "screenshot": "C:\\Users\\nama\\.daily-report\\screenshot-2026-12-09.png"
}
```

- `screenshot`: path absolut salinan gambar dari P5 (wajib; escape `\` sebagai `\\` di JSON).

- `sedang_dikerjakan`, `kendala`, `rencana_besok`: tulis `[]` bila jawabannya tidak ada — bagian
  itu lalu tidak ditulis sama sekali di laporan (key yang hilang = dianggap belum ditanyakan dan
  muncul sebagai `[isi: ...]`). Baris Lembur selalu ditulis.
- `jam_masuk` / `jam_pulang` hanya diisi bila pengguna mengoreksi atau timer masih berjalan.
- `lembur_alasan` wajib bila ada lembur.

### 7. Validasi diam-diam
Jalankan `--dry-run` (tanpa meminta konfirmasi). Jika stderr
menyebut isian kosong atau masalah lampiran, tanyakan bagian itu, perbarui answers.json, ulangi
langkah ini. Jika bersih, lanjut langsung ke langkah 8.

### 8. Kirim langsung
Jalankan `--send`.
- Exit 5 karena email Clockify dan Slack berbeda: tampilkan pesannya, tanya pengguna; hanya jika
  pengguna menyatakan benar, ulangi dengan `--identity-confirmed`.
- Exit lain ≠ 0: tampilkan pesan error; jangan mengulang otomatis lebih dari sekali.
- Sukses: tampilkan teks laporan yang terkirim (output `--dry-run`) dalam blok kode, sebutkan
  lampiran screenshot, waktu kirim, dan "dikirim sebagai". Lalu hapus `<FOLDER_KERJA>/answers.json`
  dan salinan screenshot. Bila ada yang perlu dikoreksi, pengguna menghapus/mengedit pesan di Slack
  sendiri.
