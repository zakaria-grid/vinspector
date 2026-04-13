import io
import json
from pathlib import Path
from datetime import datetime, timedelta

import fitz  # pymupdf
from dotenv import load_dotenv
from fastapi import File, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from mlflow.genai.agent_server import AgentServer, setup_mlflow_git_based_version_tracking
from pathlib import Path

load_dotenv(dotenv_path=Path(__file__).parent.parent / ".env", override=True)

import agent_server.agent  # noqa: E402
from agent_server.agent import ics_store, investigation_reports

agent_server = AgentServer("ResponsesAgent", enable_chat_proxy=True)
app = agent_server.app
setup_mlflow_git_based_version_tracking()

# Static files for mascot and assets
STATIC_DIR = Path(__file__).parent / "static"
STATIC_DIR.mkdir(exist_ok=True)

@app.get("/static/mascot.png")
async def get_mascot():
    """Serve the VINspector mascot image."""
    mascot_path = STATIC_DIR / "mascot.png"
    if mascot_path.exists():
        return FileResponse(mascot_path)
    return JSONResponse(status_code=404, content={"error": "Mascot not found"})

@app.get("/static/up.png")
async def get_up_image():
    """Serve the thumbs up verdict image."""
    up_path = STATIC_DIR / "up.png"
    if up_path.exists():
        return FileResponse(up_path)
    return JSONResponse(status_code=404, content={"error": "Up image not found"})

@app.get("/static/down.png")
async def get_down_image():
    """Serve the thumbs down verdict image."""
    down_path = STATIC_DIR / "down.png"
    if down_path.exists():
        return FileResponse(down_path)
    return JSONResponse(status_code=404, content={"error": "Down image not found"})


# ---------------------------------------------------------------------------
# PDF extraction endpoint
# ---------------------------------------------------------------------------
@app.post("/extract-pdf")
async def extract_pdf(file: UploadFile = File(...)):
    """Receive a PDF file upload and return extracted text."""
    try:
        contents = await file.read()
        pdf_doc = fitz.open(stream=contents, filetype="pdf")
        text_parts = []
        for page_num in range(len(pdf_doc)):
            page = pdf_doc[page_num]
            text_parts.append(page.get_text())
        pdf_doc.close()
        full_text = "\n".join(text_parts).strip()
        if not full_text:
            return JSONResponse(
                status_code=400,
                content={"error": "Could not extract text. The PDF may be image-based."},
            )
        return {"text": full_text, "pages": len(text_parts)}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


# ---------------------------------------------------------------------------
# Image OCR endpoint (driver's licence, insurance card photos)
# ---------------------------------------------------------------------------
@app.post("/extract-image")
async def extract_image(file: UploadFile = File(...)):
    """Extract text from an image using vision AI."""
    import base64
    import os
    from openai import OpenAI
    try:
        contents = await file.read()
        b64 = base64.b64encode(contents).decode("utf-8")
        filename = file.filename or ""
        mime = "image/png" if filename.lower().endswith(".png") else "image/jpeg"
        client = OpenAI(
            base_url=os.environ.get("DATABRICKS_HOST", "").rstrip("/") + "/serving-endpoints",
            api_key=os.environ.get("DATABRICKS_TOKEN", ""),
        )
        resp = client.chat.completions.create(
            model=os.environ.get("AGENT_MODEL", "databricks-gpt-5-4-mini"),
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": "Extract and transcribe every piece of text visible in this image. Include all names, numbers, dates, addresses, and field labels exactly as written. Do not summarize — transcribe everything."},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            }],
            max_tokens=1000,
        )
        return {"text": resp.choices[0].message.content, "filename": filename}
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})


@app.post("/analyze-vehicle-photo")
async def analyze_vehicle_photo(file: UploadFile = File(...)):
    """Analyze vehicle photo for damage, flood indicators, and red flags."""
    import base64
    import os
    from openai import OpenAI
    try:
        contents = await file.read()

        # Check file size - limit to 5MB to avoid token limits
        file_size_mb = len(contents) / (1024 * 1024)
        if file_size_mb > 5:
            return JSONResponse(
                status_code=400,
                content={"error": f"Image too large ({file_size_mb:.1f}MB). Maximum 5MB. Please compress the image."}
            )

        b64 = base64.b64encode(contents).decode("utf-8")
        filename = file.filename or ""

        # Handle multiple image formats including JFIF
        mime = "image/jpeg"  # Default to JPEG (works for JFIF too)
        if filename.lower().endswith(".png"):
            mime = "image/png"

        client = OpenAI(
            base_url=os.environ.get("DATABRICKS_HOST", "").rstrip("/") + "/serving-endpoints",
            api_key=os.environ.get("DATABRICKS_TOKEN", ""),
        )

        prompt = """You are a vehicle damage inspector. Analyze this photo CONCISELY and identify:

1. FLOOD DAMAGE INDICATORS:
   - Water lines or stains on interior/exterior
   - Mud or silt residue in crevices
   - Foggy/cloudy headlights or taillights
   - Rust on unusual areas (under dashboard, trunk)
   - Mold or mildew stains

2. COLLISION DAMAGE:
   - Mismatched paint colors between panels
   - Dents, creases, or body damage
   - Cracked or damaged glass
   - Paint overspray (indicates repaint)
   - Uneven panel gaps

3. NEGLECT INDICATORS:
   - Faded or peeling paint
   - Rust or corrosion
   - Worn or damaged tires
   - Dirty or neglected interior

4. OTHER RED FLAGS:
   - Dashboard warning lights illuminated
   - Obvious mechanical damage
   - Amateur repair work

Be BRIEF and DIRECT. List only the issues you actually see - maximum 5-6 bullet points."""

        resp = client.chat.completions.create(
            model=os.environ.get("AGENT_MODEL", "databricks-gpt-5-4-mini"),
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            }],
            max_tokens=500,  # Reduced from 1500 - we want concise results
        )

        analysis = resp.choices[0].message.content

        return {
            "analysis": analysis,
            "filename": filename,
            "file_size_mb": round(file_size_mb, 2),
            "note": "Vision AI analysis complete. Use this to inform the agent's investigation."
        }
    except Exception as e:
        error_msg = str(e)
        if "context_length_exceeded" in error_msg or "tokens" in error_msg.lower():
            return JSONResponse(
                status_code=400,
                content={"error": "Image too large for processing. Please use a smaller image (under 2MB) or compress it."}
            )
        return JSONResponse(status_code=500, content={"error": error_msg})


# ---------------------------------------------------------------------------
# Calendar export endpoints (ICS, Google Calendar)
# ---------------------------------------------------------------------------
@app.post("/export-ics")
async def export_ics(data: dict):
    """Generate and return an ICS file for calendar import."""
    try:
        events = data.get("events", [])
        
        ics_lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//AutoCare Advisor Pro//EN",
            "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH",
            "X-WR-CALNAME:Vehicle Maintenance",
            "X-WR-TIMEZONE:UTC",
        ]

        for idx, evt in enumerate(events):
            title = evt.get("title", "Maintenance")
            date_str = evt.get("date", datetime.now().strftime("%Y-%m-%d"))
            description = evt.get("description", "")
            duration = evt.get("duration_hours", 1)

            try:
                event_date = datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                continue

            start_dt = event_date.replace(hour=9, minute=0, second=0)
            end_dt = start_dt + timedelta(hours=int(duration) if duration else 1)

            uid = f"autocare-{idx}-{int(datetime.now().timestamp())}"

            ics_lines.extend([
                "BEGIN:VEVENT",
                f"UID:{uid}",
                f"DTSTAMP:{datetime.now().strftime('%Y%m%dT%H%M%SZ')}",
                f"DTSTART:{start_dt.strftime('%Y%m%dT%H%M%S')}",
                f"DTEND:{end_dt.strftime('%Y%m%dT%H%M%S')}",
                f"SUMMARY:{title}",
                f"DESCRIPTION:{description.replace(chr(10), chr(92)+'n').replace(chr(13), '')}",
                "STATUS:TENTATIVE",
                "END:VEVENT",
            ])

        ics_lines.append("END:VCALENDAR")
        ics_content = "\r\n".join(ics_lines) + "\r\n"

        return StreamingResponse(
            iter([ics_content.encode("utf-8")]),
            media_type="text/calendar",
            headers={"Content-Disposition": "attachment; filename=vehicle-maintenance.ics"}
        )
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.get("/download-ics/{ics_id}")
async def download_ics(ics_id: str):
    """Return a previously generated ICS file by its UUID."""
    content = ics_store.get(ics_id)
    if not content:
        return JSONResponse(status_code=404, content={"error": "ICS file not found or expired"})
    return StreamingResponse(
        iter([content.encode("utf-8")]),
        media_type="text/calendar",
        headers={"Content-Disposition": "attachment; filename=inspection-reminder.ics"},
    )


@app.get("/download-investigation-report/{report_id}")
async def download_investigation_report(report_id: str):
    """Return a previously generated investigation report."""
    content = investigation_reports.get(report_id)
    if not content:
        return JSONResponse(status_code=404, content={"error": "Investigation report not found or expired"})

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return StreamingResponse(
        iter([content.encode("utf-8")]),
        media_type="application/json",
        headers={"Content-Disposition": f"attachment; filename=investigation-report_{timestamp}.json"},
    )


@app.post("/export-json-report")
async def export_json_report(data: dict):
    """Export vehicle report as JSON."""
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return StreamingResponse(
            iter([json.dumps(data, indent=2)]),
            media_type="application/json",
            headers={"Content-Disposition": f"attachment; filename=vehicle-report_{timestamp}.json"}
        )
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/export-csv-maintenance")
async def export_csv_maintenance(data: dict):
    """Export maintenance items as CSV."""
    try:
        items = data.get("maintenance_items", [])
        
        csv_lines = ["Item,Interval (Miles),Interval (Months),Next Due (Miles),Urgency,Estimated Cost"]
        
        for item in items:
            row = [
                item.get("maintenance_item", ""),
                item.get("interval_miles", ""),
                item.get("interval_months", ""),
                item.get("next_due_at_miles", ""),
                item.get("urgency", ""),
                item.get("estimated_cost", "$0"),
            ]
            csv_lines.append(",".join(str(v) for v in row))
        
        csv_content = "\n".join(csv_lines)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        return StreamingResponse(
            iter([csv_content]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=maintenance-plan_{timestamp}.csv"}
        )
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": str(e)})


@app.post("/generate-pdf-report")
async def generate_pdf_report(data: dict):
    """Generate a premium PDF report for vehicle maintenance."""
    try:
        from reportlab.lib.pagesizes import letter, A4
        from reportlab.lib import colors
        from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
        from reportlab.lib.units import inch
        from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
        from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
        
        buffer = io.BytesIO()
        
        vehicle_info = data.get("vehicle", {})
        maintenance_items = data.get("maintenance_items", [])
        health_metrics = data.get("health_metrics", {})
        
        doc = SimpleDocTemplate(buffer, pagesize=letter, topMargin=0.75*inch, bottomMargin=0.75*inch)
        styles = getSampleStyleSheet()
        story = []
        
        # Title
        title_style = ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=24,
            textColor=colors.HexColor('#3b82f6'),
            spaceAfter=12,
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        )
        story.append(Paragraph("🚗 AutoCare Advisor Pro", title_style))
        story.append(Paragraph("Vehicle Health & Maintenance Report", styles['Normal']))
        story.append(Spacer(1, 0.3*inch))
        
        # Vehicle info table
        vehicle_data = [
            ["Make", vehicle_info.get("brand", "N/A")],
            ["Year", vehicle_info.get("year", "N/A")],
            ["Mileage", f"{vehicle_info.get('mileage', 0):,} miles"],
            ["Health Score", health_metrics.get("overall_health_score", "N/A")],
            ["Estimated Value", health_metrics.get("estimated_value", "N/A")],
        ]
        
        vehicle_table = Table(vehicle_data, colWidths=[2*inch, 4*inch])
        vehicle_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, -1), colors.HexColor('#3b82f6')),
            ('TEXTCOLOR', (0, 0), (0, -1), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 1, colors.grey),
        ]))
        story.append(vehicle_table)
        story.append(Spacer(1, 0.4*inch))
        
        # Maintenance items table
        story.append(Paragraph("Maintenance Schedule", styles['Heading2']))
        
        maintenance_data = [["Item", "Due At Miles", "Urgency", "Days Until Due"]]
        for item in maintenance_items[:10]:  # Top 10 items
            maintenance_data.append([
                item.get("maintenance_item", ""),
                f"{item.get('next_due_at_miles', 0):,}",
                item.get("urgency", ""),
                item.get("days_until_due", "N/A"),
            ])
        
        maintenance_table = Table(maintenance_data, colWidths=[2.5*inch, 1.5*inch, 1*inch, 1*inch])
        maintenance_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#3b82f6')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
            ('GRID', (0, 0), (-1, -1), 1, colors.lightgrey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f0f0')]),
        ]))
        story.append(maintenance_table)
        story.append(Spacer(1, 0.2*inch))
        
        # Footer
        story.append(Spacer(1, 0.3*inch))
        footer_text = f"Report generated: {datetime.now().strftime('%B %d, %Y at %I:%M %p')}"
        story.append(Paragraph(footer_text, ParagraphStyle('footer', parent=styles['Normal'], fontSize=8, textColor=colors.grey)))
        
        doc.build(story)
        buffer.seek(0)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        return StreamingResponse(
            iter([buffer.getvalue()]),
            media_type="application/pdf",
            headers={"Content-Disposition": f"attachment; filename=vehicle-report_{timestamp}.pdf"}
        )
        
    except ImportError:
        return JSONResponse(
            status_code=400,
            content={"error": "PDF generation requires reportlab. Install with: pip install reportlab"}
        )
    except Exception as e:
        return JSONResponse(status_code=500, content={"error": str(e)})



# ---------------------------------------------------------------------------
# HTML UI — Ultra-Premium Redesign
# ---------------------------------------------------------------------------
HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>VINspector - Vehicle Investigation & Verification</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&display=swap" rel="stylesheet">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<style>
*{margin:0;padding:0;box-sizing:border-box;}
html,body{height:100%;}

body{
  font-family:'Inter',system-ui,sans-serif;
  background:#f8fafc;
  color:#0f172a;
  overflow:hidden;
  position:relative;
}

.app{display:flex;flex-direction:column;height:100vh;position:relative;z-index:1;}

/* ── Header ── */
.header{
  padding:0 32px;height:64px;
  display:flex;align-items:center;justify-content:space-between;
  background:#ffffff;
  border-bottom:1px solid #e2e8f0;
  flex-shrink:0;
}
.logo{display:flex;align-items:center;gap:12px;}
.logo-icon{
  width:40px;height:40px;
  display:flex;align-items:center;justify-content:center;
  flex-shrink:0;
}
.logo-text h1{
  font-size:18px;font-weight:700;letter-spacing:-.4px;
  color:#0f172a;
}
.logo-text p{font-size:11px;color:#64748b;letter-spacing:.3px;text-transform:uppercase;font-weight:500;}
.hactions{display:flex;align-items:center;gap:8px;}
.hbtn{
  padding:8px 16px;
  background:#f1f5f9;border:1px solid #e2e8f0;
  color:#475569;border-radius:6px;
  font-size:12px;font-weight:500;cursor:pointer;font-family:inherit;transition:all .15s;
}
.hbtn:hover{background:#e2e8f0;border-color:#cbd5e1;color:#0f172a;}
.status{display:flex;align-items:center;gap:6px;font-size:12px;color:#64748b;margin-left:8px;}
.sdot{width:6px;height:6px;border-radius:50%;background:#10b981;animation:sdot 2s ease-in-out infinite;}
@keyframes sdot{0%,100%{opacity:1}50%{opacity:.5}}

/* ── Body ── */
.body{display:flex;flex:1;overflow:hidden;}

/* ── Sidebar ── */
.sidebar{
  width:280px;flex-shrink:0;
  background:#ffffff;border-right:1px solid #e2e8f0;
  overflow-y:auto;padding:20px 16px;
  display:flex;flex-direction:column;gap:20px;
}
.sidebar::-webkit-scrollbar{width:4px;}
.sidebar::-webkit-scrollbar-thumb{background:#cbd5e1;border-radius:2px;}

.section{
  background:#ffffff;border:1px solid #f1f5f9;
  border-radius:8px;padding:16px;
}
.sec-title{
  font-size:11px;font-weight:600;color:#475569;
  text-transform:uppercase;letter-spacing:.8px;margin-bottom:12px;
}

/* Flag Counter Badges */
.flag-badges{display:flex;gap:6px;margin-bottom:12px;flex-wrap:wrap;}
.flag-badge{
  display:flex;align-items:center;gap:6px;
  padding:6px 10px;border-radius:8px;
  font-size:11px;font-weight:700;
  border:1px solid;transition:all .2s;
}
.flag-badge-red{background:rgba(239,68,68,.1);border-color:rgba(239,68,68,.3);color:#dc2626;}
.flag-badge-yellow{background:rgba(245,158,11,.1);border-color:rgba(245,158,11,.3);color:#d97706;}
.flag-badge-green{background:rgba(16,185,129,.1);border-color:rgba(16,185,129,.3);color:#059669;}
.flag-num{
  font-size:14px;font-weight:800;
  min-width:20px;text-align:center;
}

/* Tabs */
.itabs{display:flex;gap:6px;margin-bottom:12px;}
.itab{
  flex:1;padding:8px;border:1px solid #e2e8f0;
  background:#f8fafc;color:#64748b;border-radius:6px;
  font-size:12px;font-weight:500;cursor:pointer;font-family:inherit;transition:all .15s;
}
.itab.on{background:#0891b2;border-color:#0891b2;color:#ffffff;}

/* Form fields */
.fg{display:flex;flex-direction:column;gap:6px;margin-bottom:12px;}
.fg label{font-size:11px;font-weight:500;color:#475569;text-transform:uppercase;letter-spacing:.3px;}
.fg input,.fg select,.fg textarea{
  padding:10px 12px;background:#ffffff;
  border:1px solid #e2e8f0;border-radius:6px;
  color:#0f172a;font-size:13px;font-family:inherit;transition:all .15s;
}
.fg textarea{resize:vertical;min-height:70px;}
.fg input:focus,.fg select:focus,.fg textarea:focus{
  outline:none;border-color:#0891b2;
  background:#ffffff;
}
.fg select option{background:#ffffff;}

/* Buttons */
.btn{
  width:100%;padding:12px;border:none;border-radius:6px;
  font-size:13px;font-weight:600;cursor:pointer;font-family:inherit;
  transition:all .15s;display:flex;align-items:center;justify-content:center;gap:6px;
}
.btn-c{
  background:#0891b2;
  color:#ffffff;
}
.btn-c:hover{background:#0e7490;}

/* Drop zone */
.dz{
  border:2px dashed #cbd5e1;border-radius:8px;
  padding:24px 16px;text-align:center;cursor:pointer;
  transition:all .15s;background:#f8fafc;
}
.dz:hover,.dz.over{border-color:#0891b2;background:#ffffff;}
.dz-ico{font-size:32px;margin-bottom:8px;}
.dz-lbl{color:#0f172a;font-weight:600;font-size:13px;}
.dz-sub{color:#64748b;font-size:12px;margin-top:4px;}
.fpills{display:flex;flex-direction:column;gap:6px;margin-top:12px;}
.fpill{
  display:flex;align-items:center;gap:8px;
  padding:8px 12px;background:#f0fdf4;
  border:1px solid #bbf7d0;color:#166534;
  border-radius:6px;font-size:12px;
}
.fpill-rm{background:none;border:none;color:#94a3b8;cursor:pointer;font-size:16px;padding:0;margin-left:auto;line-height:1;}
.fpill-rm:hover{color:#dc2626;}

/* Quick buttons */
.qlist{display:flex;flex-direction:column;gap:8px;}
.qbtn{
  padding:12px;
  background:#ffffff;border:1px solid #e2e8f0;
  border-radius:6px;color:#0f172a;
  font-size:13px;font-weight:500;cursor:pointer;font-family:inherit;
  transition:all .15s;text-align:left;
  display:flex;align-items:center;gap:10px;
}
.qbtn:hover{background:#f8fafc;border-color:#cbd5e1;}
.qi{
  width:32px;height:32px;border-radius:6px;
  display:flex;align-items:center;justify-content:center;
  font-size:14px;flex-shrink:0;
}
.qi-r{background:#fef2f2;color:#dc2626;}
.qi-a{background:#fffbeb;color:#d97706;}
.qi-g{background:#f0fdf4;color:#059669;}
.qi-b{background:#eff6ff;color:#0891b2;}
.qlabel{display:flex;flex-direction:column;gap:2px;}
.qlabel span{font-size:11px;color:#64748b;font-weight:400;}

/* ── Chat ── */
.chat{display:flex;flex-direction:column;flex:1;min-width:0;}

/* Investigation Status Bar */
.status-bar{
  background:#ffffff;
  border-bottom:1px solid #e2e8f0;
  padding:14px 32px;
  display:none;
  align-items:center;
  justify-content:space-between;
  position:sticky;
  top:0;
  z-index:10;
}
.status-bar.active{display:flex;}
.status-bar-title{
  font-size:12px;
  font-weight:600;
  color:#475569;
  text-transform:uppercase;
  letter-spacing:.6px;
}
.status-bar-flags{
  display:flex;
  gap:12px;
}
.status-flag{
  display:flex;
  align-items:center;
  gap:8px;
  padding:8px 14px;
  border-radius:6px;
  font-size:13px;
  font-weight:600;
  border:1px solid;
  transition:all .15s;
}
.status-flag-red{background:#fef2f2;border-color:#fecaca;color:#dc2626;}
.status-flag-yellow{background:#fffbeb;border-color:#fde68a;color:#d97706;}
.status-flag-green{background:#f0fdf4;border-color:#bbf7d0;color:#059669;}
.status-flag-num{
  font-size:16px;
  font-weight:700;
  min-width:20px;
  text-align:center;
}

.msgs{
  flex:1;overflow-y:auto;padding:32px;
  display:flex;flex-direction:column;gap:16px;
}
.msgs::-webkit-scrollbar{width:6px;}
.msgs::-webkit-scrollbar-thumb{background:#cbd5e1;border-radius:3px;}

.welcome{
  align-self:center;
  max-width:1000px;
  padding:48px;
  margin:auto;
  background:#ffffff;
  border:1px solid #e2e8f0;
  border-radius:8px;
  display:flex;
  flex-direction:row;
  align-items:center;
  justify-content:center;
  gap:60px;
}
.welcome-ico{
  flex-shrink:0;
  display:flex;
  align-items:center;
  justify-content:center;
}
.welcome-text{
  flex:1;
  display:flex;
  flex-direction:column;
  justify-content:center;
}
.welcome h2{
  font-size:28px;
  font-weight:700;
  margin-bottom:16px;
  color:#0f172a;
}
.welcome p{
  font-size:15px;
  color:#64748b;
  line-height:1.7;
}

.msg{
  max-width:80%;line-height:1.6;font-size:14px;
  padding:14px 18px;border-radius:8px;
  word-wrap:break-word;white-space:pre-wrap;
  animation:pop .2s ease-out;
}
@keyframes pop{from{opacity:0;transform:translateY(8px);}to{opacity:1;transform:translateY(0);}}

.msg.user{
  align-self:flex-end;
  background:#0891b2;
  color:#ffffff;
}
.msg.bot{
  align-self:flex-start;max-width:90%;
  background:#ffffff;
  border:1px solid #e2e8f0;
  color:#0f172a;
}
.msg.note{
  align-self:center;
  background:#f8fafc;border:1px solid #e2e8f0;
  color:#64748b;font-size:13px;padding:10px 18px;
}
.msg a{color:#0891b2;text-decoration:underline;}

.typing{display:flex;gap:5px;align-items:center;padding:4px 0;}
.td{width:7px;height:7px;border-radius:50%;background:#0891b2;animation:td 1.3s ease-in-out infinite;}
.td:nth-child(2){animation-delay:.17s;}.td:nth-child(3){animation-delay:.34s;}
@keyframes td{0%,80%,100%{transform:scale(.65);opacity:.4;}40%{transform:scale(1);opacity:1;}}

/* ── Footer ── */
.footer{
  padding:20px 32px;
  background:#ffffff;
  border-top:1px solid #e2e8f0;
  display:flex;gap:12px;align-items:center;flex-shrink:0;
}
.cwrap{
  flex:1;display:flex;align-items:center;
  background:#f8fafc;
  border:1px solid #e2e8f0;
  border-radius:8px;padding:0 16px;transition:all .15s;
}
.cwrap:focus-within{border-color:#0891b2;background:#ffffff;}
.ci{
  flex:1;background:transparent;border:none;
  color:#0f172a;font-size:14px;font-family:inherit;
  padding:14px 0;outline:none;
}
.ci::placeholder{color:#94a3b8;}
.sbtn{
  width:48px;height:48px;flex-shrink:0;
  background:#0891b2;
  border:none;border-radius:8px;
  color:#ffffff;font-size:18px;cursor:pointer;
  transition:all .15s;display:flex;align-items:center;justify-content:center;
}
.sbtn:hover:not(:disabled){background:#0e7490;}
.sbtn:disabled{opacity:.4;cursor:not-allowed;}

/* ── Rich message cards (map / ICS / summary) ── */
.map-card{
  margin-top:10px;border-radius:12px;overflow:hidden;
  border:1px solid rgba(226,232,240,.9);
  box-shadow:0 2px 8px rgba(0,0,0,.06);
}
.map-card .leaflet-map-div{display:block;width:100%;height:300px;}
.map-bar{
  padding:8px 12px;background:rgba(240,249,255,.8);
  display:flex;align-items:center;gap:8px;font-size:12px;color:#0369a1;
}
/* ── Dashboard card ── */
.dash{
  margin-top:14px;border-radius:16px;overflow:hidden;
  border:1px solid rgba(226,232,240,.9);
  background:#ffffff;
  font-family:'Inter',sans-serif;
  max-width:100%;
  box-shadow:0 4px 12px rgba(0,0,0,.06);
}
/* Hero banner */
.dash-hero{
  padding:16px 20px;
  background:linear-gradient(120deg,rgba(224,242,254,.6) 0%,rgba(240,253,250,.6) 100%);
  border-bottom:1px solid rgba(226,232,240,.8);
  display:flex;align-items:center;gap:14px;
}
.dash-car-ico{
  width:48px;height:48px;background:linear-gradient(135deg,#0891b2,#0e7490);
  border-radius:12px;display:flex;align-items:center;justify-content:center;
  font-size:24px;flex-shrink:0;box-shadow:0 4px 16px rgba(8,145,178,.25);
}
.dash-vehicle-name{
  font-size:18px;font-weight:800;color:#0f172a;letter-spacing:-.4px;
}
.dash-vehicle-sub{
  font-size:11px;color:#64748b;margin-top:3px;
  display:flex;gap:10px;flex-wrap:wrap;
}
.dash-vehicle-sub span{
  display:flex;align-items:center;gap:4px;
  padding:2px 8px;background:rgba(240,249,255,.8);
  border:1px solid rgba(14,165,233,.2);border-radius:20px;
  color:#475569;font-size:10px;font-weight:600;
}
/* Stats row */
.dash-stats{
  display:grid;grid-template-columns:repeat(3,1fr);
  border-bottom:1px solid rgba(226,232,240,.8);
}
.dash-stat{
  padding:14px 16px;border-right:1px solid rgba(226,232,240,.8);
  display:flex;flex-direction:column;align-items:center;gap:4px;
}
.dash-stat:last-child{border-right:none;}
.dash-stat-val{
  font-size:22px;font-weight:800;letter-spacing:-.5px;
  background:linear-gradient(90deg,#0891b2,#14b8a6);
  -webkit-background-clip:text;-webkit-text-fill-color:transparent;
}
.dash-stat-lbl{font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:.8px;color:#64748b;}
/* Expiry tiles */
.dash-tiles{
  display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));
  gap:10px;padding:14px;
}
.dash-tile{
  background:rgba(249,250,251,.8);border:1px solid rgba(226,232,240,.9);
  border-radius:12px;padding:14px;display:flex;flex-direction:column;gap:8px;
  transition:all .2s;
}
.dash-tile:hover{border-color:rgba(14,165,233,.3);background:#ffffff;}
.dash-tile-top{display:flex;align-items:center;gap:9px;}
.dash-tile-ico{
  width:36px;height:36px;border-radius:9px;
  display:flex;align-items:center;justify-content:center;font-size:17px;flex-shrink:0;
}
.ico-dl{background:rgba(99,102,241,.15);}
.ico-ins{background:rgba(245,158,11,.12);}
.ico-reg{background:rgba(16,185,129,.12);}
.dash-tile-title{font-size:10px;font-weight:700;color:#64748b;text-transform:uppercase;letter-spacing:.6px;}
.dash-tile-name{font-size:12px;font-weight:600;color:#0f172a;margin-top:1px;}
/* Ring */
.dash-ring-wrap{display:flex;align-items:center;gap:10px;}
.dash-ring{flex-shrink:0;transform:rotate(-90deg);}
.dash-ring-track{fill:none;stroke:rgba(226,232,240,.6);stroke-width:4;}
.dash-ring-fill{fill:none;stroke-width:4;stroke-linecap:round;transition:stroke-dashoffset .8s cubic-bezier(.4,0,.2,1);}
.ring-ok .dash-ring-fill{stroke:#10b981;}
.ring-warn .dash-ring-fill{stroke:#f59e0b;}
.ring-danger .dash-ring-fill{stroke:#ef4444;}
.dash-ring-info{display:flex;flex-direction:column;gap:2px;}
.dash-days-num{font-size:20px;font-weight:800;color:#0f172a;line-height:1;}
.dash-days-lbl{font-size:9px;color:#64748b;font-weight:600;text-transform:uppercase;letter-spacing:.4px;}
.dash-exp-date{font-size:10px;color:#475569;margin-top:1px;}
/* Tags */
.dash-tag{
  display:inline-block;padding:2px 9px;border-radius:20px;
  font-size:10px;font-weight:700;letter-spacing:.3px;
}
.tag-ok{background:rgba(16,185,129,.12);color:#059669;border:1px solid rgba(16,185,129,.3);}
.tag-warn{background:rgba(245,158,11,.12);color:#d97706;border:1px solid rgba(245,158,11,.3);}
.tag-danger{background:rgba(239,68,68,.12);color:#dc2626;border:1px solid rgba(239,68,68,.3);}
/* Reminder button */
.dash-remind{
  margin-top:4px;width:100%;padding:7px;
  background:rgba(240,249,255,.8);border:1px solid rgba(14,165,233,.25);
  border-radius:8px;color:#0369a1;font-size:11px;font-weight:700;
  cursor:pointer;font-family:inherit;transition:all .2s;
}
.dash-remind:hover{background:rgba(224,242,254,.9);border-color:rgba(14,165,233,.4);}
/* VIN bar */
.dash-vin{
  padding:8px 14px;border-top:1px solid rgba(226,232,240,.8);
  font-size:10px;color:#475569;font-family:monospace;letter-spacing:.5px;
  background:rgba(249,250,251,.7);
}
.ics-card{
  margin-top:10px;
  padding:14px 16px;
  background:rgba(240,253,250,.8);
  border:1px solid rgba(16,185,129,.3);
  border-radius:12px;
  display:flex;align-items:center;justify-content:space-between;gap:12px;
}
.ics-info{display:flex;align-items:center;gap:10px;}
.ics-ico{font-size:26px;}
.ics-title{font-size:13px;font-weight:700;color:#059669;}
.ics-sub{font-size:11px;color:#64748b;margin-top:2px;}
.ics-btn{
  padding:9px 16px;
  background:linear-gradient(135deg,#059669,#047857);
  border:none;border-radius:8px;
  color:#ffffff;font-size:12px;font-weight:700;
  cursor:pointer;font-family:inherit;white-space:nowrap;
  box-shadow:0 4px 14px rgba(5,150,105,.2);transition:all .25s;text-decoration:none;display:inline-block;
}
.ics-btn:hover{transform:translateY(-2px);box-shadow:0 8px 20px rgba(5,150,105,.3);}

/* Modal */
.modal-overlay{
  position:fixed;inset:0;
  background:rgba(0,0,0,.4);
  backdrop-filter:blur(4px);
  display:flex;align-items:center;justify-content:center;
  z-index:9999;animation:fadeIn .2s ease;
}
@keyframes fadeIn{from{opacity:0}to{opacity:1}}
.modal{
  background:#ffffff;
  border:1px solid #e2e8f0;
  border-radius:12px;
  padding:32px;
  max-width:540px;
  width:90%;
  box-shadow:0 20px 60px rgba(0,0,0,.2);
  animation:slideUp .25s ease;
}
@keyframes slideUp{from{transform:translateY(16px);opacity:0}to{transform:translateY(0);opacity:1}}
.modal-header{
  display:flex;align-items:center;justify-content:space-between;
  margin-bottom:24px;
}
.modal-title{
  font-size:20px;font-weight:700;
  color:#0f172a;
}
.modal-close{
  background:none;border:none;
  font-size:24px;color:#94a3b8;
  cursor:pointer;padding:0;
  width:32px;height:32px;
  display:flex;align-items:center;justify-content:center;
  border-radius:6px;transition:all .15s;
}
.modal-close:hover{background:#f1f5f9;color:#475569;}
.modal-body{margin-bottom:24px;}
.modal-checklist{
  background:#f8fafc;
  border:1px solid #e2e8f0;
  border-radius:8px;
  padding:20px;
  margin:16px 0;
  max-height:240px;
  overflow-y:auto;
}
.modal-checklist h4{
  font-size:13px;
  color:#475569;
  margin-bottom:16px;
  font-weight:600;
  text-transform:uppercase;
  letter-spacing:.4px;
}
.modal-checklist ul{
  list-style:none;
  padding-left:0;
}
.modal-checklist li{
  font-size:13px;
  color:#0f172a;
  padding:8px 0;
  display:flex;
  align-items:center;
}
.modal-checklist li label{
  flex:1;
  margin:0;
  text-transform:none;
  letter-spacing:normal;
  font-weight:normal;
  color:#0f172a;
  cursor:pointer;
}
.modal-actions{
  display:flex;gap:12px;
  justify-content:flex-end;
}
.modal-btn{
  padding:12px 24px;
  border:none;border-radius:6px;
  font-size:14px;font-weight:600;
  cursor:pointer;font-family:inherit;
  transition:all .15s;
}
.modal-btn-primary{
  background:#0891b2;
  color:#ffffff;
}
.modal-btn-primary:hover{
  background:#0e7490;
}
.modal-btn-secondary{
  background:#f1f5f9;
  border:1px solid #e2e8f0;
  color:#475569;
}
.modal-btn-secondary:hover{
  background:#e2e8f0;
}

.hidden{display:none!important;}

@media(max-width:680px){
  .body{flex-direction:column;}
  .sidebar{width:100%;border-right:none;border-bottom:1px solid rgba(6,182,212,.1);max-height:260px;}
  .hactions .hbtn:first-child{display:none;}
}
</style>
</head>
<body>
<div class="app">

  <header class="header">
    <div class="logo">
      <div class="logo-icon">
        <img src="/static/mascot.png" alt="VINspector Detective" style="width:40px;height:40px;object-fit:contain;" onerror="this.style.display='none';this.nextElementSibling.style.display='flex';">
        <svg width="24" height="24" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" style="display:none;">
          <path d="M12 2L3 7V11C3 16.55 6.84 21.74 12 23C17.16 21.74 21 16.55 21 11V7L12 2Z" fill="url(#shield-gradient)" stroke="#ffffff" stroke-width="1.5"/>
          <path d="M9 12L11 14L15 10" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
          <defs>
            <linearGradient id="shield-gradient" x1="3" y1="2" x2="21" y2="23" gradientUnits="userSpaceOnUse">
              <stop offset="0%" stop-color="#0891b2"/>
              <stop offset="100%" stop-color="#0e7490"/>
            </linearGradient>
          </defs>
        </svg>
      </div>
      <div class="logo-text">
        <h1>VINspector</h1>
        <p>Your Auto Detective</p>
      </div>
    </div>
    <div class="hactions">
      <div class="status"><div class="sdot"></div>Investigating</div>
    </div>
  </header>

  <div class="body">

    <aside class="sidebar">

      <div class="section">
        <div class="sec-title">🔍 Start Investigation</div>
        <div class="itabs">
          <button class="itab on" onclick="switchTab('upload',this)">📄 Upload</button>
          <button class="itab" onclick="switchTab('manual',this)">⌨️ Enter VIN</button>
        </div>

        <div id="tab-upload">
          <div class="dz" id="dz"
            onclick="document.getElementById('fi').click()"
            ondrop="onDrop(event)"
            ondragover="event.preventDefault();this.classList.add('over')"
            ondragleave="this.classList.remove('over')">
            <svg width="48" height="48" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" style="opacity:0.4;margin-bottom:12px">
              <path d="M13 2H6C5.46957 2 4.96086 2.21071 4.58579 2.58579C4.21071 2.96086 4 3.46957 4 4V20C4 20.5304 4.21071 21.0391 4.58579 21.4142C4.96086 21.7893 5.46957 22 6 22H18C18.5304 22 19.0391 21.7893 19.4142 21.4142C19.7893 21.0391 20 20.5304 20 20V9L13 2Z" stroke="#0891b2" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
              <path d="M13 2V9H20" stroke="#0891b2" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
            </svg>
            <div class="dz-lbl">Carfax · Pictures · Reports</div>
            <div class="dz-sub">PDF, JPG, PNG</div>
          </div>
          <input type="file" id="fi" accept=".pdf,.txt,.text,.jpg,.jpeg,.png" class="hidden" multiple onchange="onFileSel(event)">
          <div id="fpills-wrap" class="fpills"></div>

          <div class="fg" style="margin-top:12px">
            <label>Vehicle Information (Optional)</label>
            <textarea id="car-info" rows="3" placeholder="e.g., 2020 Honda Civic, 45,000 miles, asking $18,500, seller says 'excellent condition'..." oninput="updateInvestigateButton()"></textarea>
          </div>

          <button class="btn btn-c hidden" id="abtn" style="margin-top:9px" onclick="doUpload()">
            <span>🔍</span> Start Investigation
          </button>
        </div>

        <div id="tab-manual" class="hidden">
          <div class="fg"><label>VIN (17 characters)</label><input id="i-vin" placeholder="1HGBH41JXMN109186" maxlength="17"></div>
          <div class="fg"><label>Asking Price</label><input id="i-price" type="number" placeholder="15000" min="0"></div>
          <div class="fg"><label>Seller Type</label>
            <select id="i-seller">
              <option value="private">Private Seller</option>
              <option value="dealer">Dealer</option>
              <option value="unknown">Unknown</option>
            </select>
          </div>
          <button class="btn btn-c" onclick="doManual()"><span>🔍</span> Investigate Vehicle</button>
        </div>
      </div>

      <div class="section">
        <div class="sec-title">🔎 Common Investigations</div>
        <div class="qlist">
          <button class="qbtn" onclick="send('Check if this vehicle has a salvage or flood title')">
            <span class="qi qi-r">🌊</span>
            <div class="qlabel"><b>Title History</b><span>Salvage / flood check</span></div>
          </button>
          <button class="qbtn" onclick="send('Is the asking price fair for this vehicle?')">
            <span class="qi qi-a">💰</span>
            <div class="qlabel"><b>Price Analysis</b><span>Market comparison</span></div>
          </button>
          <button class="qbtn" onclick="send('What recalls and common problems does this model have?')">
            <span class="qi qi-r">⚠️</span>
            <div class="qlabel"><b>Recalls & Complaints</b><span>Known issues</span></div>
          </button>
          <button class="qbtn" onclick="send('What are the hidden costs I should expect?')">
            <span class="qi qi-g">💸</span>
            <div class="qlabel"><b>Hidden Costs</b><span>Repair estimates</span></div>
          </button>
          <button class="qbtn" onclick="send('Give me a pre-purchase inspection checklist')">
            <span class="qi qi-g">📋</span>
            <div class="qlabel"><b>Inspection Checklist</b><span>What to look for</span></div>
          </button>
          <button class="qbtn" onclick="requestFinalVerdict()">
            <span class="qi qi-b">⚖️</span>
            <div class="qlabel"><b>Final Verdict</b><span>Summary & recommendation</span></div>
          </button>
          <button class="qbtn" onclick="showInspectionScheduler()">
            <span class="qi qi-g">📅</span>
            <div class="qlabel"><b>Let's Make a Deal</b><span>Schedule inspection</span></div>
          </button>
        </div>
      </div>

    </aside>

    <main class="chat">
      <!-- Investigation Status Bar -->
      <div class="status-bar" id="status-bar">
        <div class="status-bar-title">🚨 Investigation Progress</div>
        <div class="status-bar-flags">
          <div class="status-flag status-flag-red">
            <span>🔴</span>
            <span class="status-flag-num" id="status-red-count">0</span>
          </div>
          <div class="status-flag status-flag-yellow">
            <span>🟡</span>
            <span class="status-flag-num" id="status-yellow-count">0</span>
          </div>
          <div class="status-flag status-flag-green">
            <span>✅</span>
            <span class="status-flag-num" id="status-green-count">0</span>
          </div>
        </div>
      </div>

      <div class="msgs" id="msgs">
        <div class="welcome" id="welcome">
          <div class="welcome-ico">
            <img src="/static/mascot.png" alt="VINspector Detective" style="width:350px;height:350px;object-fit:contain;" onerror="this.style.display='none';this.nextElementSibling.style.display='block';">
            <svg width="120" height="120" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" style="display:none;">
              <path d="M12 2L3 7V11C3 16.55 6.84 21.74 12 23C17.16 21.74 21 16.55 21 11V7L12 2Z" fill="url(#welcome-gradient)" stroke="#0891b2" stroke-width="1"/>
              <path d="M9 12L11 14L15 10" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
              <defs>
                <linearGradient id="welcome-gradient" x1="3" y1="2" x2="21" y2="23" gradientUnits="userSpaceOnUse">
                  <stop offset="0%" stop-color="#0891b2"/>
                  <stop offset="100%" stop-color="#0e7490"/>
                </linearGradient>
              </defs>
            </svg>
          </div>
          <div class="welcome-text">
            <h2>VINspector</h2>
            <p>Professional vehicle verification and investigation. We analyze VINs, verify titles, check market prices, search recalls, detect flood damage, and uncover hidden issues before you buy.</p>
            <p style="margin-top:14px;font-size:13px;color:#64748b;">Upload a Carfax report or enter a VIN to begin your investigation.</p>
          </div>
        </div>
      </div>

      <div class="footer">
        <div class="cwrap">
          <input class="ci" id="ci" placeholder="Ask anything about your vehicle…">
        </div>
        <button class="sbtn" id="sbtn" onclick="doChat()">➤</button>
      </div>
    </main>

  </div>
</div>

<script>
let history = [];
let busy    = false;
let selFiles = [];
let lastRaw = null;

// ─ Tab switch ─────────────────────────────────────────────────
function switchTab(name, btn) {
  ['upload','manual'].forEach(t =>
    document.getElementById('tab-'+t).classList.toggle('hidden', t !== name)
  );
  document.querySelectorAll('.itab').forEach(b => b.classList.toggle('on', b === btn));
}

// ─ File select ────────────────────────────────────────────────
function onDrop(e) {
  e.preventDefault();
  document.getElementById('dz').classList.remove('over');
  if (e.dataTransfer.files.length) addFiles(Array.from(e.dataTransfer.files));
}
function onFileSel(e) {
  if (e.target.files.length) addFiles(Array.from(e.target.files));
  e.target.value = '';
}
function addFiles(files) {
  const MAX_PHOTOS = 6;  // Limit to prevent token overflow
  const MAX_SIZE_MB = 5;

  for (const f of files) {
    // Check file size
    const sizeMB = f.size / (1024 * 1024);
    if (sizeMB > MAX_SIZE_MB) {
      addNote(`⚠️ ${f.name} is too large (${sizeMB.toFixed(1)}MB). Maximum ${MAX_SIZE_MB}MB. Please compress.`);
      continue;
    }

    // Check if already added
    if (selFiles.find(s => s.name === f.name && s.size === f.size)) {
      continue;
    }

    // Check total photo count
    if (selFiles.length >= MAX_PHOTOS) {
      addNote(`⚠️ Maximum ${MAX_PHOTOS} files allowed. Remove some files to add more.`);
      break;
    }

    selFiles.push(f);
  }
  renderPills();
}
function removeFile(idx) { selFiles.splice(idx, 1); renderPills(); }
function fileIcon(f) {
  const n = f.name.toLowerCase();
  if (n.endsWith('.pdf')) return '📄';
  if (/\.(jpe?g|png)$/.test(n)) return '🖼️';
  return '📝';
}
function renderPills() {
  const wrap = document.getElementById('fpills-wrap');
  wrap.innerHTML = '';
  selFiles.forEach((f, i) => {
    const d = document.createElement('div');
    d.className = 'fpill';
    d.innerHTML =
      '<span style="font-size:14px;flex-shrink:0">' + fileIcon(f) + '</span>' +
      '<span style="flex:1;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px">' + f.name + '</span>' +
      '<span style="color:#475569;font-size:10px;flex-shrink:0">' + (f.size/1024).toFixed(0) + 'KB</span>' +
      '<button class="fpill-rm" onclick="removeFile(' + i + ')" title="Remove">×</button>';
    wrap.appendChild(d);
  });
  updateInvestigateButton();
}

function updateInvestigateButton() {
  const hasFiles = selFiles.length > 0;
  const hasText = document.getElementById('car-info')?.value.trim().length > 0;
  document.getElementById('abtn').classList.toggle('hidden', !hasFiles && !hasText);
}

// ─ Upload & analyze ───────────────────────────────────────────
async function doUpload() {
  const carInfo = document.getElementById('car-info')?.value.trim();

  // If no files and no text, don't proceed
  if (!selFiles.length && !carInfo) {
    addNote('⚠️ Please upload files or enter vehicle information');
    return;
  }

  if (busy) return;
  setBusy(true);

  // Reset flag counters for new investigation
  resetFlagCounters();

  const sections = [];
  const photoAnalyses = [];

  try {
    // Process uploaded files if any
    for (const f of selFiles) {
      addNote('Analyzing: ' + f.name + '…');
      let txt;
      const isImage = /\.(jpe?g|png)$/i.test(f.name);
      const isPdf   = f.name.toLowerCase().endsWith('.pdf') || f.type === 'application/pdf';

      if (isPdf) {
        const fd = new FormData(); fd.append('file', f);
        const r = await fetch('/extract-pdf', { method:'POST', body:fd });
        if (!r.ok) throw new Error('PDF extraction failed for ' + f.name);
        txt = (await r.json()).text;
        sections.push('=== DOCUMENT: ' + f.name.toUpperCase() + ' ===\n' + txt);
      } else if (isImage) {
        // Determine if this is a vehicle photo or document photo
        const isVehiclePhoto = /\b(car|vehicle|listing|exterior|interior|damage|photo)\b/i.test(f.name) ||
                              selFiles.length > 1; // Multiple images likely vehicle photos

        if (isVehiclePhoto) {
          // Analyze as vehicle photo
          const fd = new FormData(); fd.append('file', f);
          const r = await fetch('/analyze-vehicle-photo', { method:'POST', body:fd });

          if (!r.ok) {
            const errorData = await r.json().catch(() => ({}));
            const errorMsg = errorData.error || 'Photo analysis failed';
            addNote(`❌ ${f.name}: ${errorMsg}`);
            continue;  // Skip this photo but continue with others
          }

          const result = await r.json();

          // Only include the text analysis, NOT the image data
          photoAnalyses.push({
            filename: f.name,
            analysis: result.analysis,
            file_size_mb: result.file_size_mb
          });
          addNote(`✓ Analyzed (${result.file_size_mb}MB): ${f.name}`);
        } else {
          // Extract text (like from driver's license or insurance card)
          const fd = new FormData(); fd.append('file', f);
          const r = await fetch('/extract-image', { method:'POST', body:fd });
          if (!r.ok) throw new Error('Image extraction failed for ' + f.name);
          txt = (await r.json()).text;
          sections.push('=== DOCUMENT IMAGE: ' + f.name.toUpperCase() + ' ===\n' + txt);
        }
      } else {
        txt = await f.text();
        sections.push('=== TEXT FILE: ' + f.name.toUpperCase() + ' ===\n' + txt);
      }
    }

    // Clear uploaded files if any
    const hasFiles = selFiles.length > 0;
    let fileLabel = '';
    if (hasFiles) {
      fileLabel = selFiles.map(f => f.name).join(', ');
      selFiles = [];
      document.getElementById('fpills-wrap').innerHTML = '';
    }

    // Clear vehicle info text
    document.getElementById('car-info').value = '';
    document.getElementById('abtn').classList.add('hidden');

    // Build investigation request
    let investigationPrompt = hasFiles ? 'I uploaded the following for investigation:\n\n' : 'Please investigate this vehicle:\n\n';

    // Add car information if provided
    if (carInfo) {
      investigationPrompt += '🚗 VEHICLE INFORMATION:\n' + carInfo + '\n\n';
    }

    // Add documents
    if (sections.length) {
      investigationPrompt += '📄 DOCUMENTS:\n' + sections.join('\n\n') + '\n\n';
    }

    // Add photo analyses
    if (photoAnalyses.length) {
      investigationPrompt += '📸 VEHICLE PHOTOS ANALYZED:\n';
      photoAnalyses.forEach(pa => {
        investigationPrompt += `Photo: ${pa.filename}\nDamage Analysis:\n${pa.analysis}\n\n`;
      });
      investigationPrompt += 'USE THE analyze_vehicle_photos TOOL with these findings to get a structured damage assessment.\n\n';
    }

    investigationPrompt += `Please conduct a complete investigation:
- Decode VIN and check flood risk
- Check title history (salvage/flood/lemon detection)
- Verify market price if price is mentioned
- Search for recalls and complaints
- Analyze seller credibility if seller info provided
- **IMPORTANT**: If vehicle photos were uploaded, call analyze_vehicle_photos() with the damage analysis findings above
- Deliver final verdict with red flags 🔴, yellow flags 🟡, and green flags ✅
- Provide recommended next steps

Start the investigation now!`;

    await send(
      investigationPrompt,
      fileLabel ? '🔍 Investigating: ' + fileLabel : '🔍 Starting investigation...'
    );
  } catch(err) {
    addMsg('bot', '❌ Could not analyze files: ' + err.message);
    setBusy(false);
  }
}

// ─ Manual submit ──────────────────────────────────────────────
function doManual() {
  const vin = document.getElementById('i-vin').value.trim().toUpperCase();
  const price = document.getElementById('i-price').value.trim();
  const seller = document.getElementById('i-seller').value;

  if (!vin) { addNote('⚠️ Please enter a VIN'); return; }
  if (vin.length !== 17) { addNote('⚠️ VIN must be exactly 17 characters'); return; }

  document.getElementById('i-vin').value = '';
  document.getElementById('i-price').value = '';

  let query = `Investigate vehicle with VIN: ${vin}`;
  if (price) query += `, asking price: $${price}`;
  query += `, seller type: ${seller}`;
  query += `. Run full investigation: title check, price verification, recalls, flood damage detection, and seller credibility analysis. Give me a complete verdict with red flags, yellow flags, and green flags.`;

  send(query);
}

// ─ Chat input ─────────────────────────────────────────────────
function doChat() {
  const el = document.getElementById('ci');
  const v  = el.value.trim();
  if (!v || busy) return;
  el.value = '';
  send(v);
}

// ─ Core send ──────────────────────────────────────────────────
async function send(userMsg, displayMsg) {
  const wb = document.getElementById('welcome');
  if (wb) wb.remove();

  const shown = displayMsg || (userMsg.length > 200 ? userMsg.slice(0,200) + '…' : userMsg);
  addMsg('user', shown);
  history.push({ role:'user', content: userMsg });
  setBusy(true);

  try {
    const res = await fetch('/invocations', {
      method:'POST',
      headers:{ 'Content-Type':'application/json' },
      body: JSON.stringify({ input: history })
    });

    if (!res.ok) {
      let detail = 'HTTP ' + res.status;
      try { const j = await res.json(); detail = j.detail || j.message || j.error || detail; } catch(e){}
      throw new Error(detail);
    }

    const data = await res.json();
    lastRaw = data;

    let text = '';
    if (data.output && Array.isArray(data.output)) {
      for (const item of data.output) {
        if (item.type === 'message' && item.content) {
          for (const part of item.content) {
            if (part.type === 'output_text' || part.type === 'text') text += part.text;
          }
        }
      }
    }
    if (!text) text = '⚠️ The model returned an empty response. Please try again.';
    history.push({ role:'assistant', content: text });
    addMsg('bot', text);

  } catch(err) {
    addMsg('bot',
      '❌ Request failed: ' + err.message + '\n\n' +
      'Check your .env file — you need valid Databricks credentials:\n' +
      '  DATABRICKS_HOST=https://your-workspace.databricks.com\n' +
      '  DATABRICKS_TOKEN=dapi...\n\n' +
      'Or set AGENT_MODEL=<your-model-endpoint> in .env to override the default model.'
    );
  } finally {
    setBusy(false);
  }
}

// ─ Flag Counter ───────────────────────────────────────────────
let flagCounts = {red: 0, yellow: 0, green: 0};

function updateFlagCounter(type, increment = 1) {
  flagCounts[type] += increment;

  // Update status bar counter
  const statusCountEl = document.getElementById('status-' + type + '-count');
  if (statusCountEl) {
    statusCountEl.textContent = flagCounts[type];
    // Animate count update
    statusCountEl.style.transform = 'scale(1.3)';
    setTimeout(() => { statusCountEl.style.transform = 'scale(1)'; }, 200);
  }

  // Show status bar if there are any flags
  const totalFlags = flagCounts.red + flagCounts.yellow + flagCounts.green;
  const statusBar = document.getElementById('status-bar');
  if (statusBar && totalFlags > 0) {
    statusBar.classList.add('active');
  }
}

function resetFlagCounters() {
  flagCounts = {red: 0, yellow: 0, green: 0};
  ['red', 'yellow', 'green'].forEach(type => {
    const statusCountEl = document.getElementById('status-' + type + '-count');
    if (statusCountEl) statusCountEl.textContent = '0';
  });

  // Hide status bar when reset
  const statusBar = document.getElementById('status-bar');
  if (statusBar) {
    statusBar.classList.remove('active');
  }
}

// ─ DOM helpers ────────────────────────────────────────────────
function addMsg(role, content) {
  const box = document.getElementById('msgs');
  const el  = document.createElement('div');
  el.className = 'msg ' + role;

  let mapQuery = null;
  let icsDownloadUrl = null;
  let docSummary = null;
  let reportDownloadUrl = null;
  let priceChartData = null;

  // FLAG_RED, FLAG_YELLOW, FLAG_GREEN parsing
  const redFlags = (content.match(/FLAG_RED:([^\n]+)/g) || []).map(m => m.replace('FLAG_RED:', '').trim());
  const yellowFlags = (content.match(/FLAG_YELLOW:([^\n]+)/g) || []).map(m => m.replace('FLAG_YELLOW:', '').trim());
  const greenFlags = (content.match(/FLAG_GREEN:([^\n]+)/g) || []).map(m => m.replace('FLAG_GREEN:', '').trim());

  // Update counters
  if (redFlags.length) updateFlagCounter('red', redFlags.length);
  if (yellowFlags.length) updateFlagCounter('yellow', yellowFlags.length);
  if (greenFlags.length) updateFlagCounter('green', greenFlags.length);

  // Remove flag tokens from display
  content = content.replace(/FLAG_(RED|YELLOW|GREEN):[^\n]+/g, '');

  // VERDICT token
  content = content.replace(/VERDICT:(\w+)/g, '');

  // MAP_SEARCH:<query>
  content = content.replace(/MAP_SEARCH:([^\n]+)/g, (_, q) => { mapQuery = q.trim(); return ''; });
  // Also auto-detect google.com/maps/search/ links
  if (!mapQuery) {
    const mm = content.match(/google\.com\/maps\/search\/([^\s"<>)]+)/);
    if (mm) mapQuery = decodeURIComponent(mm[1].replace(/\+/g,' ').split('?')[0]);
  }
  // ICS_DOWNLOAD:/download-ics/UUID
  content = content.replace(/ICS_DOWNLOAD:(\/download-ics\/[a-f0-9\-]+)/gi, (_, p) => { icsDownloadUrl = p; return ''; });
  // REPORT_DOWNLOAD:/download-investigation-report/UUID
  content = content.replace(/REPORT_DOWNLOAD:(\/download-investigation-report\/[a-f0-9\-]+)/gi, (_, p) => { reportDownloadUrl = p; return ''; });
  // DOC_SUMMARY:{...}
  content = content.replace(/DOC_SUMMARY:(\{[^\n]+\})/g, (_, json) => {
    try { docSummary = JSON.parse(json); } catch(e) {}
    return '';
  });
  // PRICE_CHART:{...}
  content = content.replace(/PRICE_CHART:\s*(\{[^}]+\})/g, (_, json) => {
    try { priceChartData = JSON.parse(json); } catch(e) { console.error('Price chart parse error:', e); }
    return '';
  });

  // Detect final verdict and determine thumbs up/down
  let verdictImage = null;
  const contentUpper = content.toUpperCase();
  const hasVerdict = contentUpper.includes('DECISION:') || contentUpper.includes('VERDICT:') || contentUpper.includes('FLAGS:');

  if (hasVerdict) {
    // Check for negative verdict FIRST (walk away, avoid, do not buy, caution)
    if (contentUpper.includes('WALK AWAY') ||
        contentUpper.includes('DO NOT BUY') ||
        contentUpper.includes('AVOID') ||
        contentUpper.includes('DO NOT PROCEED') ||
        contentUpper.includes('CAUTION')) {
      verdictImage = 'down';
    }
    // Check for positive verdict (proceed, good buy, recommend)
    else if (contentUpper.includes('PROCEED') ||
             contentUpper.includes('GOOD BUY') ||
             contentUpper.includes('RECOMMEND')) {
      verdictImage = 'up';
    }
  }

  // Verdict image (thumbs up/down) - show BEFORE text
  if (verdictImage) {
    const verdictCard = document.createElement('div');
    verdictCard.style.cssText = 'margin-bottom:16px;text-align:center;padding:24px;background:#ffffff;border:1px solid #e2e8f0;border-radius:12px;';
    verdictCard.innerHTML = `<img src="/static/${verdictImage}.png" alt="Verdict" style="max-width:200px;height:auto;object-fit:contain;">`;
    box.appendChild(verdictCard);
  }

  el.innerHTML = content.trim()
    .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/(https?:\/\/[^\s<>"]+)/g, (u)=>`<a href="${u}" target="_blank" rel="noreferrer">${u}</a>`);
  box.appendChild(el);

  // Interactive OpenStreetMap via Leaflet
  if (mapQuery) renderLeafletMap(mapQuery, box);

  // ICS download card
  if (icsDownloadUrl) {
    const card = document.createElement('div');
    card.className = 'ics-card';
    card.innerHTML =
      `<div class="ics-info"><div class="ics-ico">📅</div>` +
      `<div><div class="ics-title">Calendar Reminder Ready</div>` +
      `<div class="ics-sub">Import inspection appointment into your calendar</div></div></div>` +
      `<a class="ics-btn" href="${icsDownloadUrl}" download="inspection-reminder.ics">⬇ Download .ics</a>`;
    box.appendChild(card);
  }

  // Investigation report download card
  if (reportDownloadUrl) {
    const card = document.createElement('div');
    card.className = 'ics-card';
    card.style.background = 'rgba(220,38,38,.07)';
    card.style.borderColor = 'rgba(220,38,38,.22)';
    card.innerHTML =
      `<div class="ics-info"><div class="ics-ico">📄</div>` +
      `<div><div class="ics-title" style="color:#fca5a5">Investigation Report Ready</div>` +
      `<div class="ics-sub">Complete findings with red flags and recommendations</div></div></div>` +
      `<a class="ics-btn" style="background:linear-gradient(135deg,#dc2626,#991b1b)" href="${reportDownloadUrl}" download="investigation-report.json">⬇ Download Report</a>`;
    box.appendChild(card);
  }

  // Document summary card
  if (docSummary) renderDocSummary(docSummary, box);

  // Price chart
  if (priceChartData) renderPriceChart(priceChartData, box);

  box.scrollTop = box.scrollHeight;
}

// ─ Leaflet map ─────────────────────────────────────────────────
async function renderLeafletMap(query, box) {
  const card = document.createElement('div');
  card.className = 'map-card';
  const bar = document.createElement('div');
  bar.className = 'map-bar';
  bar.textContent = '🗺️ Searching map for: ' + query;
  const mapDiv = document.createElement('div');
  mapDiv.className = 'leaflet-map-div';
  mapDiv.style.height = '300px';
  card.appendChild(bar);
  card.appendChild(mapDiv);
  box.appendChild(card);
  box.scrollTop = box.scrollHeight;
  try {
    const r = await fetch('https://nominatim.openstreetmap.org/search?q=' + encodeURIComponent(query) + '&format=json&limit=8&addressdetails=0');
    const results = await r.json();
    if (!results.length) { bar.textContent = '🗺️ No map results for: ' + query; return; }
    const lat = parseFloat(results[0].lat), lon = parseFloat(results[0].lon);
    const map = L.map(mapDiv, {scrollWheelZoom: false}).setView([lat, lon], 13);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      attribution: '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
      maxZoom: 19
    }).addTo(map);
    results.forEach(res => {
      const label = res.display_name.split(',').slice(0,2).join(',');
      L.marker([parseFloat(res.lat), parseFloat(res.lon)])
        .bindPopup('<b>' + label + '</b>').addTo(map);
    });
    bar.textContent = '🗺️ ' + results.length + ' results — ' + query;
    setTimeout(() => map.invalidateSize(), 100);
  } catch(e) { bar.textContent = '🗺️ Map unavailable: ' + e.message; }
}

// ─ Document summary card ───────────────────────────────────────
function renderDocSummary(s, box) {
  const today = new Date();

  // ── helpers ──
  function daysUntil(expStr) {
    if (!expStr) return null;
    return Math.round((new Date(expStr) - today) / 86400000);
  }
  function urgencyCls(days) {
    if (days === null) return 'ring-warn';
    if (days < 0)  return 'ring-danger';
    if (days < 90) return 'ring-danger';
    if (days < 180) return 'ring-warn';
    return 'ring-ok';
  }
  function tagCls(days) {
    if (days === null) return 'tag-warn';
    if (days < 0)   return 'tag-danger';
    if (days < 90)  return 'tag-danger';
    if (days < 180) return 'tag-warn';
    return 'tag-ok';
  }
  function tagLabel(days) {
    if (days === null) return 'Unknown';
    if (days < 0)  return 'EXPIRED';
    if (days === 0) return 'Today!';
    return days + ' days left';
  }
  function fmtDate(d) {
    if (!d) return '—';
    return new Date(d).toLocaleDateString('en-US',{month:'short',day:'numeric',year:'numeric'});
  }
  // Ring: percent 0-100 of 365-day window
  function ringPct(days) {
    if (days === null || days <= 0) return 0;
    return Math.min(100, Math.round((days / 365) * 100));
  }
  const R = 22, CIRC = 2 * Math.PI * R;
  function ringHtml(days, cls) {
    const pct  = ringPct(days);
    const dash = CIRC * (pct / 100);
    const gap  = CIRC - dash;
    return `<svg class="dash-ring ${cls}" width="54" height="54" viewBox="0 0 54 54">
      <circle class="dash-ring-track" cx="27" cy="27" r="${R}"/>
      <circle class="dash-ring-fill" cx="27" cy="27" r="${R}"
        stroke-dasharray="${dash.toFixed(2)} ${gap.toFixed(2)}"
        stroke-dashoffset="0"/>
    </svg>`;
  }
  function makeIcs(title, dateStr) {
    if (!dateStr) return null;
    const exp = new Date(dateStr);
    const remind = new Date(exp); remind.setDate(remind.getDate() - 30);
    const fmt = d => d.toISOString().replace(/[-:]/g,'').split('.')[0] + 'Z';
    return 'BEGIN:VCALENDAR\r\nVERSION:2.0\r\nBEGIN:VEVENT\r\n'
      + 'DTSTART:' + fmt(remind) + '\r\n'
      + 'DTEND:' + fmt(new Date(remind.getTime() + 3600000)) + '\r\n'
      + 'SUMMARY:REMINDER \u2014 ' + title + ' expires soon\r\n'
      + 'DESCRIPTION:' + title + ' expires on ' + exp.toDateString() + '. 30-day advance reminder.\r\n'
      + 'BEGIN:VALARM\r\nTRIGGER:-PT0M\r\nACTION:DISPLAY\r\nDESCRIPTION:' + title + ' expires soon\r\nEND:VALARM\r\n'
      + 'END:VEVENT\r\nEND:VCALENDAR';
  }
  function downloadIcs(title, dateStr, btnId) {
    const ics = makeIcs(title, dateStr);
    if (!ics) return;
    setTimeout(() => {
      const btn = document.getElementById(btnId);
      if (btn) btn.onclick = () => {
        const blob = new Blob([ics], {type:'text/calendar'});
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = title.replace(/\s+/g,'-').toLowerCase() + '-reminder.ics';
        a.click();
      };
    }, 0);
  }

  const v   = s.vehicle       || {};
  const dl  = s.driver_license || {};
  const ins = s.insurance      || {};
  const reg = s.registration   || {};

  const dlDays  = daysUntil(dl.expiry);
  const insDays = daysUntil(ins.expiry);
  const regDays = daysUntil(reg.expiry);

  // ── Vehicle name ──
  const vName = [v.year, v.make, v.model].filter(Boolean).join(' ') || 'Your Vehicle';

  // ── Hero ──
  const heroHtml = `
  <div class="dash-hero">
    <div class="dash-car-ico">&#128663;</div>
    <div>
      <div class="dash-vehicle-name">${vName}</div>
      <div class="dash-vehicle-sub">
        ${v.mileage ? `<span>&#128205; ${parseInt(v.mileage).toLocaleString()} mi</span>` : ''}
        ${v.vin     ? `<span>VIN: ${v.vin}</span>` : ''}
        ${reg.plate ? `<span>&#127995; ${reg.plate}</span>` : ''}
        ${reg.state ? `<span>${reg.state}</span>` : ''}
      </div>
    </div>
  </div>`;

  // ── Stats row ──
  const minDays = [dlDays, insDays, regDays].filter(d => d !== null);
  const nextExp = minDays.length ? Math.min(...minDays) : null;
  const statsHtml = `
  <div class="dash-stats">
    <div class="dash-stat">
      <div class="dash-stat-val">${nextExp !== null ? (nextExp < 0 ? '!' : nextExp) : '—'}</div>
      <div class="dash-stat-lbl">Days to next expiry</div>
    </div>
    <div class="dash-stat">
      <div class="dash-stat-val">${[dlDays,insDays,regDays].filter(d=>d!==null&&d<90).length}</div>
      <div class="dash-stat-lbl">Urgent alerts</div>
    </div>
    <div class="dash-stat">
      <div class="dash-stat-val">${v.mileage ? Math.round(parseInt(v.mileage)/1000)+'k' : '—'}</div>
      <div class="dash-stat-lbl">Miles on odometer</div>
    </div>
  </div>`;

  // ── Tile builder ──
  function tile(icoClass, ico, title, name, sub, days, expiry) {
    if (name === null && expiry === null) return '';
    const cls  = urgencyCls(days);
    const tCls = tagCls(days);
    const lbl  = tagLabel(days);
    const btnId = 'remind-' + Math.random().toString(36).slice(2);
    downloadIcs(title, expiry, btnId);
    return `
    <div class="dash-tile">
      <div class="dash-tile-top">
        <div class="dash-tile-ico ${icoClass}">${ico}</div>
        <div>
          <div class="dash-tile-title">${title}</div>
          ${name ? `<div class="dash-tile-name">${name}</div>` : ''}
          ${sub  ? `<div style="font-size:10px;color:#475569;margin-top:1px">${sub}</div>` : ''}
        </div>
      </div>
      <div class="dash-ring-wrap">
        ${ringHtml(days, cls)}
        <div class="dash-ring-info">
          <div class="dash-days-num">${days !== null ? (days < 0 ? '!' : days) : '—'}</div>
          <div class="dash-days-lbl">${days !== null && days >= 0 ? 'days left' : (days === null ? 'unknown' : 'expired')}</div>
          ${expiry ? `<div class="dash-exp-date">Exp. ${fmtDate(expiry)}</div>` : ''}
        </div>
      </div>
      <div><span class="dash-tag ${tCls}">${lbl}</span></div>
      ${expiry ? `<button class="dash-remind" id="${btnId}">&#9200; Set 30-day Reminder</button>` : ''}
    </div>`;
  }

  const tilesHtml = [
    tile('ico-dl',  '&#129514;', "Driver's License",
      dl.name  || null,
      [dl.state, dl.number ? '#' + dl.number : null].filter(Boolean).join(' · ') || null,
      dlDays, dl.expiry),
    tile('ico-ins', '&#128221;', 'Insurance',
      ins.company || null,
      ins.coverage || null,
      insDays, ins.expiry),
    tile('ico-reg', '&#128663;', 'Registration',
      reg.plate ? 'Plate: ' + reg.plate : null,
      reg.state  || null,
      regDays, reg.expiry),
  ].filter(Boolean).join('');

  if (!tilesHtml && !v.make && !v.year) return;

  const vinBar = v.vin ? `<div class="dash-vin">VIN: ${v.vin}</div>` : '';

  const card = document.createElement('div');
  card.className = 'dash';
  card.innerHTML = heroHtml + statsHtml +
    `<div class="dash-tiles">${tilesHtml}</div>` + vinBar;
  box.appendChild(card);

  // Animate rings after paint
  requestAnimationFrame(() => {
    card.querySelectorAll('.dash-ring-fill').forEach(el => {
      const cur = el.getAttribute('stroke-dasharray');
      el.style.strokeDasharray = '0 ' + CIRC;
      requestAnimationFrame(() => { el.style.strokeDasharray = cur; });
    });
    box.scrollTop = box.scrollHeight;
  });
}

// ─ Price chart ─────────────────────────────────────────────────
function renderPriceChart(data, box) {
  const marketValue = data.market_value || 0;
  const askingPrice = data.asking_price || 0;
  const lowRange = data.low_range || marketValue * 0.9;
  const highRange = data.high_range || marketValue * 1.1;
  const verdict = data.verdict || '';

  // Calculate percentages for bar visualization
  const maxPrice = Math.max(highRange, askingPrice) * 1.1;
  const marketPct = (marketValue / maxPrice) * 100;
  const askingPct = (askingPrice / maxPrice) * 100;
  const lowPct = (lowRange / maxPrice) * 100;
  const highPct = (highRange / maxPrice) * 100;

  // Determine verdict color
  let verdictColor = '#059669'; // green (good deal)
  let verdictBg = '#f0fdf4';
  let verdictBorder = '#bbf7d0';
  if (askingPrice > marketValue * 1.15) {
    verdictColor = '#dc2626'; // red (overpriced)
    verdictBg = '#fef2f2';
    verdictBorder = '#fecaca';
  } else if (askingPrice > marketValue * 1.05) {
    verdictColor = '#d97706'; // yellow (fair)
    verdictBg = '#fffbeb';
    verdictBorder = '#fde68a';
  }

  const card = document.createElement('div');
  card.style.cssText = `
    margin-top:16px;
    background:#ffffff;
    border:1px solid #e2e8f0;
    border-radius:8px;
    padding:20px;
    max-width:500px;
  `;

  card.innerHTML = `
    <div style="font-size:14px;font-weight:600;color:#0f172a;margin-bottom:16px;">💰 Price Analysis</div>

    <div style="margin-bottom:20px;">
      <div style="display:flex;justify-content:space-between;align-items:baseline;margin-bottom:8px;">
        <span style="font-size:12px;color:#64748b;">Asking Price</span>
        <span style="font-size:18px;font-weight:700;color:#0891b2;">$${askingPrice.toLocaleString()}</span>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:baseline;">
        <span style="font-size:12px;color:#64748b;">Market Value</span>
        <span style="font-size:16px;font-weight:600;color:#475569;">$${marketValue.toLocaleString()}</span>
      </div>
    </div>

    <div style="position:relative;height:80px;margin-bottom:20px;">
      <!-- Market range bar -->
      <div style="position:absolute;top:20px;left:${lowPct}%;width:${highPct - lowPct}%;height:12px;background:#e0f2fe;border-radius:6px;"></div>

      <!-- Market value marker -->
      <div style="position:absolute;top:16px;left:${marketPct}%;transform:translateX(-50%);">
        <div style="width:2px;height:20px;background:#0891b2;"></div>
        <div style="margin-top:4px;font-size:11px;color:#64748b;white-space:nowrap;transform:translateX(-50%);">Market</div>
      </div>

      <!-- Asking price marker -->
      <div style="position:absolute;top:0;left:${askingPct}%;transform:translateX(-50%);">
        <div style="width:4px;height:40px;background:${verdictColor};border-radius:2px;"></div>
        <div style="margin-top:4px;font-size:11px;font-weight:600;color:${verdictColor};white-space:nowrap;transform:translateX(-50%);">Asking</div>
      </div>

      <!-- Range labels -->
      <div style="position:absolute;top:48px;left:0;right:0;display:flex;justify-content:space-between;">
        <span style="font-size:11px;color:#94a3b8;">$${lowRange.toLocaleString()}</span>
        <span style="font-size:11px;color:#94a3b8;">$${highRange.toLocaleString()}</span>
      </div>
    </div>

    <div style="padding:12px;background:${verdictBg};border:1px solid ${verdictBorder};border-radius:6px;">
      <div style="font-size:13px;font-weight:600;color:${verdictColor};">${verdict}</div>
      ${askingPrice < marketValue ? `<div style="font-size:12px;color:#64748b;margin-top:4px;">Saves $${(marketValue - askingPrice).toLocaleString()} vs. market</div>` : ''}
      ${askingPrice > marketValue ? `<div style="font-size:12px;color:#64748b;margin-top:4px;">$${(askingPrice - marketValue).toLocaleString()} above market</div>` : ''}
    </div>
  `;

  box.appendChild(card);
  box.scrollTop = box.scrollHeight;
}

function addNote(txt) {
  const box = document.getElementById('msgs');
  const el  = document.createElement('div');
  el.className = 'msg note';
  el.textContent = txt;
  box.appendChild(el);
  box.scrollTop = box.scrollHeight;
}
function setBusy(v) {
  busy = v;
  document.getElementById('sbtn').disabled = v;
  const box = document.getElementById('msgs');
  const ex  = document.getElementById('typing-row');
  if (v && !ex) {
    const el = document.createElement('div');
    el.id = 'typing-row'; el.className = 'msg bot';
    el.innerHTML = '<div class="typing"><div class="td"></div><div class="td"></div><div class="td"></div></div>';
    box.appendChild(el); box.scrollTop = box.scrollHeight;
  } else if (!v && ex) { ex.remove(); }
}

// ─ Enter key ──────────────────────────────────────────────────
document.getElementById('ci').addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); doChat(); }
});

// ─ Export ─────────────────────────────────────────────────────
function exportJSON() {
  if (!lastRaw) { addNote('Generate a report first, then export.'); return; }
  const blob = new Blob([JSON.stringify(lastRaw, null, 2)], {type:'application/json'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'vehicle-report-' + new Date().toISOString().slice(0,10) + '.json';
  a.click();
}
function exportCalHint() {
  addNote('💡 Ask the agent: "Create an ICS calendar file for my maintenance schedule" to get a downloadable .ics file.');
}

// ─ Final Verdict ──────────────────────────────────────
function requestFinalVerdict() {
  const redCount = flagCounts.red || 0;
  const yellowCount = flagCounts.yellow || 0;
  const greenCount = flagCounts.green || 0;

  const prompt = `Based on the investigation so far (${redCount} red flags, ${yellowCount} yellow flags, ${greenCount} green flags), provide a final verdict summary:

1. Overall risk assessment (High/Medium/Low)
2. Key concerns found
3. Should I buy this vehicle? (Yes/No/Maybe with conditions)
4. Final recommendation and reasoning

Be direct and conclusive.`;

  send(prompt);
}

// ─ Inspection Scheduler ──────────────────────────────────────
function showInspectionScheduler() {
  const checklist = [
    'Verify VIN matches all documentation',
    'Test drive - listen for unusual noises',
    'Check all dashboard warning lights',
    'Inspect tires for wear and age',
    'Look for fluid leaks under vehicle',
    'Test all electrical systems (windows, locks, lights)',
    'Check for paint overspray or mismatched panels',
    'Inspect interior for water stains or musty smell',
    'Verify odometer reading matches service records',
    'Check suspension by bouncing each corner',
    'Test brakes - feel for vibration or pulling',
    'Inspect engine bay for rust or corrosion',
    'Verify all recalls have been completed',
    'Check trunk and spare tire area for rust/water damage',
    'Request to see maintenance records'
  ];

  const modal = document.createElement('div');
  modal.className = 'modal-overlay';
  modal.innerHTML = `
    <div class="modal">
      <div class="modal-header">
        <div class="modal-title">📅 Schedule Vehicle Inspection</div>
        <button class="modal-close" onclick="this.closest('.modal-overlay').remove()">&times;</button>
      </div>
      <div class="modal-body">
        <div class="fg">
          <label>Inspection Date & Time</label>
          <input type="datetime-local" id="inspection-datetime">
        </div>
        <div class="fg">
          <label>Location</label>
          <input type="text" id="inspection-location" placeholder="Seller's address or meeting point">
        </div>
        <div class="modal-checklist">
          <h4>Pre-Purchase Inspection Checklist (select items to include)</h4>
          <ul id="inspection-checklist">
            ${checklist.map((item, i) => `
              <li>
                <input type="checkbox" id="check-${i}" style="margin-right:8px;cursor:pointer;">
                <label for="check-${i}" style="cursor:pointer;">${item}</label>
              </li>
            `).join('')}
          </ul>
        </div>
        <p style="font-size:11px;color:#64748b;margin-top:12px;">
          💡 This will create a calendar event with the inspection checklist in the description.
        </p>
      </div>
      <div class="modal-actions">
        <button class="modal-btn modal-btn-secondary" onclick="this.closest('.modal-overlay').remove()">Cancel</button>
        <button class="modal-btn modal-btn-primary" onclick="createInspectionCalendar()">📅 Add to Calendar</button>
      </div>
    </div>
  `;
  document.body.appendChild(modal);

  // Set default datetime to tomorrow at 2 PM
  const tomorrow = new Date();
  tomorrow.setDate(tomorrow.getDate() + 1);
  tomorrow.setHours(14, 0, 0, 0);
  document.getElementById('inspection-datetime').value = tomorrow.toISOString().slice(0, 16);
}

function createInspectionCalendar() {
  const datetime = document.getElementById('inspection-datetime')?.value;
  const location = document.getElementById('inspection-location')?.value || 'TBD';

  if (!datetime) {
    addNote('⚠️ Please select a date and time');
    return;
  }

  // Get only checked items from the checklist
  const allItems = [
    'Verify VIN matches all documentation',
    'Test drive - listen for unusual noises',
    'Check all dashboard warning lights',
    'Inspect tires for wear and age',
    'Look for fluid leaks under vehicle',
    'Test all electrical systems (windows, locks, lights)',
    'Check for paint overspray or mismatched panels',
    'Inspect interior for water stains or musty smell',
    'Verify odometer reading matches service records',
    'Check suspension by bouncing each corner',
    'Test brakes - feel for vibration or pulling',
    'Inspect engine bay for rust or corrosion',
    'Verify all recalls have been completed',
    'Check trunk and spare tire area for rust/water damage',
    'Request to see maintenance records'
  ];

  const checklist = allItems.filter((item, i) =>
    document.getElementById(`check-${i}`)?.checked
  );

  if (checklist.length === 0) {
    addNote('⚠️ Please select at least one checklist item');
    return;
  }

  // Create ICS file content
  const startDate = new Date(datetime);
  const endDate = new Date(startDate.getTime() + 90 * 60000); // 90 minutes later

  function formatICSDate(date) {
    return date.toISOString().replace(/[-:]/g, '').split('.')[0] + 'Z';
  }

  const description = 'PRE-PURCHASE VEHICLE INSPECTION CHECKLIST:\\n\\n' +
    checklist.map((item, i) => `${i + 1}. ${item}`).join('\\n') +
    '\\n\\n⚠️ CRITICAL: Do NOT skip any items. If seller refuses inspection, WALK AWAY.\\n\\n' +
    '📸 Take photos of any issues found.\\n' +
    '📝 Document all concerns for negotiation.\\n\\n' +
    'Generated by VINspector';

  const icsContent = [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//VINspector//Vehicle Inspection//EN',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    'BEGIN:VEVENT',
    `UID:${Date.now()}@prepurchase-agent`,
    `DTSTAMP:${formatICSDate(new Date())}`,
    `DTSTART:${formatICSDate(startDate)}`,
    `DTEND:${formatICSDate(endDate)}`,
    `SUMMARY:Vehicle Inspection`,
    `LOCATION:${location}`,
    `DESCRIPTION:${description}`,
    'STATUS:CONFIRMED',
    'SEQUENCE:0',
    'BEGIN:VALARM',
    'TRIGGER:-PT1H',
    'DESCRIPTION:Vehicle inspection in 1 hour',
    'ACTION:DISPLAY',
    'END:VALARM',
    'END:VEVENT',
    'END:VCALENDAR'
  ].join('\r\n');

  // Download ICS file
  const blob = new Blob([icsContent], { type: 'text/calendar;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'vehicle-inspection-' + startDate.toISOString().slice(0, 10) + '.ics';
  a.click();
  URL.revokeObjectURL(url);

  // Create Google Calendar link
  const googleCalDescription = 'PRE-PURCHASE VEHICLE INSPECTION CHECKLIST:\n\n' +
    checklist.map((item, i) => `${i + 1}. ${item}`).join('\n') +
    '\n\n⚠️ CRITICAL: Do NOT skip any items. If seller refuses inspection, WALK AWAY.\n\n' +
    '📸 Take photos of any issues found.\n' +
    '📝 Document all concerns for negotiation.\n\n' +
    'Generated by VINspector';

  const googleStartDate = formatICSDate(startDate).replace(/[-:]/g, '');
  const googleEndDate = formatICSDate(endDate).replace(/[-:]/g, '');

  const googleCalUrl = 'https://calendar.google.com/calendar/render?action=TEMPLATE' +
    '&text=' + encodeURIComponent('Vehicle Inspection') +
    '&dates=' + googleStartDate + '/' + googleEndDate +
    '&details=' + encodeURIComponent(googleCalDescription) +
    '&location=' + encodeURIComponent(location);

  // Close modal
  document.querySelector('.modal-overlay')?.remove();

  // Show success message with Google Calendar option
  const msg = `✅ Calendar event created! The inspection is scheduled for ${startDate.toLocaleString()}.\\n\\n` +
    `📅 **Add to your calendar:**\\n` +
    `• .ics file downloaded (works with Apple Calendar, Outlook, etc.)\\n` +
    `• [Open in Google Calendar](${googleCalUrl})\\n\\n` +
    `⚠️ **REMEMBER:** If the seller tries to rush you or refuses to let you inspect thoroughly, that's a red flag. Walk away.`;

  addMsg('bot', msg);
}
</script>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
</body>
</html>"""


@app.get("/")
async def serve_ui():
    return HTMLResponse(
        content=HTML_PAGE,
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )


def main():
    agent_server.run(app_import_string="agent_server.start_server:app")
