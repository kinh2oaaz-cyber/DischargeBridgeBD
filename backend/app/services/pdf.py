"""Printable discharge & recovery summary (A4, English or Bangla).

Everything comes from the patient's own record: the hospital document, the
confirmed care plan and patient-entered data. The document labels which parts
are hospital information, patient-entered, AI-generated or clinician-reviewed,
and never fills in missing clinical values.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    CareTask,
    DischargeRecord,
    ExtractedDischargeData,
    FollowUpAppointment,
    MedicationOrder,
    User,
    WarningEvent,
)

FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"

PRIMARY = (14, 110, 100)
PRIMARY_BG = (231, 243, 242)
INK = (42, 39, 35)
SOFT = (107, 102, 95)
LINE = (228, 225, 218)
SURFACE = (255, 255, 255)
SOFT_BG = (247, 245, 241)
DANGER = (169, 58, 46)
DANGER_BG = (250, 233, 230)
WARNING_BG = (251, 241, 220)
WARNING_INK = (122, 84, 12)

SECTIONS = (
    "patient",
    "discharge",
    "medications",
    "followups",
    "recovery",
    "warnings",
    "checklist",
    "verification",
)

LABELS: dict[str, dict[str, str]] = {
    "en": {
        "title": "Discharge & Recovery Summary",
        "tagline": "From Hospital to Home, Safely.",
        "generated": "Generated",
        "patient": "Patient information",
        "name": "Patient name",
        "id": "Patient ID",
        "hospital": "Hospital",
        "dischargeDate": "Discharge date",
        "diagnosis": "Discharge diagnosis",
        "diagnosisNote": "Exactly as recorded in the source document.",
        "medicines": "Medication schedule",
        "medicine": "Medicine",
        "dose": "Dose",
        "frequency": "Frequency",
        "timing": "Timing",
        "duration": "Duration",
        "instructions": "Special instructions",
        "noMedicines": "No medicines are recorded in the care plan.",
        "followups": "Follow-up appointments",
        "date": "Date",
        "time": "Time",
        "doctor": "Doctor",
        "purpose": "Purpose",
        "noFollowups": "No follow-up appointments are recorded.",
        "care": "Recovery instructions & checklist",
        "task": "Task",
        "status": "Status",
        "warnings": "Warning signs & when to get help",
        "noWarnings": "No warning signs are recorded.",
        "emergency": "In an emergency call 999",
        "emergencyBody":
            "Chest pain, heavy bleeding, trouble breathing, seizure or unconsciousness: call 999 now or go to the nearest emergency department.",
        "pending": "Pending",
        "completed": "Completed",
        "legend": "Where this information comes from",
        "legendH": "Hospital discharge document",
        "legendP": "Entered by the patient/family",
        "legendA": "AI-generated explanation (unverified)",
        "legendC": "Reviewed by a clinician",
        "legendU": "Unverified",
        "disclaimer":
            "This is a digital care-management summary. It does not replace the original hospital discharge document.",
        "page": "Page",
        "source": "Source",
        "empty": "Nothing recorded",
    },
    "bn": {
        "title": "ডিসচার্জ ও সুস্থতার সারাংশ",
        "tagline": "হাসপাতাল থেকে বাড়ি, নিরাপদে।",
        "generated": "তৈরির তারিখ",
        "patient": "রোগীর তথ্য",
        "name": "রোগীর নাম",
        "id": "রোগী আইডি",
        "hospital": "হাসপাতাল",
        "dischargeDate": "ডিসচার্জের তারিখ",
        "diagnosis": "ডিসচার্জ রোগনির্ণয়",
        "diagnosisNote": "মূল কাগজে যেভাবে লেখা আছে ঠিক সেভাবে।",
        "medicines": "ওষুধের তালিকা",
        "medicine": "ওষুধ",
        "dose": "ডোজ",
        "frequency": "কতবার",
        "timing": "সময়",
        "duration": "কতদিন",
        "instructions": "বিশেষ নির্দেশনা",
        "noMedicines": "পরিচর্যার পরিকল্পনায় কোনো ওষুধ নথিভুক্ত নেই।",
        "followups": "ফলোআপ অ্যাপয়েন্টমেন্ট",
        "date": "তারিখ",
        "time": "সময়",
        "doctor": "চিকিৎসক",
        "purpose": "উদ্দেশ্য",
        "noFollowups": "কোনো ফলোআপ অ্যাপয়েন্টমেন্ট নথিভুক্ত নেই।",
        "care": "সুস্থতার নির্দেশনা ও চেকলিস্ট",
        "task": "কাজ",
        "status": "অবস্থা",
        "warnings": "বিপদচিহ্ন ও কখন সাহায্য নেবেন",
        "noWarnings": "কোনো বিপদচিহ্ন নথিভুক্ত নেই।",
        "emergency": "জরুরি অবস্থায় ৯৯৯-এ কল করুন",
        "emergencyBody":
            "বুকে ব্যথা, অতিরিক্ত রক্তক্ষরণ, শ্বাসকষ্ট, খিঁচুনি বা অচেতন হলে এখনই ৯৯৯-এ কল করুন বা নিকটতম জরুরি বিভাগে যান।",
        "pending": "বাকি",
        "completed": "সম্পন্ন",
        "legend": "এই তথ্যগুলো কোথা থেকে এসেছে",
        "legendH": "হাসপাতালের ডিসচার্জ কাগজ",
        "legendP": "রোগী/পরিবার লিখেছেন",
        "legendA": "AI-তৈরি ব্যাখ্যা (যাচাই করা হয়নি)",
        "legendC": "চিকিৎসক যাচাই করেছেন",
        "legendU": "যাচাই করা হয়নি",
        "disclaimer":
            "এটি একটি ডিজিটাল পরিচর্যা সারাংশ। এটি মূল হাসপাতালের ডিসচার্জ কাগজের বিকল্প নয়।",
        "page": "পৃষ্ঠা",
        "source": "উৎস",
        "empty": "কিছু নথিভুক্ত নেই",
    },
}

STATUS_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "active": "Active",
        "stopped": "Stopped",
        "completed": "Completed",
        "cancelled": "Cancelled",
        "scheduled": "Scheduled",
        "rescheduled": "Rescheduled",
        "missed": "Missed",
        "pending": "Pending",
        "assigned": "Assigned",
        "in_progress": "In progress",
        "done": "Done",
        "open": "Open",
        "acknowledged": "Acknowledged",
        "resolved": "Resolved",
    },
    "bn": {
        "active": "চালু",
        "stopped": "বন্ধ",
        "completed": "সম্পন্ন",
        "cancelled": "বাতিল",
        "scheduled": "নির্ধারিত",
        "rescheduled": "নতুন তারিখে",
        "missed": "মিস হয়েছে",
        "pending": "বাকি",
        "assigned": "দায়িত্ব দেওয়া",
        "in_progress": "চলছে",
        "done": "সম্পন্ন",
        "open": "খোলা",
        "acknowledged": "দেখা হয়েছে",
        "resolved": "সমাধান হয়েছে",
    },
}


class SummaryPDF(FPDF):
    def __init__(self, lang: str):
        super().__init__(format="A4")
        self.lang = lang if lang in LABELS else "en"
        self.labels = LABELS[self.lang]
        self.set_auto_page_break(auto=True, margin=24)
        self.set_margins(14, 14, 14)
        self.add_font("Latin", "", str(FONT_DIR / "NotoSans-Regular.ttf"))
        self.add_font("Latin", "B", str(FONT_DIR / "NotoSans-Bold.ttf"))
        self.add_font("Bengali", "", str(FONT_DIR / "NotoSansBengali-Regular.ttf"))
        self.add_font("Bengali", "B", str(FONT_DIR / "NotoSansBengali-Bold.ttf"))
        self.set_text_shaping(True)
        # Mixed-language documents: missing glyphs come from the other script's font.
        self.set_fallback_fonts(["Bengali"] if self.lang == "en" else ["Latin"])
        self.alias_nb_pages()

    # -- fonts ---------------------------------------------------------
    def font(self, size: float, bold: bool = False) -> None:
        family = "Bengali" if self.lang == "bn" else "Latin"
        self.set_font(family, "B" if bold else "", size)

    # -- chrome --------------------------------------------------------
    def header(self) -> None:
        self.set_fill_color(*PRIMARY)
        self.rect(0, 0, 210, 24, style="F")
        self.set_text_color(255, 255, 255)
        self.font(13, bold=True)
        self.set_xy(14, 6)
        self.cell(0, 6, "DischargeBridge BD", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.font(8)
        self.set_x(14)
        self.cell(0, 4, self.labels["tagline"])
        self.set_text_color(*INK)
        self.set_y(30)

    def footer(self) -> None:
        self.set_y(-18)
        self.set_draw_color(*LINE)
        self.line(14, self.get_y(), 196, self.get_y())
        self.set_y(self.get_y() + 1)
        self.set_text_color(*SOFT)
        self.font(7)
        self.cell(0, 4, self.labels["disclaimer"], align="L")
        self.set_y(self.get_y() + 4)
        self.cell(
            0,
            4,
            f"{self.labels['page']} {self.page_no()} / {{nb}}",
            align="R",
        )

    # -- building blocks ----------------------------------------------
    def heading(self, text: str) -> None:
        if self.get_y() > 255:
            self.add_page()
        self.ln(4)
        self.set_text_color(*PRIMARY)
        self.font(11, bold=True)
        self.cell(0, 7, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*PRIMARY)
        self.set_line_width(0.4)
        self.line(14, self.get_y(), 196, self.get_y())
        self.set_line_width(0.2)
        self.ln(3)

    def body(self, text: str, *, color=INK, size: float = 9, bold: bool = False) -> None:
        self.set_text_color(*color)
        self.font(size, bold=bold)
        self.multi_cell(0, 5, text, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def soft(self, text: str, size: float = 8) -> None:
        self.body(text, color=SOFT, size=size)

    def kv(self, label: str, value: str | None) -> None:
        if not value:
            return
        self.set_text_color(*SOFT)
        self.font(8)
        self.cell(38, 5.5, label)
        self.set_text_color(*INK)
        self.font(9)
        self.multi_cell(0, 5.5, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    def table_header(self, columns: list[tuple[str, int]]) -> None:
        self.set_fill_color(*PRIMARY_BG)
        self.set_text_color(*PRIMARY)
        self.font(8, bold=True)
        for title, width in columns:
            self.cell(width, 7, title, border=0, fill=True)
        self.ln(7)

    def table_row(self, cells: list[tuple[str, int]], index: int) -> None:
        line_height = 5.5
        # compute the tallest wrapped cell
        heights = []
        self.font(8.5)
        for text, width in cells:
            lines = max(1, len(self.multi_cell(width, line_height, text or "-", dry_run=True, output="LINES")))
            heights.append(lines)
        row_height = max(heights) * line_height + 2
        if self.get_y() + row_height > 270:
            self.add_page()
        if index % 2 == 1:
            self.set_fill_color(*SOFT_BG)
            self.rect(14, self.get_y(), 182, row_height, style="F")
        x = 14
        y = self.get_y()
        for (text, width), lines in zip(cells, heights):
            self.set_xy(x, y + 1)
            self.set_text_color(*INK)
            self.font(8.5)
            self.multi_cell(width, line_height, text or "-")
            x += width
        self.set_xy(14, y + row_height)

    def notice(self, title: str, text: str, *, background=DANGER_BG, ink=DANGER) -> None:
        self.ln(2)
        required = 8 + 5 * (1 + len(text) // 95)
        if self.get_y() + required > 270:
            self.add_page()
        y = self.get_y()
        self.set_fill_color(*background)
        self.rect(14, y, 182, required, style="F", round_corners=True, corner_radius=2)
        self.set_xy(18, y + 3)
        self.set_text_color(*ink)
        self.font(9, bold=True)
        self.cell(0, 5, title, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_x(18)
        self.font(8.5)
        self.multi_cell(174, 5, text)
        self.set_y(y + required + 2)


def _status(lang: str, value: str | None) -> str:
    if not value:
        return ""
    return STATUS_LABELS.get(lang, STATUS_LABELS["en"]).get(value, value)


def _patient_code(patient_id: uuid.UUID) -> str:
    return f"DB-{patient_id.hex[:8].upper()}"


def build_summary_pdf(
    db: Session,
    record: DischargeRecord,
    *,
    lang: str = "en",
    sections: set[str] | None = None,
    generated_by: User | None = None,
) -> bytes:
    """Render the summary and return the PDF bytes."""
    wanted = sections or set(SECTIONS)
    patient = db.get(User, record.patient_user_id)
    extraction = db.execute(
        select(ExtractedDischargeData).where(
            ExtractedDischargeData.discharge_record_id == record.id,
            ExtractedDischargeData.is_current.is_(True),
        )
    ).scalar_one_or_none()
    orders = (
        db.execute(
            select(MedicationOrder).where(
                MedicationOrder.discharge_record_id == record.id,
                MedicationOrder.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    followups = (
        db.execute(
            select(FollowUpAppointment).where(
                FollowUpAppointment.discharge_record_id == record.id,
                FollowUpAppointment.deleted_at.is_(None),
            )
        )
        .scalars()
        .all()
    )
    tasks = (
        db.execute(select(CareTask).where(CareTask.discharge_record_id == record.id))
        .scalars()
        .all()
    )
    warnings = (
        db.execute(select(WarningEvent).where(WarningEvent.discharge_record_id == record.id))
        .scalars()
        .all()
    )

    pdf = SummaryPDF(lang)
    labels = pdf.labels
    pdf.add_page()

    # Title block
    pdf.set_text_color(*INK)
    pdf.font(17, bold=True)
    pdf.multi_cell(0, 8, labels["title"], new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.soft(
        f"{labels['generated']}: {datetime.now(timezone.utc).astimezone().strftime('%Y-%m-%d %H:%M')}"
    )
    pdf.ln(2)

    if "patient" in wanted:
        pdf.heading(labels["patient"])
        pdf.kv(labels["name"], patient.full_name if patient else None)
        pdf.kv(labels["id"], _patient_code(record.patient_user_id) if patient else None)
        pdf.kv(labels["hospital"], record.hospital_name)
        pdf.kv(labels["dischargeDate"], record.discharged_on.isoformat() if record.discharged_on else None)

    if "discharge" in wanted:
        pdf.heading(labels["diagnosis"])
        pdf.body(extraction.diagnosis if extraction and extraction.diagnosis else labels["empty"])
        pdf.soft(labels["diagnosisNote"])
        if extraction and extraction.patient_name:
            pdf.kv(labels["name"], extraction.patient_name)
        if record.notes:
            pdf.ln(1)
            pdf.body(record.notes, size=8.5)

    if "medications" in wanted:
        pdf.heading(labels["medicines"])
        if not orders:
            pdf.soft(labels["noMedicines"])
        else:
            columns = [
                (labels["medicine"], 44),
                (labels["dose"], 22),
                (labels["frequency"], 32),
                (labels["timing"], 30),
                (labels["duration"], 26),
                (labels["instructions"], 28),
            ]
            pdf.table_header(columns)
            for index, order in enumerate(orders):
                times = ", ".join(
                    schedule.time_of_day.strftime("%H:%M")
                    for schedule in order.schedules
                    if schedule.is_active
                )
                pdf.table_row(
                    [
                        (f"{order.name} ({_status(lang, order.status)})", 44),
                        (order.dosage_text or "-", 22),
                        (order.frequency_text or "-", 32),
                        (times or "-", 30),
                        (order.duration_text or "-", 26),
                        (order.special_instructions or "-", 28),
                    ],
                    index,
                )

    if "followups" in wanted:
        pdf.heading(labels["followups"])
        if not followups:
            pdf.soft(labels["noFollowups"])
        else:
            for index, appointment in enumerate(followups):
                when = appointment.scheduled_date.isoformat()
                if appointment.scheduled_time:
                    when += f" {appointment.scheduled_time.strftime('%H:%M')}"
                detail = " · ".join(
                    filter(
                        None,
                        [
                            appointment.hospital_name,
                            appointment.doctor_name,
                            appointment.purpose,
                            _status(lang, appointment.status),
                        ],
                    )
                )
                pdf.table_row([(when, 40), (detail or "-", 142)], index)

    if "recovery" in wanted:
        pdf.heading(labels["care"])
        if tasks:
            for index, task in enumerate(tasks):
                pdf.table_row(
                    [(task.title, 130), (_status(lang, task.status), 30), (task.task_type, 22)], index
                )
        else:
            pdf.soft(labels["empty"])
        if extraction and extraction.instructions:
            pdf.ln(2)
            for item in extraction.instructions:
                text = item.get("text") if isinstance(item, dict) else str(item)
                if text:
                    pdf.body(f"- {text}", size=8.5)

    if "warnings" in wanted:
        pdf.heading(labels["warnings"])
        entries: list[tuple[str, str]] = []
        for event in warnings:
            entries.append((event.title, _status(lang, event.level)))
        if extraction:
            for sign in extraction.warning_signs or []:
                if isinstance(sign, dict) and sign.get("text"):
                    entries.append((sign["text"], sign.get("level") or ""))
        if entries:
            for title, level in entries:
                pdf.body(f"- {title}" + (f" ({level})" if level else ""), size=8.5)
        else:
            pdf.soft(labels["noWarnings"])
        pdf.notice(labels["emergency"], labels["emergencyBody"])

    if "checklist" in wanted:
        pending = [task for task in tasks if task.status not in ("done", "cancelled")]
        done = [task for task in tasks if task.status == "done"]
        if pending or done:
            pdf.heading(f"{labels['pending']} ({len(pending)})")
            for task in pending:
                pdf.body(f"[ ] {task.title}", size=8.5)
            if done:
                pdf.heading(f"{labels['completed']} ({len(done)})")
                for task in done:
                    pdf.body(f"[x] {task.title}", size=8.5, color=SOFT)

    if "verification" in wanted:
        pdf.heading(labels["legend"])
        pdf.body(f"[H] {labels['legendH']}", size=8)
        pdf.body(f"[P] {labels['legendP']}", size=8)
        pdf.body(f"[A] {labels['legendA']}", size=8)
        pdf.body(f"[C] {labels['legendC']}", size=8)
        pdf.body(f"[?] {labels['legendU']}", size=8)
        extraction_note = (
            f"{labels['source']}: "
            + (
                f"{extraction.extraction_source} ({extraction.model_used or '-'})"
                if extraction
                else labels["empty"]
            )
        )
        pdf.soft(extraction_note)
        if generated_by:
            pdf.soft(f"{labels['generated']}: {generated_by.full_name}")

    output = pdf.output()
    return bytes(output)
