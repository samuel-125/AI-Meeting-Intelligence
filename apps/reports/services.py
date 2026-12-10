from __future__ import annotations

from io import BytesIO
from django.utils import timezone

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle, KeepTogether

from docx import Document


def _meeting_context(meeting):
    from apps.analysis.models import MeetingSummary, MeetingDecision, MeetingActionItem
    from apps.tasks.models import Task
    summary = MeetingSummary.objects.filter(meeting=meeting).order_by('-created_at').first()
    decisions = MeetingDecision.objects.filter(meeting=meeting).order_by('-created_at')
    action_items = MeetingActionItem.objects.filter(meeting=meeting).order_by('-created_at')
    tasks = Task.objects.filter(meeting=meeting).select_related('assigned_to').order_by('-created_at')
    participants = meeting.participants.all()
    return {'meeting': meeting, 'summary': summary, 'decisions': decisions, 'action_items': action_items, 'tasks': tasks, 'participants': participants}


def generate_meeting_pdf(meeting) -> bytes:
    ctx = _meeting_context(meeting)
    meeting = ctx['meeting']
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name='Small', parent=styles['Normal'], fontSize=9, leading=12, textColor=colors.HexColor('#475569')))
    story = []
    story.append(Paragraph('Meeting Intelligence Report', styles['Title']))
    story.append(Paragraph(f"Organization: {meeting.organization.name}", styles['Normal']))
    story.append(Paragraph(f"Meeting: {meeting.title}", styles['Heading2']))
    story.append(Paragraph(f"Date: {meeting.meeting_date} {meeting.start_time} | Location: {meeting.location or '-'}", styles['Normal']))
    story.append(Paragraph(f"Generated: {timezone.now().strftime('%Y-%m-%d %H:%M UTC')}", styles['Small']))
    story.append(Spacer(1, 0.15*inch))

    story.append(Paragraph('Participants', styles['Heading3']))
    if ctx['participants']:
        for p in ctx['participants']:
            story.append(Paragraph(f"- {p.name} ({p.email or 'no email'})", styles['Normal']))
    else:
        story.append(Paragraph('No participants recorded.', styles['Small']))
    story.append(Spacer(1, 0.1*inch))

    story.append(Paragraph('Summary (AI-generated, review required)', styles['Heading3']))
    summary = ctx['summary']
    if summary:
        story.append(Paragraph(summary.executive_summary.replace('\n','<br/>'), styles['Normal']))
        if summary.key_points:
            story.append(Paragraph('Key points:', styles['Normal']))
            for kp in summary.key_points:
                story.append(Paragraph(f"- {kp}", styles['Normal']))
    else:
        story.append(Paragraph('No summary available.', styles['Small']))

    story.append(Spacer(1, 0.1*inch))
    story.append(Paragraph('Decisions', styles['Heading3']))
    dec_rows = [['Title', 'Status', 'Review', 'Responsible']]
    for d in ctx['decisions']:
        dec_rows.append([Paragraph(d.title, styles['Normal']), d.get_status_display(), d.get_review_status_display(), d.responsible_person or '-'])
    if len(dec_rows) == 1:
        story.append(Paragraph('No decisions extracted.', styles['Small']))
    else:
        t = Table(dec_rows, colWidths=[2.6*inch, 1.0*inch, 1.0*inch, 1.3*inch])
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eef3f9')),('GRID',(0,0),(-1,-1),0.5,colors.grey),('FONTSIZE',(0,0),(-1,-1),8),('VALIGN',(0,0),(-1,-1),'TOP')]))
        story.append(t)

    story.append(Spacer(1, 0.1*inch))
    story.append(Paragraph('Action items / Tasks', styles['Heading3']))
    ai_rows = [['Title', 'Owner', 'Deadline', 'Priority', 'Review']]
    for a in ctx['action_items']:
        ai_rows.append([Paragraph(a.title, styles['Normal']), a.owner_display, a.due_display, a.get_priority_display(), a.get_review_status_display()])
    if len(ai_rows) == 1:
        story.append(Paragraph('No AI action items.', styles['Small']))
    else:
        t = Table(ai_rows, colWidths=[2.2*inch, 1.0*inch, 1.0*inch, 0.8*inch, 0.9*inch])
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eef3f9')),('GRID',(0,0),(-1,-1),0.5,colors.grey),('FONTSIZE',(0,0),(-1,-1),8),('VALIGN',(0,0),(-1,-1),'TOP')]))
        story.append(t)

    story.append(Spacer(1, 0.1*inch))
    story.append(Paragraph('Operational tasks', styles['Heading3']))
    task_rows = [['Title', 'Owner', 'Status', 'Due', 'Priority']]
    for task in ctx['tasks']:
        task_rows.append([Paragraph(task.title, styles['Normal']), (task.assigned_to.username if task.assigned_to else 'Unassigned'), task.get_status_display(), str(task.due_date or 'Not specified'), task.get_priority_display()])
    if len(task_rows) == 1:
        story.append(Paragraph('No operational tasks.', styles['Small']))
    else:
        t = Table(task_rows, colWidths=[2.2*inch, 1.0*inch, 0.9*inch, 0.9*inch, 0.8*inch])
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#eef3f9')),('GRID',(0,0),(-1,-1),0.5,colors.grey),('FONTSIZE',(0,0),(-1,-1),8),('VALIGN',(0,0),(-1,-1),'TOP')]))
        story.append(t)

    story.append(Spacer(1, 0.2*inch))
    story.append(Paragraph('Note: AI-generated content is labeled and requires human review. Only approved/reviewed items should be treated as confirmed.', styles['Small']))
    doc.build(story)
    return buf.getvalue()


def generate_meeting_docx(meeting) -> bytes:
    ctx = _meeting_context(meeting)
    meeting = ctx['meeting']
    doc = Document()
    doc.add_heading('Meeting Intelligence Report', 0)
    doc.add_paragraph(f"Organization: {meeting.organization.name}")
    doc.add_paragraph(f"Meeting: {meeting.title}")
    doc.add_paragraph(f"Date: {meeting.meeting_date} {meeting.start_time}")
    doc.add_paragraph(f"Location: {meeting.location or '-'}")
    doc.add_paragraph(f"Generated: {timezone.now().strftime('%Y-%m-%d %H:%M UTC')}")

    doc.add_heading('Participants', level=1)
    if ctx['participants']:
        for p in ctx['participants']:
            doc.add_paragraph(f"{p.name} ({p.email or 'no email'})", style='List Bullet')
    else:
        doc.add_paragraph('No participants recorded.')

    doc.add_heading('Summary (AI-generated, review required)', level=1)
    summary = ctx['summary']
    if summary:
        doc.add_paragraph(summary.executive_summary)
        if summary.key_points:
            doc.add_heading('Key points', level=2)
            for kp in summary.key_points:
                doc.add_paragraph(kp, style='List Bullet')
    else:
        doc.add_paragraph('No summary available.')

    doc.add_heading('Decisions', level=1)
    if ctx['decisions']:
        table = doc.add_table(rows=1, cols=4)
        table.rows[0].cells[0].text='Title'; table.rows[0].cells[1].text='Status'; table.rows[0].cells[2].text='Review'; table.rows[0].cells[3].text='Responsible'
        for d in ctx['decisions']:
            row = table.add_row().cells
            row[0].text=d.title; row[1].text=d.get_status_display(); row[2].text=d.get_review_status_display(); row[3].text=d.responsible_person or '-'
    else:
        doc.add_paragraph('No decisions extracted.')

    doc.add_heading('Action items (AI-extracted)', level=1)
    if ctx['action_items']:
        table = doc.add_table(rows=1, cols=5)
        hdr = table.rows[0].cells
        hdr[0].text='Title'; hdr[1].text='Owner'; hdr[2].text='Deadline'; hdr[3].text='Priority'; hdr[4].text='Review'
        for a in ctx['action_items']:
            row = table.add_row().cells
            row[0].text=a.title; row[1].text=a.owner_display; row[2].text=a.due_display; row[3].text=a.get_priority_display(); row[4].text=a.get_review_status_display()
    else:
        doc.add_paragraph('No AI action items.')

    doc.add_heading('Operational tasks', level=1)
    if ctx['tasks']:
        table = doc.add_table(rows=1, cols=5)
        hdr = table.rows[0].cells
        hdr[0].text='Title'; hdr[1].text='Owner'; hdr[2].text='Status'; hdr[3].text='Due'; hdr[4].text='Priority'
        for t in ctx['tasks']:
            row = table.add_row().cells
            row[0].text=t.title; row[1].text=(t.assigned_to.username if t.assigned_to else 'Unassigned'); row[2].text=t.get_status_display(); row[3].text=str(t.due_date or 'Not specified'); row[4].text=t.get_priority_display()
    else:
        doc.add_paragraph('No operational tasks.')

    doc.add_paragraph('Note: AI-generated content requires human review. Only approved/reviewed items should be treated as confirmed.')
    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
