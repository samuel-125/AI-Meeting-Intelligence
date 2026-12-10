from __future__ import annotations
import json, os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.util import Inches, Pt, Emu
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

BASE = Path(__file__).resolve().parent
ASSETS = BASE / 'assets'
ASSETS.mkdir(parents=True, exist_ok=True)
NAVY=RGBColor(0x0B,0x1F,0x3A); BLUE=RGBColor(0x1E,0x5A,0xA8); CYAN=RGBColor(0x4D,0xD0,0xE1)
WHITE=RGBColor(0xFF,0xFF,0xFF); LIGHT=RGBColor(0xF3,0xF7,0xFB); DARK=RGBColor(0x16,0x2A,0x3D)
MUTED=RGBColor(0x5A,0x6E,0x82); GREEN=RGBColor(0x2E,0xA8,0x6B); AMBER=RGBColor(0xE6,0xA1,0x2A)
RED=RGBColor(0xD9,0x53,0x4F)

def hex_to_rgb(h):
    h=h.lstrip('#')
    return tuple(int(h[i:i+2],16) for i in (0,2,4))

def font(size=28,bold=False):
    name = 'arialbd.ttf' if bold else 'arial.ttf'
    for root in [r'C:\Windows\Fonts']:
        p=Path(root)/name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    for name in ['segoeuib.ttf' if bold else 'segoeui.ttf','calibri.ttf']:
        p=Path(r'C:\Windows\Fonts')/name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()

def rr(d, box, r, fill, outline=None, width=1):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)

def wrap(draw, text, fnt, max_w):
    words=text.split()
    lines=[]; cur=''
    for w in words:
        trial=(cur+' '+w).strip()
        if draw.textlength(trial,font=fnt) <= max_w:
            cur=trial
        else:
            if cur: lines.append(cur)
            cur=w
    if cur: lines.append(cur)
    return lines

def save(name,img): img.save(ASSETS/name); return str(ASSETS/name)

def make_gradient(W,H,c1,c2):
    img=Image.new('RGB',(W,H),c1); d=ImageDraw.Draw(img)
    for y in range(H):
        t=y/max(1,H-1)
        col=tuple(int(c1[i]+(c2[i]-c1[i])*t) for i in range(3))
        d.line([(0,y),(W,y)], fill=col)
    return img,d

# 1 Cover
img,d = make_gradient(1920,1080,(11,31,58),(20,60,110))
for x in range(0,1920,80):
    for y in range(0,1080,80): d.ellipse([x-1,y-1,x+1,y+1], fill=(35,70,120))
d.ellipse([1300,-120,2050,630], outline=(77,208,225), width=4)
d.ellipse([-160,700,460,1320], outline=(77,208,225), width=3)
rr(d,(120,170,1180,900),30,(16,42,74),(77,208,225),2)
d.text((180,290),'MEETING', fill=(255,255,255), font=font(96,True))
d.text((180,405),'INTELLIGENCE', fill=(77,208,225), font=font(96,True))
d.line([(180,560),(760,560)], fill=(77,208,225), width=4)
d.text((180,600),'Transforming Meetings into Decisions, Actions and Results', fill=(220,235,255), font=font(40))
d.text((180,700),'AI-powered meeting management for modern organizations', fill=(170,200,230), font=font(28))
d.text((180,790),'User Guide & Product Overview  |  December 2026', fill=(77,208,225), font=font(28,True))
icons=[('Capture','Upload audio & transcripts'),('Analyze','AI summaries & decisions'),('Review','Human approval workflow'),('Act','Tasks, tracking & reports')]
for i,(t,s) in enumerate(icons):
    x,y=1300,250+i*170
    rr(d,(x,y,x+520,y+120),18,(20,50,90),(77,208,225),2)
    d.ellipse([x+20,y+22,x+92,y+94], fill=(30,90,168))
    d.text((x+45,y+40),str(i+1), fill=(255,255,255), font=font(30,True))
    d.text((x+115,y+28),t, fill=(255,255,255), font=font(34,True))
    d.text((x+115,y+70),s, fill=(170,210,235), font=font(22))
    if i<3:
        d.line([(x+56,y+120),(x+56,y+170)], fill=(77,208,225), width=3)
        d.polygon([(x+49,y+158),(x+63,y+158),(x+56,y+173)], fill=(77,208,225))
save('cover.png',img)

# 2 workflow diagram
img,d = make_gradient(1920,700,(243,247,251),(230,242,252))
d.text((60,30),'End-to-End Workflow', fill=(11,31,58), font=font(48,True))
d.text((60,90),'From meeting capture to tracked execution', fill=(90,110,130), font=font(26))
steps=[('Create\nMeeting','Schedule, add\nparticipants'),('Upload\nInput','Audio or\ntranscript file'),('Transcribe','Background STT\njob & segments'),('AI\nAnalysis','Summary, decisions,\naction items'),('Human\nReview','Approve / reject\nwith evidence'),('Track\nTasks','Assign, comment,\ncomplete'),('Report &\nNotify','PDF/DOCX,\nin-app + realtime')]
bw,bh,gap=210,170,45
sx=70; y=220
for i,(title,desc) in enumerate(steps):
    x=sx+i*(bw+gap)
    fill=(30,90,168) if i in (0,2,3,5) else (20,60,110)
    rr(d,(x,y,x+bw,y+bh),20,fill,(77,208,225),2)
    d.text((x+20,y+20),title, fill=(255,255,255), font=font(28,True))
    d.text((x+20,y+100),desc, fill=(210,230,245), font=font(18))
    if i < len(steps)-1:
        ax=x+bw; ay=y+bh//2
        d.line([(ax+5,ay),(ax+gap-10,ay)], fill=(77,208,225), width=4)
        d.polygon([(ax+gap-18,ay-10),(ax+gap-18,ay+10),(ax+gap-2,ay)], fill=(77,208,225))
# bottom note
rr(d,(70,470,1850,620),16,(255,255,255),(200,215,230),2)
d.text((100,500),'Supported now: meeting records, participant management, file uploads, async transcription, transcript review/speakers,', fill=(40,60,85), font=font(22))
d.text((100,535),'AI analysis with evidence, human approval, task management/activity, notifications (in-app + WebSocket), PDF/DOCX reports, dashboard.', fill=(40,60,85), font=font(22))
d.text((100,575),'Requires configuration for real providers: PostgreSQL, SMTP, OpenAI/STT keys, Redis (production WebSockets).', fill=(120,80,20), font=font(20))
save('workflow.png',img)

# 3 roles diagram
img,d = make_gradient(1600,900,(248,250,253),(232,241,250))
d.text((60,30),'User Roles & Access (Implemented)', fill=(11,31,58), font=font(44,True))
roles=[
 ('Super Admin','#1E5AA8',['Creates/manages organizations','Full platform access','Can assist across organizations','Manages system-level administration']),
 ('Organization Admin','#2E86AB',['Manages own organization','Invites/manages members & roles','Creates/edits meetings & files','Runs reviews, tasks, reports']),
 ('Manager','#3A9D7A',['Works within own organization','Creates/manages meetings','Uploads files, runs transcription/analysis','Reviews outputs, manages tasks/reports']),
 ('Member','#6C7A89',['Views organization meetings/context','Participates in meeting workflows','Views/acts on assigned tasks','Receives notifications, updates own profile']),
]
for i,(name,color,items) in enumerate(roles):
    col=i%2; row=i//2
    x=60+col*760; y=120+row*360
    rr(d,(x,y,x+700,y+320),20,(255,255,255),(210,225,240),2)
    rr(d,(x,y,x+700,y+70),20,hex_to_rgb(color),None,0)
    d.rectangle([x,y+50,x+700,y+70], fill=hex_to_rgb(color))
    d.text((x+25,y+18),name, fill=(255,255,255), font=font(32,True))
    yy=y+95
    for it in items:
        d.ellipse([x+28,yy+6,x+42,yy+20], fill=hex_to_rgb(color))
        d.text((x+58,yy),it, fill=(40,55,75), font=font(22))
        yy+=52
d.text((60,840),'All access is organization-scoped (except Super Admin). Permissions enforced server-side.', fill=(120,60,20), font=font(22,True))
save('roles.png',img)

# 4 dashboard mock (illustrative, based on real dashboard metrics)
img,d = make_gradient(1920,1080,(236,242,248),(225,236,247))
# sidebar
d.rectangle([0,0,260,1080], fill=(11,31,58))
d.text((30,35),'Meeting', fill=(255,255,255), font=font(30,True))
d.text((30,70),'Intelligence', fill=(77,208,225), font=font(30,True))
menu=['Dashboard','Meetings','Calendar','Tasks','My Organization','Profile','Settings']
for i,m in enumerate(menu):
    yy=160+i*70
    fill=(30,90,168) if i==0 else (11,31,58)
    if i==0: rr(d,(15,yy-10,245,yy+45),10,fill,None,0)
    d.text((45,yy),m, fill=(255,255,255) if i==0 else (180,200,220), font=font(24,True if i==0 else False))
# top bar
d.rectangle([260,0,1920,90], fill=(255,255,255))
d.text((300,20),'Dashboard', fill=(11,31,58), font=font(38,True))
d.text((300,60),'Organization overview and your work at a glance', fill=(100,120,140), font=font(20))
d.ellipse([1820,20,1870,70], fill=(30,90,168))
# stat cards
cards=[('Total Meetings','24',(30,90,168)),('Completed','16',(46,168,107)),('Upcoming','5',(77,208,225)),('My Overdue Tasks','2',(217,83,79))]
for i,(label,val,color) in enumerate(cards):
    x=300+i*390
    rr(d,(x,120,x+350,250),16,(255,255,255),(220,230,240),2)
    rr(d,(x,120,x+350,130),16,color,None,0)
    d.rectangle([x,126,x+350,130], fill=color)
    d.text((x+25,150),val, fill=color, font=font(48,True))
    d.text((x+25,205),label, fill=(80,95,115), font=font(22))
# charts placeholders
rr(d,(300,290,1100,700),16,(255,255,255),(220,230,240),2)
d.text((330,310),'Meetings Over Time', fill=(11,31,58), font=font(28,True))
# simple bar chart
vals=[2,3,1,4,3,5,6]
for i,v in enumerate(vals):
    bx=360+i*95; bh=v*45; by=640-bh
    rr(d,(bx,by,bx+60,640),6,(30,90,168),None,0)
    d.text((bx+10,650),['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][i], fill=(100,110,130), font=font(18))
rr(d,(1140,290,1870,700),16,(255,255,255),(220,230,240),2)
d.text((1170,310),'Tasks by Status', fill=(11,31,58), font=font(28,True))
# donut-like pie
cx,cy,r=1500,500,150
segs=[(40,(46,168,107)),(25,(30,90,168)),(15,(230,161,42)),(20,(200,210,220))]
start=0
for pct,col in segs:
    end=start+int(360*pct/100)
    d.pieslice([cx-r,cy-r,cx+r,cy+r], start=start, end=end, fill=col)
    start=end
d.ellipse([cx-70,cy-70,cx+70,cy+70], fill=(255,255,255))
d.text((cx-35,cy-18),'Tasks', fill=(11,31,58), font=font(24,True))
legend=['Completed','In progress','In review','To do']
for i,l in enumerate(legend):
    ly=360+i*45
    d.rectangle([1660,ly,1685,ly+25], fill=segs[i][1])
    d.text((1700,ly),l, fill=(60,75,95), font=font(20))
# lower table
rr(d,(300,740,1870,1030),16,(255,255,255),(220,230,240),2)
d.text((330,760),'Recent Meetings', fill=(11,31,58), font=font(28,True))
d.text((330,805),'Weekly Operations Review   |   2026-12-08   |   Completed   |   3 tasks', fill=(70,90,110), font=font(22))
d.line([(330,845),(1830,845)], fill=(230,235,240), width=1)
d.text((330,860),'Product Planning            |   2026-12-07   |   Scheduled    |   1 transcript', fill=(70,90,110), font=font(22))
d.line([(330,900),(1830,900)], fill=(230,235,240), width=1)
d.text((330,915),'Client Alignment Call       |   2026-12-05   |   Completed    |   Report ready', fill=(70,90,110), font=font(22))
d.text((330,975),'Illustrative UI overview based on implemented dashboard metrics and layout.', fill=(130,100,40), font=font(18))
save('dashboard_mock.png',img)

# 5 AI analysis illustration
img,d = make_gradient(1600,900,(245,248,252),(228,238,248))
d.text((60,30),'AI-Powered Meeting Analysis', fill=(11,31,58), font=font(44,True))
d.text((60,85),'Evidence-backed outputs with human review (implemented)', fill=(90,110,130), font=font(24))
# transcript panel
rr(d,(60,150,520,820),18,(255,255,255),(210,225,240),2)
rr(d,(60,150,520,210),18,(30,90,168),None,0); d.rectangle([60,190,520,210], fill=(30,90,168))
d.text((90,165),'Transcript (source)', fill=(255,255,255), font=font(26,True))
lines=['[00:01:12] Alice: We need to finalize the budget by Friday.',
 '[00:02:05] Bob: I will prepare the cost report.',
 '[00:03:40] Alice: Decision: use vendor X for phase 1.',
 '[00:05:10] Carol: We still need legal approval.']
yy=240
for ln in lines:
    for l2 in wrap(d, ln, font(20), 400):
        d.text((90,yy),l2, fill=(50,65,85), font=font(20)); yy+=30
    yy+=12
# arrow
d.polygon([(560,470),(620,500),(560,530)], fill=(77,208,225))
d.rectangle([520,492,565,508], fill=(77,208,225))
d.text((535,430),'AI +\nValidation', fill=(30,90,168), font=font(22,True))
# outputs
boxes=[('Summary','Executive summary, topics,\nkey points, unresolved questions',(46,168,107)),
 ('Decisions','Proposed/confirmed decisions\nwith evidence quotes',(30,90,168)),
 ('Action Items','Owner, due date text/date,\npriority, confidence',(230,161,42))]
for i,(title,desc,color) in enumerate(boxes):
    y=150+i*220
    rr(d,(700,y,1540,y+180),18,(255,255,255),(210,225,240),2)
    d.rectangle([700,y,715,y+180], fill=color)
    d.text((740,y+20),title, fill=color, font=font(30,True))
    d.text((740,y+70),desc, fill=(55,70,90), font=font(22))
    d.text((1200,y+30),'Status: Pending human review', fill=(130,90,20), font=font(20,True))
    d.text((1200,y+70),'Evidence linked to transcript segment', fill=(90,110,130), font=font(18))
d.text((60,845),'No invented facts: extraction is validated against transcript evidence; human review required before approval.', fill=(120,60,20), font=font(22,True))
save('ai_analysis.png',img)

# 6 notifications/tasks
img,d = make_gradient(1600,900,(245,248,252),(228,238,248))
d.text((60,30),'Tasks, Notifications & Real-Time Updates', fill=(11,31,58), font=font(44,True))
rr(d,(60,140,760,820),18,(255,255,255),(210,225,240),2)
rr(d,(60,140,760,200),18,(30,90,168),None,0); d.rectangle([60,180,760,200], fill=(30,90,168))
d.text((90,155),'Task management', fill=(255,255,255), font=font(28,True))
items=[('Prepare cost report','Assignee: Bob | Due: 2026-12-12 | High | In progress',(30,90,168)),
 ('Get legal approval','Assignee: Carol | Due: 2026-12-15 | Urgent | To do',(217,83,79)),
 ('Publish meeting summary','Assignee: Alice | Due: 2026-12-10 | Medium | Completed',(46,168,107))]
yy=230
for t,meta,color in items:
    rr(d,(90,yy,730,yy+150),12,(248,250,253),(225,232,240),1)
    d.rectangle([90,yy,100,yy+150], fill=color)
    d.text((120,yy+20),t, fill=(20,40,65), font=font(26,True))
    d.text((120,yy+65),meta, fill=(80,95,115), font=font(20))
    d.text((120,yy+105),'Comments • Activity history • Organization-scoped', fill=(110,125,145), font=font(18))
    yy+=185
rr(d,(820,140,1540,520),18,(255,255,255),(210,225,240),2)
rr(d,(820,140,1540,200),18,(20,60,110),None,0); d.rectangle([820,180,1540,200], fill=(20,60,110))
d.text((850,155),'In-app + real-time notifications', fill=(255,255,255), font=font(28,True))
notifs=['New task assigned: "Prepare cost report"','Meeting updated: Weekly Operations Review','Task due soon: "Get legal approval"','Comment added on your task']
for i,n in enumerate(notifs):
    yy=240+i*65
    d.ellipse([850,yy+5,870,yy+25], fill=(77,208,225))
    d.text((885,yy),n, fill=(45,60,80), font=font(21))
d.text((850,480),'WebSocket: /ws/notifications/ (authenticated users)', fill=(100,120,140), font=font(18))
rr(d,(820,560,1540,820),18,(255,255,255),(210,225,240),2)
d.text((850,585),'Reminder processing (command)', fill=(11,31,58), font=font(28,True))
d.text((850,635),'process_notifications sends due-soon/overdue/meeting reminders', fill=(60,80,100), font=font(22))
d.text((850,675),'with dedupe to avoid duplicate reminder spam.', fill=(60,80,100), font=font(22))
d.text((850,730),'Preferences: task/meeting/reminder toggles in Settings.', fill=(30,90,168), font=font(20,True))
save('tasks_notifications.png',img)

# 7 security/deployment
img,d = make_gradient(1600,900,(248,250,253),(232,241,250))
d.text((60,30),'Security, Roles & Deployment Essentials', fill=(11,31,58), font=font(44,True))
cols=[
 ('Access control',(30,90,168),['Django authentication (login/register/reset)','Role-based permissions (4 roles + super admin)','Organization-scoped data isolation','Invitation token + expiry + email match']),
 ('Data & safety',(46,168,107),['CSRF protection and session auth','File type/size validation for uploads','No hardcoded secrets (env vars/.env)','Human review before approving AI outputs']),
 ('Runtime/config',(230,161,42),['PostgreSQL database','Redis for production Channels/WebSockets','SMTP for real email delivery','AI/STT API keys for real providers']),
]
for i,(title,color,items) in enumerate(cols):
    x=60+i*500
    rr(d,(x,130,x+450,760),18,(255,255,255),(210,225,240),2)
    rr(d,(x,130,x+450,190),18,color,None,0); d.rectangle([x,172,x+450,190], fill=color)
    d.text((x+25,y+18),title, fill=(255,255,255), font=font(28,True))
    yy=230
    for it in items:
        for j,l2 in enumerate(wrap(d,'• '+it,font(22),390)):
            d.text((x+25,yy),l2, fill=(45,60,80), font=font(22)); yy+=32
        yy+=18
d.text((60,800),'Background workers: process_transcriptions, process_ai_analysis, process_notifications.', fill=(90,60,20), font=font(22,True))
save('security.png',img)

print('assets done')


