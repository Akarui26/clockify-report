#!/usr/bin/env python3
"""Daily Report Clockify -> Slack (zona waktu Asia/Jakarta, WIB).

Mode (pilih satu):
  --check      Cek koneksi Clockify + konfigurasi sender, TANPA mengirim.
  --detect     Cetak JSON hasil deteksi (task, lembur, identitas) untuk
               bahan pertanyaan ke pengguna.
  --dry-run    (bawaan) Cetak draf Daily Report ke stdout, tidak mengirim.
  --send       Susun ulang laporan lalu kirim lewat sender terpilih.

Pengaturan channel pribadi (disimpan di ~/.daily-report/config.json, tanpa rahasia):
  --show-channel                 Tampilkan channel tujuan yang berlaku.
  --set-channel ID [--channel-name "#nama"]
                                 Kirim laporan Anda ke channel lain (ID mis. C0123ABCD).
  --reset-channel                Kembali ke channel bawaan tim (config.json repo).

Opsi:
  --answers PATH       File JSON jawaban pengguna (lembur, sedang dikerjakan, screenshot, dst.).
                       Bawaan: ~/.daily-report/answers.json bila ada.
  --date YYYY-MM-DD    Tanggal laporan (WIB). Bawaan: hari ini WIB.
  --sender NAME        slack_webhook | slack_user | whatsapp
                       (bawaan: env REPORT_SENDER, lalu config.json, lalu slack_webhook).
  --identity-confirmed Lewati blokir bila email Clockify & akun Slack berbeda
                       (hanya setelah pengguna mengonfirmasi secara eksplisit).

Nama laporan: nama lengkap akun Slack (sender slack_user); bila sender tidak
membawa identitas pribadi (slack_webhook), dipakai nama profil Clockify.

Rahasia (Windows: env var via setup.ps1; macOS: Keychain via setup.sh; jangan pernah ke file):
  CLOCKIFY_API_KEY, SLACK_USER_TOKEN   (SLACK_WEBHOOK_URL hanya untuk sender slack_webhook)
Pengaturan (prioritas: env var > ~/.daily-report/config.json pribadi > config.json tim):
  SLACK_CHANNEL_ID / slack_channel_id, REPORT_SENDER / report_sender

Exit code: 0 OK | 2 konfigurasi | 3 Clockify | 4 sender | 5 laporan/jawaban belum valid
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from clockify_client import ClockifyClient  # noqa: E402
from common import (  # noqa: E402
    ConfigError,
    HttpError,
    channel_setting,
    describe_channel,
    get_setting,
    load_user_config,
    now_wib,
    save_user_config,
    work_dir,
)
from report_builder import (  # noqa: E402
    LEMBUR_NOTICE,
    AnswersError,
    build_detection,
    find_placeholders,
    query_window,
    render_report,
)
from senders import DEFAULT_SENDER, SenderError, available_senders, get_sender  # noqa: E402

EXIT_OK, EXIT_CONFIG, EXIT_CLOCKIFY, EXIT_SENDER, EXIT_REPORT = 0, 2, 3, 4, 5


def _utf8_stdout() -> None:
    # Console Windows bawaan bukan UTF-8; cegah crash saat mencetak karakter non-ASCII.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Daily Report Clockify -> Slack (WIB)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="cek koneksi tanpa mengirim")
    mode.add_argument("--detect", action="store_true", help="cetak JSON deteksi")
    mode.add_argument("--dry-run", action="store_true", help="cetak draf (bawaan)")
    mode.add_argument("--send", action="store_true", help="kirim laporan")
    mode.add_argument("--show-channel", action="store_true", help="tampilkan channel tujuan")
    mode.add_argument("--set-channel", metavar="ID", help="atur channel tujuan pribadi")
    mode.add_argument("--reset-channel", action="store_true", help="kembali ke channel bawaan tim")
    parser.add_argument("--channel-name", help="nama channel untuk --set-channel, mis. #tim-a")
    parser.add_argument("--answers", type=Path, help="file JSON jawaban pengguna")
    parser.add_argument("--date", help="tanggal laporan YYYY-MM-DD (WIB)")
    parser.add_argument("--sender", choices=available_senders(), help="channel pengiriman")
    parser.add_argument("--identity-confirmed", action="store_true")
    return parser.parse_args(argv)


def _report_date(value: str | None) -> date:
    if not value:
        return now_wib().date()
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError:
        raise ConfigError(f"--date harus format YYYY-MM-DD, bukan {value!r}") from None


def _load_answers(path: Path | None) -> dict:
    if path is None:
        return {}
    if not path.is_file():
        raise AnswersError(f"File answers tidak ditemukan: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AnswersError(f"answers.json bukan JSON valid: {exc}") from None
    if not isinstance(data, dict):
        raise AnswersError("answers.json harus berupa objek JSON.")
    return data


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
MAX_IMAGE_BYTES = 20 * 1024 * 1024


def _screenshot(answers: dict) -> tuple[Path | None, str | None]:
    """Screenshot report Clockify WAJIB. Kembalikan (path, masalah)."""
    raw = str(answers.get("screenshot") or "").strip().strip('"')
    if not raw:
        return None, "screenshot report Clockify belum dilampirkan (field 'screenshot' di answers.json)"
    path = Path(raw).expanduser()
    if not path.is_file():
        return None, f"file screenshot tidak ditemukan: {path}"
    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        return None, f"screenshot harus gambar ({', '.join(sorted(IMAGE_EXTENSIONS))}), bukan {path.suffix}"
    size = path.stat().st_size
    if size == 0 or size > MAX_IMAGE_BYTES:
        return None, f"ukuran screenshot tidak valid ({size} byte, maks 20 MB)"
    return path, None


def _apply_identity(detection, identity: dict) -> str | None:
    """Pakai nama lengkap Slack sebagai nama laporan & cek email Clockify vs Slack.

    Hanya berlaku untuk sender yang membawa identitas pribadi (slack_user).
    Mengembalikan pesan masalah identitas, atau None bila aman.
    """
    if not identity or identity.get("error") or not identity.get("personal"):
        return None
    slack_name = (identity.get("nama_lengkap") or "").strip()
    if slack_name:
        detection.user_name = slack_name
        detection.name_source = "slack"
    slack_email = (identity.get("email") or "").strip().casefold()
    clockify_email = (detection.user_email or "").strip().casefold()
    if not slack_email:
        return (
            "Email akun Slack tidak terbaca. Tambahkan scope users:read.email pada Slack App, "
            "lalu authorize ulang dan perbarui SLACK_USER_TOKEN."
        )
    if not clockify_email:
        return "Email akun Clockify tidak terbaca."
    if slack_email != clockify_email:
        return (
            f"Email Clockify ({detection.user_email}) berbeda dengan email Slack "
            f"({identity.get('email')}). Kredensial mungkin milik orang yang berbeda."
        )
    return None


def _sender_name(args: argparse.Namespace) -> str:
    return args.sender or get_setting("REPORT_SENDER", "report_sender", DEFAULT_SENDER)


def _answers_path(args: argparse.Namespace) -> Path | None:
    """--answers bila diberikan; selain itu ~/.daily-report/answers.json bila ada."""
    if args.answers:
        return args.answers
    default = work_dir() / "answers.json"
    return default if default.is_file() else None


def _print_json(data: dict) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _fetch_detection(report_date: date):
    client = ClockifyClient.from_env()
    user = client.get_user()
    workspace_id = ClockifyClient.workspace_id(user)
    start, end = query_window(report_date)
    raw_entries = client.get_time_entries(workspace_id, user["id"], start, end)
    return build_detection(user, raw_entries, report_date, now_wib())


def _sender_identity(sender_name: str) -> dict:
    try:
        sender = get_sender(sender_name)
        identity = sender.identity()
        identity["sender"] = sender.name
        identity["label"] = sender.label
        return identity
    except (SenderError, ConfigError, HttpError) as exc:
        return {"sender": sender_name, "error": str(exc)}


def cmd_check(sender_name: str) -> int:
    result: dict = {"clockify": None, "sender": None}
    code = EXIT_OK
    try:
        client = ClockifyClient.from_env()
        user = client.get_user()
        result["clockify"] = {
            "ok": True,
            "nama": user.get("name"),
            "workspace_id": ClockifyClient.workspace_id(user),
        }
    except (ConfigError, HttpError) as exc:
        result["clockify"] = {"ok": False, "error": str(exc)}
        code = EXIT_CONFIG if isinstance(exc, ConfigError) else EXIT_CLOCKIFY
    try:
        result["sender"] = get_sender(sender_name).check()
    except (SenderError, ConfigError, HttpError) as exc:
        result["sender"] = {"ok": False, "sender": sender_name, "error": str(exc)}
        if code == EXIT_OK:
            code = EXIT_CONFIG if isinstance(exc, ConfigError) else EXIT_SENDER
    _print_json(result)
    return code


def cmd_detect(report_date: date, sender_name: str) -> int:
    detection = _fetch_detection(report_date)
    identity = _sender_identity(sender_name)
    problem = _apply_identity(detection, identity)
    data = detection.to_dict()
    data["nama_sumber"] = detection.name_source
    data["pengirim"] = identity
    # None = belum bisa dicek (sender belum dikonfigurasi)
    data["identitas_cocok"] = None if identity.get("error") else problem is None
    data["masalah_identitas"] = problem
    data["catatan_lembur"] = LEMBUR_NOTICE
    data["channel_tujuan"] = describe_channel(channel_setting())
    data["folder_kerja"] = str(work_dir())
    _print_json(data)
    return EXIT_OK


def cmd_dry_run(report_date: date, answers: dict, sender_name: str) -> int:
    detection = _fetch_detection(report_date)
    identity = _sender_identity(sender_name)
    problem = _apply_identity(detection, identity)
    text = render_report(detection, answers)
    print(text)
    notes = []
    if identity.get("error"):
        notes.append(f"pengirim belum siap: {identity['error']}")
    if problem:
        notes.append(f"identitas: {problem}")
    if detection.name_source != "slack":
        notes.append("nama diambil dari Clockify (nama Slack hanya tersedia dengan sender slack_user)")
    placeholders = find_placeholders(text)
    if placeholders:
        notes.append(f"masih ada {len(placeholders)} isian kosong: " + "; ".join(placeholders))
    image, image_problem = _screenshot(answers)
    if image_problem:
        notes.append(f"lampiran: {image_problem}")
    else:
        print(f"\n[Lampiran gambar di bawah pesan: {image.name}]")
    for note in notes:
        print(f"[draf] {note}", file=sys.stderr)
    return EXIT_OK


def cmd_send(report_date: date, answers: dict, sender_name: str, identity_confirmed: bool) -> int:
    detection = _fetch_detection(report_date)
    sender = get_sender(sender_name)
    identity = sender.identity()
    problem = _apply_identity(detection, identity)
    if problem and not identity_confirmed:
        print(
            f"DITOLAK: {problem} Jalankan ulang dengan --identity-confirmed hanya bila "
            "pengguna sudah mengonfirmasi secara eksplisit.",
            file=sys.stderr,
        )
        return EXIT_REPORT

    text = render_report(detection, answers)
    placeholders = find_placeholders(text)
    if placeholders:
        print(text)
        print(
            "\nDITOLAK: laporan masih punya isian kosong, tidak dikirim:\n- "
            + "\n- ".join(placeholders),
            file=sys.stderr,
        )
        return EXIT_REPORT

    image, image_problem = _screenshot(answers)
    if image_problem:
        print(f"DITOLAK: {image_problem}. Screenshot wajib dilampirkan.", file=sys.stderr)
        return EXIT_REPORT
    if not sender.supports_attachments:
        print(
            f"DITOLAK: sender '{sender.name}' tidak bisa melampirkan gambar, padahal screenshot "
            "wajib. Pakai REPORT_SENDER=slack_user.",
            file=sys.stderr,
        )
        return EXIT_REPORT

    result = sender.send(text, image)
    result["waktu_kirim"] = now_wib().strftime("%d/%m/%Y %H:%M WIB")
    _print_json(result)
    return EXIT_OK


_CHANNEL_ID_RE = re.compile(r"^[CG][A-Z0-9]{8,}$")


def cmd_show_channel() -> int:
    print(describe_channel(channel_setting()))
    return EXIT_OK


def cmd_set_channel(channel_id: str, channel_name: str | None) -> int:
    channel_id = channel_id.strip().upper()
    if not _CHANNEL_ID_RE.match(channel_id):
        raise ConfigError(
            f"Channel ID tidak valid: {channel_id!r}. Ambil dari Slack: klik nama channel > "
            "bagian paling bawah dialog (mis. C0123ABCD). Nama channel (#...) tidak bisa dipakai."
        )
    config = load_user_config()
    config["slack_channel_id"] = channel_id
    name = (channel_name or "").strip()
    if name and not name.startswith("#"):
        name = "#" + name
    if name:
        config["slack_channel_name"] = name
    else:
        config.pop("slack_channel_name", None)
    path = save_user_config(config)
    print(f"Channel pribadi disimpan di {path}")
    print(f"Channel tujuan sekarang: {describe_channel(channel_setting())}")
    return EXIT_OK


def cmd_reset_channel() -> int:
    config = load_user_config()
    config.pop("slack_channel_id", None)
    config.pop("slack_channel_name", None)
    save_user_config(config)
    print(f"Channel pribadi dihapus. Channel tujuan sekarang: {describe_channel(channel_setting())}")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    _utf8_stdout()
    args = _parse_args(argv)
    sender_name = _sender_name(args)
    try:
        if args.show_channel:
            return cmd_show_channel()
        if args.set_channel is not None:
            return cmd_set_channel(args.set_channel, args.channel_name)
        if args.reset_channel:
            return cmd_reset_channel()
        if args.check:
            return cmd_check(sender_name)
        report_date = _report_date(args.date)
        if args.detect:
            return cmd_detect(report_date, sender_name)
        answers = _load_answers(_answers_path(args))
        if args.send:
            return cmd_send(report_date, answers, sender_name, args.identity_confirmed)
        return cmd_dry_run(report_date, answers, sender_name)
    except ConfigError as exc:
        print(f"KONFIGURASI: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except AnswersError as exc:
        print(f"JAWABAN TIDAK VALID: {exc}", file=sys.stderr)
        return EXIT_REPORT
    except SenderError as exc:
        print(f"PENGIRIMAN GAGAL: {exc}", file=sys.stderr)
        return EXIT_SENDER
    except HttpError as exc:
        code = EXIT_SENDER if exc.service.startswith("Slack") else EXIT_CLOCKIFY
        print(f"API GAGAL: {exc}", file=sys.stderr)
        return code


if __name__ == "__main__":
    sys.exit(main())
