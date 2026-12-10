# Presentation Content — Meeting Intelligence User Guide

**File:** `Meeting_Intelligence_User_Guide.pptx`  
**Title:** MEETING INTELLIGENCE  
**Subtitle:** Transforming Meetings into Decisions, Actions and Results  
**Slides:** 30  
**Audience:** potential customers, new users, organizations, management/team members  
**Style:** modern corporate tech (navy/blue/cyan), visual workflow diagrams, minimal text, speaker notes on every slide.

## Slide-by-Slide Outline

1. **Cover (visual)** — Meeting Intelligence title, value proposition, 4-step visual (Capture, Analyze, Review, Act).
2. **What Is Meeting Intelligence?** — Product definition; meeting-to-action workflow; org-scoped platform; notifications/reports.
3. **Why Organizations Need It** — Pain points: lost details, manual minutes, weak follow-up, low visibility.
4. **Problems with Traditional Meetings** — Information loss, no single source of truth, unclear ownership, slow follow-up, poor traceability.
5. **Our Solution: End-to-End Meeting Workflow (diagram)** — Meeting -> upload -> transcription -> AI analysis -> human review -> tasks -> reports/notifications.
6. **Who Uses the System?** — Super Admin, Organization Admin, Manager, Member; typical teams.
7. **User Roles and Permissions (diagram)** — Responsibilities/access by role; org-scoped + server-side enforcement.
8. **Platform Overview and Dashboard (visual)** — Illustrative dashboard overview (metrics/charts/date range, role-aware visibility).
9. **Account Access and Organization Setup** — Register/activate/login/reset/profile/settings/org setup.
10. **Organization Invitations and Team Collaboration** — Invite flow, token/expiry/email match, states, manual link fallback, audit log.
11. **Creating and Managing Meetings** — Create/edit/statuses/list filters/calendar/detail.
12. **Managing Meeting Participants** — Add/remove participants, context, speaker mapping link, notifications.
13. **Audio Upload and Transcription Workflow** — Supported files, validation, async job, statuses, retry, worker/provider dependency.
14. **Understanding Transcripts and Speakers** — Segments/timestamps, manual edits, speaker assignment, no invented diarization.
15. **AI-Powered Meeting Analysis (diagram)** — Summary/decisions/action items/evidence; validation; human review.
16. **Meeting Summaries and Key Insights** — Summary contents, unresolved questions, review before approval.
17. **Decisions and Action Items** — Extracted items, confidence/evidence, traceability, approval gate.
18. **Human Review and Approval** — Approve/reject, reviewer/timestamp, edit before approval, convert approved action items to tasks.
19. **Task Assignment and Management (visual)** — Manual/approved-action-item tasks, assignee/due/priority/status, comments/blockers/activity.
20. **Notifications and Real-Time Updates** — In-app DB notifications, bell/toasts, WebSocket `/ws/notifications/`, reminders/dedupe/preferences.
21. **Reports and Document Exports** — PDF/DOCX meeting reports, permission-controlled downloads.
22. **Practical Example (End-to-End)** — Scenario from meeting creation to transcript/analysis/task/report.
23. **Benefits for Employees and Teams** — Less manual notes, clarity, traceability, My Tasks, notifications, collaboration.
24. **Benefits for Managers and Organizations** — Accountability, visibility, faster execution, knowledge base, governance.
25. **Security, Roles and Access Control (diagram)** — Auth/roles/org isolation/invite security/CSRF/file validation/env secrets.
26. **Current Capabilities and Limitations** — Implemented vs config-dependent vs limitations (honest/verified).
27. **Getting Started (Quick User Guide)** — Step-by-step onboarding and first workflow.
28. **Frequently Asked Questions** — Review AI, pending jobs, Redis/ASGI, org isolation, file types, support.
29. **Conclusion** — Value recap and pilot call to action.
30. **Project Information** — Modules, commands, generated docs, deployment/security note.

## Speaker Notes
- Speaker notes are included on **every slide** (30/30) with presentation cues and user instructions where relevant.

## Visual Assets Used
- `assets/cover.png` (cover visual)
- `assets/workflow.png` (end-to-end workflow diagram)
- `assets/roles.png` (roles/permissions diagram)
- `assets/dashboard_mock.png` (illustrative UI overview based on implemented dashboard metrics/layout)
- `assets/ai_analysis.png` (AI analysis/evidence diagram)
- `assets/tasks_notifications.png` (tasks/notifications visual)
- `assets/security.png` (security/deployment essentials diagram)

All assets are original diagrams/visuals generated for this presentation (no fabricated live-application screenshots).
