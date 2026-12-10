# Manual Testing Guide - Meeting Intelligence

Use an isolated/staging environment and test data. Do not use real paid API calls unless explicitly authorized.

## 1. Accounts & Organization
1. Register a new user (org admin flow) and confirm activation email is generated/sent.
2. Activate account via link; log in; log out.
3. Request password reset; complete reset; log in.
4. Update profile and notification settings.
5. As org admin, open organization page: verify member list, role display, active status.
6. Invite member by email; verify pending invitation, expiry, revoke.
7. Accept invitation as invited email user; verify role + membership + audit log entry.
8. Negative: try to access another org's organization page/member actions (should be denied).

## 2. Meetings
1. Create meeting (title/date/start/end/location/status).
2. Edit meeting; change status to cancelled and back.
3. Add participants; remove participant.
4. Upload audio (mp3/wav/m4a) and transcript (txt/docx/pdf) within size limits.
5. Download files as authorized user; delete file as manager/creator.
6. Search/filter meeting list by title/status/date.
7. Open calendar month/week/day views; verify links and filters.
8. Negative: other-org user cannot view/edit/delete/download meeting/files.

## 3. Transcription (mocked provider recommended)
1. On meeting detail, create transcription job for audio.
2. Run `python manage.py process_transcriptions --once`.
3. Verify transcript record, segments, timestamps (if provided), status.
4. Trigger failure (invalid provider config/mock failure) and retry job.
5. Manually assign speaker/correct segment; save.
6. Confirm no invented speakers/timestamps appear.

## 4. AI Analysis (mocked provider recommended)
1. Submit transcript for AI analysis.
2. Run `python manage.py process_ai_analysis --once`.
3. Verify summary/topics/key points/decisions/action items/evidence refs.
4. Test invalid provider response/timeout path; retry failed job.
5. Review decisions/action items: approve/reject.
6. Confirm unapproved items are not operational tasks.

## 5. Tasks
1. Convert an approved action item to task (once only).
2. Create manual task; assign to org member; set due date/priority.
3. Change status (todo -> in_progress -> completed).
4. Add comment/blocker.
5. Verify overdue/due-soon behavior.
6. Negative: duplicate conversion blocked; other-org/non-member access denied.

## 6. Notifications & Real-time
1. Trigger task assignment/status/comment/completion and meeting create/update.
2. Verify notification list shows records; mark one read; mark all read; delete.
3. Run `python manage.py process_notifications --once` for due-soon/overdue/meeting reminders.
4. With two browser sessions (same user), confirm bell/toast updates without refresh.
5. Negative: unauthenticated WS `/ws/notifications/` rejected; user does not receive other user's notifications.

## 7. Reports
1. Generate/download meeting PDF.
2. Generate/download meeting DOCX.
3. Verify contents (meeting metadata, summary/decisions/tasks as available).
4. Negative: unauthorized/other-org user cannot download.

## 8. End-to-End (mocked)
1. Create meeting + participants.
2. Upload test audio.
3. Create/process transcription job.
4. Run/process AI analysis.
5. Approve one action item; convert to task.
6. Assign task; verify notification.
7. Update task status.
8. Generate PDF and DOCX.

## Evidence to capture
- Test date/time, tester, environment.
- Commands run and outputs.
- Screenshots for UI flows.
- Any defects with severity and reproduction steps.
