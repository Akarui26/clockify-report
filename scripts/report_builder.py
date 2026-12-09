"""Penyusun Daily Report dari time entry Clockify + jawaban pengguna.

Modul ini murni (tanpa jaringan) agar mudah diuji dengan data tiruan.

Aturan:
- Hari laporan = 00:00:00-23:59:59 WIB. Sebuah task dihitung bila rentang
  mulai-selesainya BERIRISAN dengan hari itu; durasi = bagian irisan saja.
- Task LEMBUR = task yang tag-nya atau nama proyeknya mengandung "lembur".
  Hanya task seperti itu yang dibaca sebagai lembur. Lembur ditulis di SATU
  baris "Lembur" (rentang jam + total + alasan rangkuman), tidak masuk
  "Tugas Selesai" maupun "Sedang Dikerjakan".
- Jam Masuk/Pulang dihitung dari task NON-lembur.
- Satu laporan = satu hari; tidak ada data yang dibawa ke hari berikutnya.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from common import WIB, parse_iso

LEMBUR_KEYWORD = "lembur"
PLACEHOLDER_PREFIX = "[isi:"
PLACEHOLDER_RE = re.compile(r"\[isi:[^\]]*\]")
NO_PROJECT = "Tanpa Proyek"
NO_DESCRIPTION = "(tanpa deskripsi)"
LEMBUR_NOTICE = (
    "Hanya task dengan TAG atau NAMA PROYEK yang mengandung 'lembur' yang "
    "dibaca sebagai lembur. Task lain dianggap jam kerja biasa."
)


class AnswersError(ValueError):
    """Isi answers.json tidak valid (exit code 5)."""


# --------------------------------------------------------------------------
# Waktu
# --------------------------------------------------------------------------

def day_window(report_date: date) -> tuple[datetime, datetime]:
    """Kembalikan (awal, akhir_eksklusif) hari laporan dalam WIB."""
    start = datetime(report_date.year, report_date.month, report_date.day, tzinfo=WIB)
    return start, start + timedelta(days=1)


def query_window(report_date: date) -> tuple[datetime, datetime]:
    """Rentang untuk query Clockify.

    Dimulai dari 00:00 WIB KEMARIN supaya task yang dimulai kemarin dan
    melewati tengah malam tetap terambil, lalu irisannya dipotong lokal.
    Berakhir 23:59:59 WIB hari laporan.
    """
    day_start, day_end = day_window(report_date)
    return day_start - timedelta(days=1), day_end - timedelta(seconds=1)


def fmt_hhmm(dt: datetime) -> str:
    return dt.astimezone(WIB).strftime("%H:%M")


def fmt_date(d: date) -> str:
    return d.strftime("%d/%m/%Y")


def fmt_duration(minutes: int) -> str:
    hours, mins = divmod(max(int(round(minutes)), 0), 60)
    if hours and mins:
        return f"{hours} jam {mins} min"
    if hours:
        return f"{hours} jam"
    return f"{mins} min"


def _minutes(start: datetime, end: datetime) -> int:
    return int(round((end - start).total_seconds() / 60))


# --------------------------------------------------------------------------
# Normalisasi entri Clockify
# --------------------------------------------------------------------------

@dataclass
class Entry:
    start: datetime          # sudah dipotong ke hari laporan
    end: datetime            # sudah dipotong; "sekarang" bila timer berjalan
    running: bool
    project: str
    client: str
    description: str
    tags: list[str]
    is_lembur: bool

    @property
    def minutes(self) -> int:
        return _minutes(self.start, self.end)


def _is_lembur(project: str, tags: list[str]) -> bool:
    haystack = [project, *tags]
    return any(LEMBUR_KEYWORD in (item or "").casefold() for item in haystack)


def normalize_entries(raw_entries: list[dict], report_date: date, now: datetime) -> list[Entry]:
    day_start, day_end = day_window(report_date)
    result: list[Entry] = []
    for raw in raw_entries:
        interval = raw.get("timeInterval") or {}
        start = parse_iso(interval.get("start"))
        if start is None:
            continue
        end = parse_iso(interval.get("end"))
        running = end is None
        effective_end = end or now

        clipped_start = max(start, day_start)
        clipped_end = min(effective_end, day_end)
        if clipped_end <= clipped_start:
            continue  # tidak beririsan dengan hari laporan

        project_obj = raw.get("project") or {}
        project = (project_obj.get("name") or "").strip()
        client = (project_obj.get("clientName") or "").strip()
        tags = [
            (t.get("name") or "").strip()
            for t in (raw.get("tags") or [])
            if isinstance(t, dict)
        ]
        task_obj = raw.get("task") or {}
        description = (raw.get("description") or "").strip() or (
            (task_obj.get("name") or "").strip() if isinstance(task_obj, dict) else ""
        )

        result.append(
            Entry(
                start=clipped_start.astimezone(WIB),
                end=clipped_end.astimezone(WIB),
                running=running,
                project=project,
                client=client,
                description=description or NO_DESCRIPTION,
                tags=tags,
                is_lembur=_is_lembur(project, tags),
            )
        )
    result.sort(key=lambda e: e.start)
    return result


# --------------------------------------------------------------------------
# Deteksi (hasil olahan sebelum pertanyaan ke pengguna)
# --------------------------------------------------------------------------

@dataclass
class TaskGroup:
    id: str
    project: str
    description: str
    minutes: int
    first_start: datetime
    running: bool
    intervals: list[tuple[datetime, datetime]] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "proyek": self.project or NO_PROJECT,
            "tugas": self.description,
            "durasi": fmt_duration(self.minutes),
            "menit": self.minutes,
            "jam": ", ".join(f"{fmt_hhmm(s)}-{fmt_hhmm(e)}" for s, e in self.intervals),
            "timer_berjalan": self.running,
        }


@dataclass
class Detection:
    report_date: date
    user_name: str
    user_email: str
    tasks: list[TaskGroup]
    lembur: list[TaskGroup]
    jam_masuk: datetime | None
    jam_pulang: datetime | None
    regular_running: bool
    #: "clockify" (bawaan) atau "slack" bila nama diganti nama lengkap akun Slack
    name_source: str = "clockify"

    def to_dict(self) -> dict:
        return {
            "tanggal": fmt_date(self.report_date),
            "nama": self.user_name,
            "email": self.user_email,
            "jam_masuk": fmt_hhmm(self.jam_masuk) if self.jam_masuk else None,
            "jam_pulang": None if self.regular_running or not self.jam_pulang else fmt_hhmm(self.jam_pulang),
            "timer_berjalan_non_lembur": self.regular_running,
            "tugas": [t.to_dict() for t in self.tasks],
            "lembur": [t.to_dict() for t in self.lembur],
            "lembur_rentang_tercatat": format_ranges(
                merge_intervals([iv for t in self.lembur for iv in t.intervals])
            ),
            "catatan_lembur": LEMBUR_NOTICE,
        }


def _group(entries: list[Entry], prefix: str) -> list[TaskGroup]:
    groups: dict[tuple[str, str], TaskGroup] = {}
    for entry in entries:
        key = (entry.project.casefold(), entry.description.casefold())
        group = groups.get(key)
        if group is None:
            group = TaskGroup(
                id="",
                project=entry.project,
                description=entry.description,
                minutes=0,
                first_start=entry.start,
                running=False,
            )
            groups[key] = group
        group.minutes += entry.minutes
        group.running = group.running or entry.running
        group.intervals.append((entry.start, entry.end))
    ordered = sorted(groups.values(), key=lambda g: g.first_start)
    for index, group in enumerate(ordered, start=1):
        group.id = f"{prefix}{index}"
    return ordered


def build_detection(user: dict, raw_entries: list[dict], report_date: date, now: datetime) -> Detection:
    entries = normalize_entries(raw_entries, report_date, now)
    regular = [e for e in entries if not e.is_lembur]
    lembur = [e for e in entries if e.is_lembur]
    return Detection(
        report_date=report_date,
        user_name=(user.get("name") or "").strip() or "[isi: nama]",
        user_email=(user.get("email") or "").strip(),
        tasks=_group(regular, "T"),
        lembur=_group(lembur, "L"),
        jam_masuk=min((e.start for e in regular), default=None),
        jam_pulang=max((e.end for e in regular), default=None),
        regular_running=any(e.running for e in regular),
    )


# --------------------------------------------------------------------------
# Rentang lembur
# --------------------------------------------------------------------------

def merge_intervals(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged: list[list[datetime]] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(s, e) for s, e in merged]


def format_ranges(intervals: list[tuple[datetime, datetime]]) -> str:
    return ", ".join(f"{fmt_hhmm(s)}-{fmt_hhmm(e)}" for s, e in intervals)


_TIME_RANGE_RE = re.compile(r"^\s*(\d{1,2})[:.](\d{2})\s*-\s*(\d{1,2})[:.](\d{2})\s*$")


def parse_manual_range(text: str, report_date: date) -> tuple[datetime, datetime]:
    match = _TIME_RANGE_RE.match(text or "")
    if not match:
        raise AnswersError(f"Format jam lembur tidak valid: {text!r} (contoh: 21:00-22:30)")
    h1, m1, h2, m2 = (int(x) for x in match.groups())
    if not (0 <= h1 <= 23 and 0 <= h2 <= 24 and 0 <= m1 <= 59 and 0 <= m2 <= 59):
        raise AnswersError(f"Jam lembur di luar rentang: {text!r}")
    base = datetime(report_date.year, report_date.month, report_date.day, tzinfo=WIB)
    start = base + timedelta(hours=h1, minutes=m1)
    end = base + timedelta(hours=h2, minutes=m2)
    if end <= start:  # melewati tengah malam
        end += timedelta(days=1)
    return start, end


# --------------------------------------------------------------------------
# Jawaban pengguna (answers.json)
# --------------------------------------------------------------------------

_DATE_FORMATS = ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y")


def _is_blank(value: object) -> bool:
    return value is None or str(value).strip().casefold() in ("", "-", "tidak ada", "tidak tahu")


def normalize_estimate(value: object, report_date: date) -> str | None:
    """Estimasi selesai bersifat opsional: kosong -> None (tidak ditulis)."""
    if _is_blank(value):
        return None
    text = str(value).strip().casefold()
    if text == "besok":
        return fmt_date(report_date + timedelta(days=1))
    if text == "lusa":
        return fmt_date(report_date + timedelta(days=2))
    for fmt in _DATE_FORMATS:
        try:
            return fmt_date(datetime.strptime(text, fmt).date())
        except ValueError:
            pass
    short = re.match(r"^(\d{1,2})/(\d{1,2})$", text)
    if short:
        day, month = int(short.group(1)), int(short.group(2))
        year = report_date.year + (1 if month < report_date.month else 0)
        try:
            return fmt_date(date(year, month, day))
        except ValueError:
            pass
    raise AnswersError(f"Format estimasi tidak dikenali: {value!r} (pakai DD/MM/YYYY)")


def normalize_progress(value: object) -> int | None:
    """Progres bersifat opsional: kosong -> None (tidak ditulis)."""
    if _is_blank(value):
        return None
    text = str(value).strip().rstrip("%").strip()
    try:
        number = int(round(float(text)))
    except ValueError:
        raise AnswersError(f"Progres harus angka persen, bukan {value!r}") from None
    if not 0 <= number <= 100:
        raise AnswersError(f"Progres harus 0-100, bukan {number}")
    return number


def _str_list(answers: dict, key: str) -> list[str] | None:
    if key not in answers:
        return None
    value = answers[key]
    if value is None:
        return []
    if not isinstance(value, list):
        raise AnswersError(f"'{key}' harus berupa daftar (list).")
    return [str(item).strip() for item in value if str(item).strip()]


def _hhmm(value: object, label: str) -> str:
    text = str(value or "").strip().replace(".", ":")
    if not re.match(r"^\d{1,2}:\d{2}$", text):
        raise AnswersError(f"{label} harus format HH:MM, bukan {value!r}")
    hours, minutes = text.split(":")
    return f"{int(hours):02d}:{minutes}"


# --------------------------------------------------------------------------
# Render laporan
# --------------------------------------------------------------------------

def render_report(detection: Detection, answers: dict | None = None) -> str:
    """Susun teks Daily Report sesuai template.

    Bagian yang belum bisa diisi ditandai placeholder "[isi: ...]" dan
    membuat --send menolak mengirim.
    """
    answers = answers or {}
    if not isinstance(answers, dict):
        raise AnswersError("answers.json harus berupa objek JSON.")
    report_date = detection.report_date
    task_ids = {t.id for t in detection.tasks}

    # --- Jam masuk / pulang -------------------------------------------------
    if answers.get("jam_masuk"):
        jam_masuk = _hhmm(answers["jam_masuk"], "jam_masuk")
    elif detection.jam_masuk:
        jam_masuk = fmt_hhmm(detection.jam_masuk)
    else:
        jam_masuk = "[isi: jam masuk - tidak ada task non-lembur]"

    if answers.get("jam_pulang"):
        jam_pulang = _hhmm(answers["jam_pulang"], "jam_pulang")
    elif detection.regular_running:
        jam_pulang = "[isi: jam pulang - timer masih berjalan]"
    elif detection.jam_pulang:
        jam_pulang = fmt_hhmm(detection.jam_pulang)
    else:
        jam_pulang = "[isi: jam pulang - tidak ada task non-lembur]"

    # --- Lembur (satu baris) -----------------------------------------------
    intervals = [iv for t in detection.lembur for iv in t.intervals]
    manual = answers.get("lembur_manual") or []
    if not isinstance(manual, list):
        raise AnswersError("'lembur_manual' harus berupa daftar.")
    for item in manual:
        if not isinstance(item, dict) or not item.get("jam"):
            raise AnswersError("Setiap 'lembur_manual' wajib punya field 'jam' (contoh 21:00-22:00).")
        intervals.append(parse_manual_range(item["jam"], report_date))

    lembur_lines: list[str]
    if intervals:
        merged = merge_intervals(intervals)
        total_lembur = sum(_minutes(s, e) for s, e in merged)
        lembur_lines = [
            f"Lembur     : Ya ({format_ranges(merged)})",
            f"Jam lembur : {fmt_duration(total_lembur)}",
        ]
        alasan = str(answers.get("lembur_alasan") or "").strip()
        if alasan:  # opsional: hanya ditulis bila ada
            lembur_lines.append(f"alasan: {alasan}")
    else:
        lembur_lines = ["Lembur     : Tidak"]

    # --- Total jam kerja (non-lembur) ----------------------------------------
    # Gabungan rentang task non-lembur (tumpang tindih tidak dihitung dua kali).
    # Bila timer masih berjalan dan pengguna memberi jam pulang, potong di jam itu.
    cutoff: datetime | None = None
    if answers.get("jam_pulang") and detection.regular_running:
        h, m = (int(x) for x in jam_pulang.split(":"))
        cutoff = datetime(report_date.year, report_date.month, report_date.day, tzinfo=WIB) + timedelta(
            hours=h, minutes=m
        )

    def clip(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
        if cutoff is None:
            return intervals
        return [(s, min(e, cutoff)) for s, e in intervals if s < cutoff]

    def task_minutes(task: TaskGroup) -> int:
        return sum(_minutes(s, e) for s, e in clip(task.intervals))

    regular = clip([iv for t in detection.tasks for iv in t.intervals])
    total_kerja = sum(_minutes(s, e) for s, e in merge_intervals(regular)) if regular else 0

    # --- Tugas selesai ------------------------------------------------------
    moved = answers.get("pindah_ke_sedang_dikerjakan") or []
    if not isinstance(moved, list):
        raise AnswersError("'pindah_ke_sedang_dikerjakan' harus berupa daftar id task (mis. [\"T3\"]).")
    unknown = [m for m in moved if m not in task_ids]
    if unknown:
        raise AnswersError(f"Id task tidak dikenal di 'pindah_ke_sedang_dikerjakan': {unknown}")
    done_tasks = [t for t in detection.tasks if t.id not in set(moved)]
    # Proyek hanya ditulis bila tercatat di Clockify (data opsional).
    done_tasks = [t for t in done_tasks if task_minutes(t) > 0]
    done_lines = [
        f"{i}. " + " - ".join(p for p in (t.project, t.description, fmt_duration(task_minutes(t))) if p)
        for i, t in enumerate(done_tasks, start=1)
    ]

    # --- Sedang dikerjakan --------------------------------------------------
    if "sedang_dikerjakan" not in answers:
        wip_lines = ["[isi: apakah masih ada task yang belum selesai hari ini?]"]
    else:
        wip_items = answers.get("sedang_dikerjakan") or []
        if not isinstance(wip_items, list):
            raise AnswersError("'sedang_dikerjakan' harus berupa daftar.")
        wip_lines = []
        for i, item in enumerate(wip_items, start=1):
            if not isinstance(item, dict) or not str(item.get("tugas") or "").strip():
                raise AnswersError("Setiap 'sedang_dikerjakan' wajib punya field 'tugas'.")
            proyek = str(item.get("proyek") or "").strip()
            tugas = str(item["tugas"]).strip()
            # Progres & estimasi opsional: hanya ditulis bila ada isinya.
            progres = normalize_progress(item.get("progres"))
            estimasi = normalize_estimate(item.get("estimasi"), report_date)
            parts = [proyek, tugas]
            if progres is not None:
                parts.append(f"progres {progres}%")
            if estimasi:
                parts.append(f"estimasi selesai {estimasi}")
            wip_lines.append(f"{i}. " + " - ".join(p for p in parts if p))

    # --- Kendala & rencana besok -------------------------------------------
    def bullet_section(key: str, question: str) -> list[str]:
        items = _str_list(answers, key)
        if items is None:
            return [f"- [isi: {question}]"]
        return [f"- {item}" for item in items]

    kendala_lines = bullet_section("kendala", "kendala / butuh bantuan")
    besok_lines = bullet_section("rencana_besok", "rencana besok")

    lines = [
        f"Daily Report - {detection.user_name} - {fmt_date(report_date)}",
        "",
        f"Jam Masuk  : {jam_masuk}",
        f"Jam Pulang : {jam_pulang}",
    ]
    if total_kerja:
        lines.append(f"Total : {fmt_duration(total_kerja)}")
    lines += lembur_lines
    # Bagian di bawah hanya ditulis bila ada isinya (atau masih placeholder).
    # Baris Lembur selalu ada karena Ya/Tidak-nya adalah data.
    for title, body in (
        ("Tugas Selesai:", done_lines),
        ("Sedang Dikerjakan:", wip_lines),
        ("Kendala / Butuh Bantuan:", kendala_lines),
        ("Rencana Besok:", besok_lines),
    ):
        if body:
            lines += ["", title, *body]
    return "\n".join(lines)


def find_placeholders(text: str) -> list[str]:
    return PLACEHOLDER_RE.findall(text)
