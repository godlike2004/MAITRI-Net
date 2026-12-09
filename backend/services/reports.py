"""Session summaries and CSV/PDF export."""
import csv
import io
import json
import time
from datetime import datetime

import numpy as np

from backend.config import PAPER_METRICS, REPORTS_DIR, settings
from backend.alerts import policy


def _fmt(ts):
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def summary(db, session_id=None, th=None):
    rows = db.readings(session_id)
    alerts = [a for a in db.alerts(500) if session_id is None or a["session_id"] == session_id]
    out = dict(session_id=session_id, samples=len(rows), alerts=len(alerts),
               critical_alerts=sum(1 for a in alerts if a["level"] == 2))
    if not rows:
        return out
    epi = np.array([r["epi"] for r in rows if r["epi"] is not None])
    hr = np.array([r["hr"] for r in rows if r["hr"] is not None])
    hrv = np.array([r["hrv"] for r in rows if r["hrv"] is not None])
    states = [policy.classify(e, th or settings.thresholds) for e in epi]
    emo = {}
    for r in rows:
        if r["emotion"]:
            emo[r["emotion"]] = emo.get(r["emotion"], 0) + 1
    total_emo = sum(emo.values()) or 1
    out.update(
        start=_fmt(rows[0]["ts"]), end=_fmt(rows[-1]["ts"]), duration_s=round(rows[-1]["ts"] - rows[0]["ts"], 1),
        epi_mean=round(float(epi.mean()), 3), epi_min=round(float(epi.min()), 3), epi_max=round(float(epi.max()), 3),
        time_in_state={s: round(states.count(s) / len(states), 3) for s in (policy.RELAXED, policy.MODERATE, policy.STRESS)},
        hr_mean=round(float(hr.mean()), 1) if len(hr) else None,
        hrv_mean=round(float(hrv.mean()), 1) if len(hrv) else None,
        emotion_distribution={k: round(v / total_emo, 3) for k, v in sorted(emo.items(), key=lambda kv: -kv[1])},
        sources={k: sorted({r[k] for r in rows if r[k]}) for k in ("face_src", "audio_src", "physio_src")},
    )
    return out


def history(db, session_id=None, limit=600):
    rows = db.readings(session_id, limit)
    return [dict(ts=r["ts"], epi=r["epi"], hr=r["hr"], hrv=r["hrv"], stress=r["stress"], emotion=r["emotion"],
                 face_src=r["face_src"], audio_src=r["audio_src"], physio_src=r["physio_src"]) for r in rows]


def csv_bytes(db, session_id=None):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["timestamp", "epi", "emotion", "emotion_confidence", "vocal_stress", "hr_bpm", "hrv_rmssd_ms",
                "face_source", "audio_source", "physio_source"])
    for r in db.readings(session_id, 100000):
        w.writerow([_fmt(r["ts"]), r["epi"], r["emotion"], r["emotion_conf"], r["stress"], r["hr"], r["hrv"],
                    r["face_src"], r["audio_src"], r["physio_src"]])
    buf.write("\n# Alerts\n")
    w.writerow(["timestamp", "level", "title", "epi", "acknowledged"])
    for a in db.alerts(1000):
        if session_id is None or a["session_id"] == session_id:
            w.writerow([_fmt(a["ts"]), a["level"], a["title"], a["epi"], a["acknowledged"]])
    return buf.getvalue().encode("utf-8")


def pdf_bytes(db, session_id=None, label=""):
    from reportlab.graphics.charts.lineplots import LinePlot
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    s = summary(db, session_id)
    st = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=16 * mm, title="MAITRI session report")
    el = [Paragraph("MAITRI - Session Report", st["Title"]),
          Paragraph(f"Crew member: {label or 'n/a'} &nbsp;|&nbsp; Generated: {_fmt(time.time())}", st["Normal"]),
          Paragraph("<i>Prototype estimates for academic demonstration. Not a medical or clinical assessment.</i>",
                    st["Normal"]), Spacer(1, 8)]
    if s["samples"] == 0:
        el.append(Paragraph("No readings recorded yet.", st["Normal"]))
    else:
        rows = [["Samples", s["samples"]], ["Period", f'{s["start"]} to {s["end"]}'],
                ["EPI mean / min / max", f'{s["epi_mean"]} / {s["epi_min"]} / {s["epi_max"]}'],
                ["Mean HR (estimated)", s["hr_mean"] or "n/a"], ["Mean HRV RMSSD (ms)", s["hrv_mean"] or "n/a"],
                ["Alerts (critical)", f'{s["alerts"]} ({s["critical_alerts"]})'],
                ["Data sources", json.dumps(s["sources"])]]
        for k, v in s["time_in_state"].items():
            rows.append([f"Time in {policy.LABELS[k]}", f"{v*100:.0f}%"])
        t = Table(rows, colWidths=[60 * mm, 110 * mm])
        t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
                               ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke)]))
        el += [t, Spacer(1, 10), Paragraph("EPI over time", st["Heading3"])]
        h = [r for r in db.readings(session_id, 600) if r["epi"] is not None]
        if len(h) > 1:
            d = Drawing(170 * mm, 55 * mm)
            lp = LinePlot()
            lp.x, lp.y, lp.width, lp.height = 25, 15, 400, 110
            t0 = h[0]["ts"]
            lp.data = [[(r["ts"] - t0, r["epi"]) for r in h]]
            lp.yValueAxis.valueMin, lp.yValueAxis.valueMax = 0, 1
            lp.lines[0].strokeColor = colors.HexColor("#0891b2")
            d.add(lp)
            el.append(d)
        el += [Spacer(1, 6), Paragraph("Emotion distribution", st["Heading3"]),
               Paragraph(", ".join(f"{k}: {v*100:.0f}%" for k, v in s["emotion_distribution"].items()) or "n/a",
                         st["Normal"])]
    el += [Spacer(1, 8), Paragraph("Alert history", st["Heading3"])]
    al = [a for a in db.alerts(50) if session_id is None or a["session_id"] == session_id]
    if al:
        tbl = Table([["Time", "Level", "Title", "Ack"]] + [[_fmt(a["ts"]), a["level"], a["title"][:50],
                                                          "yes" if a["acknowledged"] else "no"] for a in al],
                    colWidths=[40 * mm, 15 * mm, 100 * mm, 15 * mm])
        tbl.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.3, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
        el.append(tbl)
    else:
        el.append(Paragraph("No alerts.", st["Normal"]))
    el += [Spacer(1, 8), Paragraph("Research Paper Reference Results (NOT results of this prototype)", st["Heading3"]),
           Paragraph("; ".join(f'{m["name"]}: {m["value"]}' for m in PAPER_METRICS), st["Normal"])]
    doc.build(el)
    return buf.getvalue()


def prototype_metrics():
    """Reads real evaluation outputs written by training/evaluate.py. Never fabricated."""
    d = REPORTS_DIR / "evaluation"
    out = []
    for f in sorted(d.glob("*.json")):
        try:
            out.append(json.loads(f.read_text()))
        except Exception:
            continue
    return out
