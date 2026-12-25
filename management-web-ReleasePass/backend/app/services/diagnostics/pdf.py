"""Render the saved, redacted report; never call the model during download."""

from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Flowable,
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from app.config import Settings
from app.errors import ApiError, ErrorCode
from app.schemas.diagnostics import CaseView, EvidenceView


def build_pdf(case: CaseView, evidence: list[EvidenceView], settings: Settings) -> bytes:
    candidates = [
        settings.diagnostics_pdf_font,
        Path("C:/Windows/Fonts/times.ttf"),
        Path("/usr/share/fonts/truetype/liberation2/LiberationSerif-Regular.ttf"),
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    font = next((p for p in candidates if p and p.is_file()), None)
    if font is None:
        raise ApiError(503, ErrorCode.BACKEND_UNAVAILABLE, "Configure DIAGNOSTICS_PDF_FONT.")
    font_name = "DiagnosticUnicode-" + font.stem
    if font_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font_name, str(font)))
    output = BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=(210 * mm, 297 * mm),
        rightMargin=19 * mm,
        leftMargin=19 * mm,
        topMargin=19 * mm,
        bottomMargin=19 * mm,
        title="ReleasePass - Báo cáo tổng hợp sự cố",
        author="ReleasePass",
    )
    styles = getSampleStyleSheet()
    normal = ParagraphStyle(
        "DiagnosticBody",
        parent=styles["Normal"],
        fontName=font_name,
        fontSize=13,
        leading=19.5,
        spaceAfter=7,
        wordWrap="CJK",
    )
    title = ParagraphStyle(
        "DiagnosticTitle",
        parent=normal,
        fontSize=22,
        leading=29,
        textColor=colors.HexColor("#0F766E"),
        spaceAfter=14,
    )
    heading = ParagraphStyle(
        "DiagnosticHeading",
        parent=normal,
        fontSize=16,
        leading=23,
        spaceBefore=12,
        spaceAfter=8,
        textColor=colors.HexColor("#10182B"),
        keepWithNext=True,
    )
    small = ParagraphStyle("DiagnosticSmall", parent=normal, fontSize=12, leading=17)

    def p(value: object, style: ParagraphStyle = normal) -> Paragraph:
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), style)

    labels = {
        "COMPLETED": "Đã tổng hợp",
        "PARTIAL": "Thiếu một phần dữ liệu",
        "FAILED": "Chưa phân tích được",
        "INSUFFICIENT_EVIDENCE": "Chưa đủ bằng chứng",
        "CANCELLED": "Đã hủy",
        "SUCCEEDED": "Cài đặt thành công",
    }
    story: list[Flowable] = [
        p("RELEASEPASS", small),
        p("Báo cáo tổng hợp sự cố", title),
        p(case.context.project_name),
        p(f"Mã điều tra: {case.id}", small),
        p(f"Trạng thái: {labels.get(case.status, case.status)} · Phiên bản: {case.version}", small),
        p(
            datetime.fromtimestamp(case.updated_at, timezone(timedelta(hours=7))).strftime(
                "%d/%m/%Y %H:%M:%S GMT+7"
            ),
            small,
        ),
    ]
    rows = [
        [p("Ứng dụng", small), p(case.context.package_name)],
        [p("Phiên bản", small), p(f"{case.context.version_name} ({case.context.version_code})")],
        [p("Thiết bị", small), p(case.context.device_name)],
        [
            p("Triển khai", small),
            p(labels.get(case.context.deployment_status, case.context.deployment_status)),
        ],
        [p("Mô tả", small), p(case.description)],
    ]
    table = Table(rows, colWidths=[36 * mm, 136 * mm], hAlign="LEFT")
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F4F7FA")),
                ("LEFTPADDING", (0, 0), (-1, -1), 9),
                ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ]
        )
    )
    story.extend([Spacer(1, 10), table])
    # Context changes observed during analysis are already in the saved report.missing.
    # Do not add live device state here: the same report version keeps the same content.
    if case.report:
        story.extend([p("Kết luận tổng hợp", heading), p(case.report.summary)])
        for label, findings in (
            ("Dữ kiện quan sát", case.report.facts),
            ("Nguyên nhân có thể", case.report.hypotheses),
        ):
            story.append(p(label, heading))
            for item in findings:
                story.extend(
                    [p(item.text), p("Bằng chứng: " + ", ".join(item.evidence_ids), small)]
                )
        for label, lines in (
            ("Thông tin còn thiếu", case.report.missing),
            ("Đề xuất xử lý", case.report.recommendations),
        ):
            story.append(p(label, heading))
            story.extend(p("• " + line) for line in lines)
    story.append(p("Kết quả các agent", heading))
    for agent in case.agents:
        role = {
            "APK_ENVIRONMENT": "APK & môi trường",
            "LOG_HISTORY": "Log & lịch sử",
            "REVIEWER": "Tổng hợp",
        }[agent.role]
        state = "Hoàn tất" if agent.status == "COMPLETED" else "Chưa hoàn tất"
        story.append(p(f"{role}: {state} · {agent.rounds} lượt phân tích"))
    story.append(p("Danh mục bằng chứng", heading))
    for source in evidence:
        story.append(
            KeepTogether(
                [
                    p(source.label),
                    p(f"ID: {source.id}", small),
                    p(f"SHA-256: {source.sha256}", small),
                ]
            )
        )
    story.extend(
        [
            Spacer(1, 10),
            p(
                "Báo cáo hỗ trợ điều tra, không thay quyết định của người duyệt. "
                "Đây không phải văn bản đã được thẻ Java Card ký số. "
                "Nội dung log thô và bí mật không được xuất.",
                small,
            ),
        ]
    )

    def footer(canvas, document):  # type: ignore[no-untyped-def]
        canvas.setFont(font_name, 10)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawCentredString(105 * mm, 10 * mm, f"ReleasePass · Trang {document.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return output.getvalue()
