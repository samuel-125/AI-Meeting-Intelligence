from pathlib import Path
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.enum.shapes import MSO_SHAPE
BASE = Path(__file__).resolve().parent
ASSETS = BASE / 'assets'
NAVY=RGBColor(0x0B,0x1F,0x3A); BLUE=RGBColor(0x1E,0x5A,0xA8); CYAN=RGBColor(0x4D,0xD0,0xE1)
WHITE=RGBColor(0xFF,0xFF,0xFF); LIGHT=RGBColor(0xF3,0xF7,0xFB); DARK=RGBColor(0x16,0x2A,0x3D); MUTED=RGBColor(0x5A,0x6E,0x82)
prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)

def add_bg(slide, color=NAVY):
    bg = slide.background.fill; bg.solid(); bg.fore_color.rgb = color

def add_content_slide(title, bullets, notes, image_path=None):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_bg(slide, LIGHT)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(13.333), Inches(1.0))
    bar.fill.solid(); bar.fill.fore_color.rgb = NAVY; bar.line.fill.background()
    accent = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(1.0), Inches(2.5), Inches(0.06))
    accent.fill.solid(); accent.fill.fore_color.rgb = CYAN; accent.line.fill.background()
    tx = slide.shapes.add_textbox(Inches(0.6), Inches(0.18), Inches(12), Inches(0.7))
    p=tx.text_frame.paragraphs[0]; run=p.add_run(); run.text=title; run.font.size=Pt(28); run.font.bold=True; run.font.color.rgb=WHITE
    left = Inches(0.6); top = Inches(1.3); width = Inches(7.2) if image_path else Inches(12.0); height = Inches(5.6)
    tb = slide.shapes.add_textbox(left, top, width, height)
    tf = tb.text_frame; tf.word_wrap=True
    for i,b in enumerate(bullets):
        para = tf.paragraphs[0] if i==0 else tf.add_paragraph()
        para.text = b; para.font.size = Pt(18); para.font.color.rgb = DARK; para.bullet = True; para.space_after = Pt(8)
    if image_path and Path(image_path).exists():
        slide.shapes.add_picture(str(image_path), Inches(8.1), Inches(1.4), width=Inches(4.8))
    slide.notes_slide.notes_text_frame.text = notes
    return slide

def add_image_slide(title, image_path, notes, subtitle=''):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    add_bg(slide, LIGHT)
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(13.333), Inches(1.0))
    bar.fill.solid(); bar.fill.fore_color.rgb = NAVY; bar.line.fill.background()
    tx = slide.shapes.add_textbox(Inches(0.6), Inches(0.18), Inches(12), Inches(0.7))
    p=tx.text_frame.paragraphs[0]; run=p.add_run(); run.text=title; run.font.size=Pt(28); run.font.bold=True; run.font.color.rgb=WHITE
    if subtitle:
        st = slide.shapes.add_textbox(Inches(0.6), Inches(1.1), Inches(12), Inches(0.4))
        p=st.text_frame.paragraphs[0]; run=p.add_run(); run.text=subtitle; run.font.size=Pt(14); run.font.italic=True; run.font.color.rgb=MUTED
    if Path(image_path).exists():
        slide.shapes.add_picture(str(image_path), Inches(0.6), Inches(1.55), width=Inches(12.133))
    slide.notes_slide.notes_text_frame.text = notes
    return slide

# 1 Cover
slide = prs.slides.add_slide(prs.slide_layouts[6]); add_bg(slide, NAVY)
cover = ASSETS/'cover.png'
if cover.exists():
    slide.shapes.add_picture(str(cover), 0, 0, width=Inches(13.333), height=Inches(7.5))
slide.notes_slide.notes_text_frame.text = "Welcome the audience and introduce Meeting Intelligence as an AI-powered meeting management platform. It helps organizations capture meetings, turn them into transcripts and structured insights, and track follow-up work. This presentation shows verified capabilities in the current project."

add_content_slide('What Is Meeting Intelligence?', [
 'A Django-based web platform for managing meetings, transcripts, AI insights, decisions, tasks, and reports.',
 'Captures meeting inputs (audio or transcript files), processes them asynchronously, and organizes outcomes in one workspace.',
 'Connects the full workflow: meeting -> transcript -> AI analysis -> human review -> task execution -> reporting.',
 'Built for organization teams with role-based access and organization-scoped data isolation.',
 'Includes real-time in-app notifications and downloadable PDF/DOCX meeting reports.'
], notes='Explain the product in one sentence: it turns meeting content into structured, actionable, trackable work. Emphasize that AI output is reviewed by humans before approval.', image_path=ASSETS/'dashboard_mock.png')

add_content_slide('Why Organizations Need It', [
 'Meetings generate decisions and responsibilities, but details are often lost after the call.',
 'Manual minutes are slow, inconsistent, and hard to search later.',
 'Action items get buried in chats or notebooks, causing missed deadlines and weak accountability.',
 'Managers lack a single view of meeting outcomes, task progress, and overdue work.',
 'Teams need a secure, shared workspace where meeting knowledge becomes execution.'
], notes='Ask the audience: "How often do action items get forgotten after meetings?" Connect pain points to implemented features (tasks, decisions, notifications, reports, dashboard).')

add_content_slide('Problems with Traditional Meetings', [
 'Information loss: key points and decisions are not captured consistently.',
 'No single source of truth: notes, audio, and follow-ups live in different places.',
 'Unclear ownership: who is responsible for what is often ambiguous.',
 'Slow follow-up: converting discussion into tasks takes manual effort.',
 'Poor visibility: hard to see what was decided, what is pending, and what is overdue.',
 'Limited traceability: difficult to link decisions/tasks back to what was actually said.'
], notes='Describe a common scenario: a meeting ends with verbal agreements but no tracked tasks. Mention traceability: evidence links decisions/action items to transcript segments.')

add_image_slide('Our Solution: End-to-End Meeting Workflow', ASSETS/'workflow.png',
 'Walk through the workflow left to right. Transcription and AI analysis run as background jobs (management commands), keeping the web experience responsive. Human review is required before approval. Reports/notifications support follow-up.',
 'Verified workflow based on implemented modules')

add_content_slide('Who Uses the System?', [
 'Super Admin: platform-level administrator; can create/manage organizations and access across organizations.',
 'Organization Admin: manages an organization, members, invitations, roles, and meeting operations.',
 'Manager: manages meetings and team execution inside the organization (create meetings, run analysis, manage tasks/reports).',
 'Member: participates in meetings, views relevant information, manages assigned tasks, and receives notifications.',
 'Typical teams: operations, project teams, leadership, client delivery, HR, and any meeting-driven organization.'
], notes='Roles are verified in code (CustomUser.Role: super_admin, org_admin, manager, member). Permissions are enforced server-side.')

add_image_slide('User Roles and Permissions', ASSETS/'roles.png',
 'Super Admin is global. Org Admin/Manager/Member are organization-scoped. Org Admin manages members/invitations and organization settings. Managers run meeting workflows. Members focus on participation and assigned work. Mention server-side checks and organization isolation.',
 'Roles and capabilities shown are based on implemented role/permission checks')

add_image_slide('Platform Overview and Dashboard', ASSETS/'dashboard_mock.png',
 'The dashboard is the home view after login. It shows organization context and key metrics (meetings, transcription/analysis counts, decisions awaiting review, tasks, overdue items). Managers see organization-wide metrics; members see scoped/personal metrics. Date range filters and charts are available. This is an illustrative UI overview based on implemented dashboard metrics/layout.',
 'Illustrative UI overview based on implemented dashboard')

add_content_slide('Account Access and Organization Setup', [
 'Sign up with username, name, email, and password; account is created as inactive until email activation.',
 'Activation link is emailed (console backend in dev; SMTP configurable for real delivery).',
 'Sign in with username/password; password reset and password change are supported.',
 'Profile page: update personal info and avatar. Settings: notification preferences (task/meeting/reminders).',
 'Organization setup: Super Admin can create organizations; Org Admin can edit organization details and manage members.',
 'New users may need organization assignment to access organization-scoped features.'
], notes='Demo path: Register -> activation email/log -> activate -> login -> profile/settings. If email delivery fails in dev, console backend prints the email. Invitation acceptance can guide users through register/login.')

add_content_slide('Organization Invitations and Team Collaboration', [
 'Organization Admin (or Super Admin) creates an invitation with email + role.',
 'System generates a secure tokenized invitation link (expires in 7 days) and sends an email.',
 'If email delivery fails, the system shows a manual shareable invite link fallback.',
 'Invitee opens link: can accept after login/register; email must match invited email (security control).',
 'Invitation states handled: pending, accepted, expired, revoked, invalid, email mismatch.',
 'Membership audit log records actions (invited, role changed, activated/deactivated, removed).'
], notes='Walk through: Organization detail -> invite member -> email/link -> accept. Security: token + matching email required. Duplicate pending invites are blocked; pending invites can be revoked.')

add_content_slide('Creating and Managing Meetings', [
 'Create a meeting with title, description, date, start/end time, location/link, and status.',
 'Supported statuses: Scheduled, In Progress, Completed, Cancelled.',
 'Meeting list supports search, status filter, date range, sorting, and pagination.',
 'Calendar view provides month/week/day visibility for meetings.',
 'Meeting detail page centralizes participants, files, transcript/analysis status, decisions, and tasks.',
 'Access is organization-scoped; only authorized users in the same organization (or super admin) can access.'
], notes='Demo path: Meetings -> Create Meeting -> fill form -> Save. Then open meeting detail. Show calendar. End time cannot be before start time. Edits can notify participants/members.')

add_content_slide('Managing Meeting Participants', [
 'Add participants to a meeting with name, email, and role/title (optional fields as supported).',
 'Participants appear on the meeting detail page for context and follow-up.',
 'Participant emails are used for meeting-related in-app notifications when matching users exist in the organization.',
 'Participants can be removed by authorized users (admin/manager/super admin).',
 'Speaker mapping in transcription can link detected speaker labels to meeting participants.'
], notes='Demo path: open meeting detail -> add participant. Participants are meeting records; system users are accounts. Notifications are sent to matching organization users by email where applicable.')

add_content_slide('Audio Upload and Transcription Workflow', [
 'Upload meeting files: audio (mp3, wav, m4a) or transcript files (txt, docx, pdf) as supported.',
 'Files are validated (type/size) and stored under meeting-scoped paths; download/delete are permission-controlled.',
 'Start transcription for an uploaded audio file (creates a TranscriptionJob).',
 'Processing is asynchronous via `process_transcriptions` (OpenAI/Whisper provider configurable).',
 'Job statuses: pending, processing, completed, failed. Failed jobs can be retried.',
 'Transcript detail shows full text and timestamped segments when available.'
], notes='Be transparent: real transcription requires STT provider configuration (API key/model). Without config, jobs can fail with a clear error. Demonstrate UI flow and status tracking.')

add_content_slide('Understanding Transcripts and Speakers', [
 'Transcript page shows full text, segments, timestamps (when available), and status metadata.',
 'Segments can be manually edited; edits track editor/time and preserve original text fields.',
 'Speaker labels can be detected from provider output; diarization is not invented if unavailable.',
 'Speaker assignment page maps labels (e.g., SPEAKER_00) to participant names/display names.',
 'Users can create manual speaker labels when needed and reassign segments.',
 'Transcript export/download is available for review and sharing.'
], notes='Demo path: Meeting -> Transcript -> detail/edit/speaker assignment. The system stores provider results and allows human correction; it does not fabricate speakers or timestamps.')

add_image_slide('AI-Powered Meeting Analysis', ASSETS/'ai_analysis.png',
 'AI analysis runs on a transcript and produces structured outputs asynchronously (process_ai_analysis). Outputs include summary, topics, key points, decisions, action items, and evidence quotes/segments. Evidence is validated against transcript segments. Human review is required before approval.',
 'Evidence-backed AI analysis with human review')

add_content_slide('Meeting Summaries and Key Insights', [
 'Summary includes executive summary, topics, key points, decisions overview, and action-item overview.',
 'Unresolved questions can be captured for follow-up.',
 'Analysis detail page shows job status, provider/model info, and structured results.',
 'Users can review summary before approving decisions/action items.',
 'If AI provider is not configured, analysis can fail gracefully and be retried after configuration.',
 'Designed to reduce manual minute-writing while keeping humans in control.'
], notes='Demo path: Transcript -> Run AI analysis -> open Analysis job/summary. Value is speed + structure, but reviewers should verify accuracy.')

add_content_slide('Decisions and Action Items', [
 'AI extracts proposed decisions and action items with confidence/needs-review indicators.',
 'Decisions capture title, description, status, responsible person (when detected), and evidence.',
 'Action items capture task title/description, owner, due date (or due-date text), priority, and evidence.',
 'Evidence links back to transcript quotes/segments for traceability.',
 'Items can remain pending review until a human approves or rejects them.',
 'Only approved action items can be converted into operational tasks.'
], notes='Show review pages. Governance rule: approval is required before action items become tasks. This prevents bad AI output from silently creating work.')

add_content_slide('Human Review and Approval', [
 'Review pages: Decisions review and Action Items review (per meeting/analysis).',
 'Authorized users can approve or reject extracted items individually.',
 'Review captures reviewer, timestamp, and optional notes/status updates.',
 'Action item review supports editing/confirming owner and due-date details before approval.',
 'Approved action items can be converted to tasks from the review workflow.',
 'This keeps AI assistive, not autonomous.'
], notes='Demo path: Analysis -> Review Decisions / Review Action Items -> approve/reject. Key trust feature for business use.')

add_image_slide('Task Assignment and Management', ASSETS/'tasks_notifications.png',
 'Tasks can be created manually or generated from approved action items. Each task has assignee, due date, priority, status, and optional meeting link. Task detail includes comments (including blocker flag) and activity history. Filters support status/priority/assignee/overdue/my-tasks views.',
 'Operational follow-up: tasks, comments, activity, and notifications')

add_content_slide('Notifications and Real-Time Updates', [
 'In-app notification center stores notifications in the database (source of truth).',
 'Users can mark one/all as read and delete notifications; unread count appears in the top bar.',
 'Real-time delivery uses WebSocket endpoint `/ws/notifications/` for authenticated users.',
 'Notification types include task assignment/reassignment/completion/comment, meeting updates, and reminders.',
 'Reminder command (`process_notifications`) sends due-soon/overdue/meeting reminders with dedupe.',
 'User settings control task/meeting/reminder notification preferences.'
], notes='Demo path: trigger a task assignment or comment, then show bell badge/toast update. WebSocket requires ASGI server (Daphne/Uvicorn) and Redis in production; dev uses in-memory channel layer when REDIS_URL is not set.')

add_content_slide('Reports and Document Exports', [
 'Meeting report exports are available as PDF and DOCX from the meeting/report endpoints.',
 'Reports include meeting details and available transcript/analysis/task information (based on implemented report service).',
 'Exports support sharing outcomes with stakeholders who do not use the app directly.',
 'Access is permission-controlled and organization-scoped.',
 'Useful for management reviews, audit trails, and client/team follow-up.',
 'Generated files are downloaded directly from the application.'
], notes='Demo path: open a meeting with analysis/tasks -> Download PDF / DOCX. Report content depends on available data; missing sections are handled by the report service.')

add_content_slide('Practical Example (End-to-End)', [
 '1) Manager creates "Weekly Operations Review" meeting and adds participants.',
 '2) Admin uploads meeting audio after the meeting.',
 '3) System transcribes audio asynchronously; reviewer fixes speaker names and minor transcript errors.',
 '4) AI analysis generates summary, 2 decisions, and 3 action items with evidence.',
 '5) Manager approves items; one action item becomes a task assigned to Bob with due date.',
 '6) Bob receives notification, updates status, comments progress; manager exports PDF report.'
], notes='Storytelling slide. Tie every step to a real screen/feature. Shows value: faster documentation, clear ownership, and trackable follow-up.')

add_content_slide('Benefits for Employees and Teams', [
 'Less manual note-taking and cleaner meeting records.',
 'Clear decisions and action items with traceable evidence.',
 'Easy access to previous meeting transcripts and summaries.',
 'Personal task visibility (My Tasks) and due/overdue awareness.',
 'Notifications reduce missed updates and follow-ups.',
 'Collaboration through comments, shared meeting context, and organization workspace.'
], notes='Map benefits to features: transcripts, summary, action items, task dashboard, notifications, comments. Keep language user-focused.')

add_content_slide('Benefits for Managers and Organizations', [
 'Improved accountability: owners, due dates, statuses, and activity history.',
 'Better visibility: dashboard metrics for meetings, decisions, tasks, and overdue work.',
 'Faster execution: approved action items convert into trackable tasks.',
 'Institutional knowledge: searchable meeting records and exportable reports.',
 'Governance: role-based access, organization isolation, and human review of AI outputs.',
 'Scalable process foundation: background jobs and configurable integrations.'
], notes='For leadership, emphasize control and visibility. Security and review controls make AI usage safer in business workflows.')

add_image_slide('Security, Roles and Access Control', ASSETS/'security.png',
 'Security controls: authentication, role checks, organization-scoped queries, invitation token+expiry+email match, CSRF/session protections, file validation, and env-based secrets. Production hardening uses secure cookie/SSL/HSTS settings and proper deployment config.',
 'Security and operational controls (implemented/configurable)')

add_content_slide('Current Capabilities and Limitations', [
 'Implemented: auth/profile/settings, orgs/invitations/roles, meetings/calendar/participants/files, async transcription + transcript editing/speakers, AI analysis + review/approval, tasks/comments/activity, notifications + WebSocket, PDF/DOCX reports, dashboard.',
 'Config-dependent: real STT/AI results require API keys; real email requires SMTP; production WebSockets require ASGI server + Redis.',
 'Operational: background workers must run for transcription/AI/reminders.',
 'Limitations: no live in-app audio recording; diarization depends on provider/output; decisions app is a minimal placeholder; no mobile/native app; deployment hardening requires correct env settings.',
 'No fabricated AI output is trusted automatically—human review is required.'
], notes='Be honest and precise. Do not claim features not present (e.g., live recording, guaranteed automatic speaker identification, mobile app).')

add_content_slide('Getting Started (Quick User Guide)', [
 '1. Sign in (or register and activate your account).',
 '2. Confirm your organization access or accept an invitation.',
 '3. Create a meeting and add participants.',
 '4. Upload audio/transcript files on the meeting detail page.',
 '5. Start transcription and wait for background processing to complete.',
 '6. Review transcript/speakers, then run AI analysis.',
 '7. Review/approve decisions and action items; convert approved action items to tasks.',
 '8. Track tasks and download PDF/DOCX reports.'
], notes='If a step fails, check permissions, organization membership, file type/size, and whether background workers/provider keys are configured.')

add_content_slide('Frequently Asked Questions', [
 'Do I need to review AI results? Yes. Decisions/action items are reviewable and should be approved by a human.',
 'Why is transcription/analysis pending? Background worker commands must be running and providers configured.',
 'Can I use it without Redis? Yes for local dev (in-memory channel layer); Redis is recommended for production WebSockets.',
 'Can users see other organizations? No. Data is organization-scoped; Super Admin is the platform exception.',
 'What file types are supported? Audio: mp3/wav/m4a. Transcript uploads: txt/docx/pdf (per configured validation).',
 'How do I get help? Check manual, project docs, and verification report; contact your system administrator.'
], notes='Answer clearly and briefly. If asked about unsupported features, state the limitation and the current workaround.')

add_content_slide('Conclusion', [
 'Meeting Intelligence turns meetings into structured knowledge and actionable work.',
 'It connects capture, transcription, AI analysis, human review, tasks, notifications, and reporting in one platform.',
 'Teams gain clarity, accountability, and faster follow-up.',
 'Organizations gain visibility and reusable meeting records.',
 'Next step: onboard your organization, run a pilot meeting workflow, and configure production integrations.'
], notes='Close with a call to action: run one real meeting end-to-end as a pilot. Reiterate the core value: decisions and action items do not get lost.')

add_content_slide('Project Information', [
 'Project: Meeting Intelligence (Django + DRF + Channels + Bootstrap).',
 'Main modules: Accounts, Meetings, Transcripts, Analysis, Tasks, Notifications, Reports, Dashboard.',
 'Key commands: process_transcriptions, process_ai_analysis, process_notifications.',
 'Documentation generated in: docs/user_guide_presentation/.',
 'Use PROJECT_FEATURE_AUDIT.md and VERIFICATION_REPORT.md for technical verification details.',
 'For deployment, follow DEPLOYMENT.md and configure required environment variables securely.'
], notes='Point stakeholders to the generated manual and audit files. Secrets must remain in environment variables and not in source control.')

ppt_path = BASE / 'Meeting_Intelligence_User_Guide.pptx'
prs.save(str(ppt_path))
print('ppt slides:', len(prs.slides))
print('saved:', ppt_path)
