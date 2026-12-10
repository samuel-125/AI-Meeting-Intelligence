from pathlib import Path
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak, ListFlowable, ListItem, Image, KeepTogether, Table, TableStyle
from reportlab.platypus import Preformatted

BASE = Path(__file__).resolve().parent
ASSETS = BASE / 'assets'
out = BASE / 'Meeting_Intelligence_User_Manual.pdf'

styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name='DocTitle', parent=styles['Title'], fontSize=26, leading=32, alignment=TA_CENTER, textColor=colors.HexColor('#0B1F3A'), spaceAfter=18))
styles.add(ParagraphStyle(name='Sub', parent=styles['Normal'], fontSize=12, leading=16, alignment=TA_CENTER, textColor=colors.HexColor('#1E5AA8'), spaceAfter=18))
styles.add(ParagraphStyle(name='H2', parent=styles['Heading2'], fontSize=14, leading=18, textColor=colors.HexColor('#0B1F3A'), spaceBefore=8, spaceAfter=6))
styles.add(ParagraphStyle(name='H3', parent=styles['Heading3'], fontSize=11, leading=14, textColor=colors.HexColor('#1E5AA8'), spaceBefore=4, spaceAfter=3))
styles.add(ParagraphStyle(name='BodyJ', parent=styles['Normal'], fontSize=9.5, leading=13, alignment=TA_JUSTIFY, spaceAfter=6))
styles.add(ParagraphStyle(name='Small', parent=styles['Normal'], fontSize=9, leading=12, spaceAfter=4))
styles.add(ParagraphStyle(name='Warn', parent=styles['Normal'], fontSize=9, leading=12, textColor=colors.HexColor('#8A4B00'), spaceAfter=6))

story = []
story.append(Spacer(1, 0.6*inch))
story.append(Paragraph('MEETING INTELLIGENCE', styles['DocTitle']))
story.append(Paragraph('User Manual &amp; Getting Started Guide (Verified Features)', styles['Sub']))
story.append(Paragraph('Version: Project workspace review (Dec 2026) | Audience: End users, managers, administrators', styles['Small']))
story.append(Paragraph('This manual describes the features verified in the current Meeting Intelligence codebase. Where a capability depends on configuration (STT/AI/SMTP/Redis), it is marked as configuration-dependent.', styles['BodyJ']))
story.append(Spacer(1, 0.2*inch))
if (ASSETS/'cover.png').exists():
    story.append(Image(str(ASSETS/'cover.png'), width=6.8*inch, height=3.8*inch))
story.append(PageBreak())

def H2(t): story.append(Paragraph(t, styles['H2']))
def H3(t): story.append(Paragraph(t, styles['H3']))
def P(t): story.append(Paragraph(t, styles['BodyJ']))
def W(t): story.append(Paragraph('<b>Note:</b> ' + t, styles['Warn']))
def bullets(items):
    story.append(ListFlowable([ListItem(Paragraph(i, styles['Small']), leftIndent=10) for i in items], bulletType='bullet', leftIndent=6))

H2('1. What Meeting Intelligence Does')
P('Meeting Intelligence is a web application that helps organizations manage meetings and turn meeting content into actionable work. It supports meeting creation, participant management, file uploads, asynchronous transcription, AI-generated summaries/decisions/action items, human review and approval, task tracking, notifications, and meeting report exports (PDF/DOCX).')
bullets([
 'Capture: create meetings, add participants, upload audio or transcript files.',
 'Understand: generate transcripts and AI-structured meeting insights.',
 'Review: humans approve/reject extracted decisions and action items before operational use.',
 'Act: create/track tasks, assign owners, monitor due dates and progress.',
 'Share: receive notifications and export meeting reports.'
])

H2('2. User Roles and Permissions')
P('The system uses role-based access control. Access is organization-scoped except for Super Admin.')
bullets([
 '<b>Super Admin:</b> platform-level access; can create/manage organizations and access across organizations.',
 '<b>Organization Admin:</b> manages own organization, members, invitations, roles, meetings, and workflows.',
 '<b>Manager:</b> manages meetings and execution in own organization (meetings, uploads, transcription/analysis, tasks, reports).',
 '<b>Member:</b> participates in meeting workflows, views relevant organization information, manages assigned tasks, receives notifications.'
])
W('Actual permissions are enforced server-side. If you cannot see an action/button, your role or organization membership may not allow it.')

H2('3. Getting Started (Step-by-Step)')
H3('3.1 Register and activate')
bullets([
 'Open the application and click <b>Register</b>.',
 'Enter username, name, email, and password, then submit.',
 'The account is created inactive until activation. Check the activation email and click the activation link.',
 'In local development the default email backend may print emails to the console/log instead of sending real email.',
 'After activation, sign in on the Login page.'
])
H3('3.2 Sign in, profile, and settings')
bullets([
 'Login with your username and password. Use "Forgot password" if needed.',
 'Open <b>Profile</b> to update personal details and avatar.',
 'Open <b>Settings</b> to control notification preferences (task updates, meeting updates, reminders).',
 'Use <b>Change password</b> from the account area when needed.'
])
H3('3.3 Organization access and invitations')
bullets([
 'A Super Admin can create an organization and assign/manage members.',
 'An Organization Admin can invite a member by email and role from the organization detail page.',
 'The system sends an invitation email with a secure token link (expires in 7 days). If email delivery fails, a manual shareable link may be shown.',
 'The invitee opens the link, logs in or registers, and accepts the invitation. The invited email must match the logged-in account email.',
 'Invitation states include pending, accepted, expired, revoked, invalid, and email mismatch.'
])

H2('4. Meetings')
H3('4.1 Create a meeting')
bullets([
 'Go to <b>Meetings</b> &gt; <b>Create Meeting</b>.',
 'Enter title, description, date, start/end time, location/link, and status (Scheduled/In Progress/Completed/Cancelled).',
 'Save the meeting. You will be taken to the meeting area where you can manage details.'
])
H3('4.2 Manage meetings')
bullets([
 'Use the Meetings list to search, filter by status/date, sort, and paginate.',
 'Use the <b>Calendar</b> view for month/week/day visibility.',
 'Open a meeting to view details, participants, files, transcript/analysis status, decisions, and tasks.',
 'Edit or delete meetings when you have permission.'
])
H3('4.3 Participants')
bullets([
 'On meeting detail, add participants (name, email, role/title as applicable).',
 'Participants provide meeting context and can be mapped to transcript speakers.',
 'Matching organization users may receive meeting-related notifications.'
])

H2('5. Files, Transcription, and Transcripts')
H3('5.1 Upload files')
bullets([
 'On meeting detail, upload supported files. Audio: .mp3, .wav, .m4a. Transcript files: .txt, .docx, .pdf (per validation).',
 'Files are validated for type/size. Uploaded files can be downloaded or deleted by authorized users.'
])
H3('5.2 Run transcription (async)')
bullets([
 'For an uploaded audio file, start transcription. This creates a transcription job (pending/processing/completed/failed).',
 'A background worker must run: <b>python manage.py process_transcriptions</b> (or --loop).',
 'Real transcription requires STT provider configuration (STT_API_KEY/model/provider).',
 'If a job fails, review the error and retry when appropriate.'
])
H3('5.3 Review transcript and speakers')
bullets([
 'Open the transcript detail to view full text and segments/timestamps (when available).',
 'Edit segments to correct text; edits record editor/time and keep original text fields.',
 'Use speaker assignment to map speaker labels to participant/display names, or create manual speaker labels.',
 'The system does not invent diarization/speakers/timestamps when provider data is unavailable.'
])

H2('6. AI Analysis and Human Review')
H3('6.1 Run AI analysis')
bullets([
 'From a transcript, start AI analysis. This creates an analysis job (pending/processing/completed/failed).',
 'A background worker must run: <b>python manage.py process_ai_analysis</b> (or --loop).',
 'Real analysis requires AI provider configuration (AI_API_KEY/model/provider).'
])
H3('6.2 Review outputs')
bullets([
 'Review the summary: executive summary, topics, key points, decisions/action-item overviews, unresolved questions.',
 'Review decisions and action items. Each item may include confidence/needs-review indicators and evidence from transcript segments.',
 'Approve or reject items. Review records reviewer and timestamp.',
 'Only approved action items can be converted into operational tasks.'
])
W('AI output is assistive. Always review before approving decisions or creating tasks.')

H2('7. Tasks and Follow-Up')
bullets([
 'Create tasks manually or convert approved action items into tasks.',
 'Task fields include title, description, assignee, due date, priority, status, and optional meeting link.',
 'Use task dashboard filters (status/priority/assignee/overdue/my tasks).',
 'Open task detail to update status, add comments (including blockers), and view activity history.',
 'Task assignees/creators may receive in-app notifications based on preferences and actions.'
])

H2('8. Notifications and Real-Time Updates')
bullets([
 'The bell icon shows unread notification count. Open it for recent notifications or go to the notifications page.',
 'You can mark notifications as read, mark all read, or delete them.',
 'Real-time notifications are delivered over WebSocket <b>/ws/notifications/</b> for authenticated users.',
 'Reminder processing command: <b>python manage.py process_notifications</b> (due soon/overdue/meeting reminders, deduped).',
 'Real-time production setup requires an ASGI server (Daphne/Uvicorn) and Redis; local dev can use in-memory channel layer when REDIS_URL is not set.'
])

H2('9. Reports and Exports')
bullets([
 'From a meeting, download the meeting report as <b>PDF</b> or <b>DOCX</b>.',
 'Reports include available meeting details and related transcript/analysis/task information.',
 'Report access is permission-controlled and organization-scoped.'
])

H2('10. Dashboard')
bullets([
 'Dashboard shows organization-aware metrics and charts (meetings, tasks, decisions, transcription/analysis status).',
 'Managers/admins see organization-wide visibility; members see scoped/personal visibility.',
 'Use date range filters to review activity over time.'
])

H2('11. Troubleshooting / Limitations')
bullets([
 '<b>Cannot access page:</b> check login, role, and organization membership.',
 '<b>Activation/invitation email not received:</b> in dev check console output; in production configure SMTP settings.',
 '<b>Transcription/analysis stuck pending:</b> ensure the corresponding background worker command is running and provider keys are configured.',
 '<b>Real-time notifications not updating:</b> ensure ASGI server is used and WebSocket endpoint is reachable; Redis required for production channel layers.',
 '<b>Upload rejected:</b> verify file type and size limits.',
 '<b>Limitations:</b> no live in-app audio recording; diarization depends on provider output; decisions app is minimal placeholder; no mobile/native app.'
])

H2('12. Security & Data Handling Notes')
bullets([
 'Do not share passwords, invitation tokens, API keys, or .env secrets.',
 'Use strong SECRET_KEY and DEBUG=False in production; configure allowed hosts/CSRF/HTTPS settings.',
 'Data is organization-scoped; users should only be granted appropriate roles.',
 'Review AI-generated content before approval or task creation.'
])

doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=36, rightMargin=36, topMargin=36, bottomMargin=36)
doc.build(story)
print('pdf saved', out)
