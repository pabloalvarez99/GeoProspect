from __future__ import annotations
import logging
from datetime import datetime
from pathlib import Path
import geopandas as gpd
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable
)
from reportlab.lib.enums import TA_CENTER

logger = logging.getLogger(__name__)

PAGE_W, PAGE_H = A4


def build_executive_report(
    output_path: Path,
    project_name: str,
    targets: gpd.GeoDataFrame,
    stats: dict,
    logo_path: Path | None = None,
) -> Path:
    """Generate executive PDF report with rankings and statistics."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(output_path),
        pagesize=A4,
        rightMargin=2 * cm, leftMargin=2 * cm,
        topMargin=2.5 * cm, bottomMargin=2 * cm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "title", parent=styles["Title"], fontSize=20,
        textColor=colors.HexColor("#1a3a5c"), alignment=TA_CENTER,
    )
    h1_style = ParagraphStyle(
        "h1", parent=styles["Heading1"], fontSize=14,
        textColor=colors.HexColor("#1a3a5c"), spaceAfter=6,
    )
    body_style = ParagraphStyle("body", parent=styles["Normal"], fontSize=10, leading=14)
    small_style = ParagraphStyle("small", parent=styles["Normal"], fontSize=8, textColor=colors.grey)

    story = []

    story.append(Spacer(1, 0.5 * cm))
    story.append(Paragraph("GeoProspect", title_style))
    story.append(Paragraph("Industrial Exploration Intelligence Report", styles["Heading2"]))
    story.append(Spacer(1, 0.3 * cm))
    story.append(HRFlowable(width="100%", thickness=2, color=colors.HexColor("#1a3a5c")))
    story.append(Spacer(1, 0.3 * cm))

    story.append(Paragraph(f"<b>Project:</b> {project_name}", body_style))
    story.append(Paragraph(f"<b>Generated:</b> {datetime.now().strftime('%Y-%m-%d %H:%M UTC')}", body_style))
    story.append(Paragraph("<b>Region:</b> Coquimbo, Chile", body_style))
    story.append(Paragraph("<b>CRS:</b> UTM WGS84 Zone 19S (EPSG:32719)", body_style))
    story.append(Spacer(1, 0.5 * cm))

    story.append(Paragraph("1. Model Statistics", h1_style))
    stat_data = [["Parameter", "Value"]]
    for k, v in stats.items():
        stat_data.append([str(k), f"{v:.4f}" if isinstance(v, float) else str(v)])
    stat_table = Table(stat_data, colWidths=[8 * cm, 8 * cm])
    stat_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3a5c")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0f4f8")]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("ALIGN", (0, 0), (-1, -1), "LEFT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(stat_table)
    story.append(Spacer(1, 0.5 * cm))

    story.append(Paragraph("2. Exploration Target Ranking", h1_style))
    if len(targets) > 0:
        df = targets.drop(columns=["geometry"], errors="ignore")
        col_map = {
            "rank": "Rank", "score_mean": "Score Mean", "score_max": "Score Max",
            "area_ha": "Area (ha)", "x_centroid": "X (m)", "y_centroid": "Y (m)",
        }
        display_cols = [c for c in col_map if c in df.columns]
        headers = [col_map[c] for c in display_cols]
        table_data = [headers]
        for _, row in df.head(10).iterrows():
            row_vals = []
            for c in display_cols:
                v = row[c]
                row_vals.append(f"{v:.2f}" if isinstance(v, float) else str(v))
            table_data.append(row_vals)
        col_width = 16 * cm / len(display_cols)
        rank_table = Table(table_data, colWidths=[col_width] * len(display_cols))
        rank_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2e7d32")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#e8f5e9")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
            ("ALIGN", (1, 0), (-1, -1), "CENTER"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(rank_table)
    story.append(Spacer(1, 0.5 * cm))

    story.append(Paragraph("3. Technical Interpretation", h1_style))
    if len(targets) > 0:
        top = targets.iloc[0]
        interp = (
            f"The model identified <b>{len(targets)} exploration targets</b> above the prospectivity threshold. "
            f"The highest-ranked target (Target #1) exhibits a mean prospectivity score of "
            f"<b>{top['score_mean']:.3f}</b> covering approximately <b>{top['area_ha']:.1f} ha</b>, "
            f"centred at coordinates X={top['x_centroid']:.0f} m, Y={top['y_centroid']:.0f} m (UTM 19S). "
            f"High scores reflect elevated iron oxide alteration, clay mineral anomalies, and structural "
            f"density consistent with hydrothermal or porphyry-type mineralisation indicators. "
            f"Zones with NDVI above threshold were automatically excluded to remove vegetation cover bias."
        )
        story.append(Paragraph(interp, body_style))
    story.append(Spacer(1, 0.3 * cm))

    story.append(Paragraph("4. Recommendation", h1_style))
    if len(targets) >= 1:
        top_targets = targets.head(3)
        rec_lines = ["Priority targets recommended for follow-up field verification:"]
        for _, t in top_targets.iterrows():
            rec_lines.append(
                f"• <b>Target #{int(t['rank'])}</b>: Score={t['score_mean']:.3f}, "
                f"Area={t['area_ha']:.1f} ha — X={t['x_centroid']:.0f}, Y={t['y_centroid']:.0f}"
            )
        rec_lines.append("")
        rec_lines.append(
            "Recommended next steps: (1) Ground-truth spectral anomalies with field mapping. "
            "(2) Collect rock chip samples at centroid locations. "
            "(3) Consider IP survey over top-ranked targets."
        )
        for line in rec_lines:
            story.append(Paragraph(line, body_style))

    story.append(Spacer(1, 1 * cm))
    story.append(HRFlowable(width="100%", thickness=1, color=colors.grey))
    story.append(Paragraph("Generated by GeoProspect v0.1.0 — Confidential", small_style))

    doc.build(story)
    logger.info(f"PDF report saved to {output_path}")
    return output_path
