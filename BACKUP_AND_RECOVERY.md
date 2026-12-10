# Backup and Recovery (PostgreSQL + Media)

This guide documents backup/restore procedures for the Meeting Intelligence project. It does **not** automate deletion of backups. Define and apply a retention policy manually/with your infrastructure tooling.

## Scope
- **Database**: PostgreSQL (pg_dump / pg_restore or psql)
- **Media files**: uploaded meeting audio/documents under media/
- **Secrets**: .env is not backed up by these commands; store secrets in a secure secret manager.

## Safety rules
- Do not store database passwords directly in scripts or commit them to Git.
- Use PGPASSWORD only as a temporary process env var, or preferably .pgpass (Linux) / pgpass.conf (Windows) with restricted permissions.
- Run backups during low-traffic windows when possible.
- Verify every backup by test restore.
- Keep backups encrypted and access-controlled.

## 1. Prepare backup location
### Windows PowerShell
`powershell
 = "C:\backups\meeting_intelligence"
New-Item -ItemType Directory -Force -Path  | Out-Null
 = Get-Date -Format "yyyyMMdd_HHmmss"
`

### Linux
`ash
BACKUP_ROOT=/var/backups/meeting_intelligence
mkdir -p ""
STAMP=$(date +"%Y%m%d_%H%M%S")
`

## 2. PostgreSQL backup (pg_dump)
Use the same DB name/user/host/port as your .env. Do not hardcode passwords.

### Windows PowerShell (custom format, recommended)
`powershell
# Set temporarily for this session only (prefer secure secret injection in real ops)
 = 
pg_dump 
  --host= 
  --port= 
  --username= 
  --format=custom 
  --file="\db_.dump" 
  
Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
`

### Linux (custom format)
`ash
export PGPASSWORD=""
pg_dump \
  --host="" \
  --port="" \
  --username="" \
  --format=custom \
  --file="/db_.dump" \
  ""
unset PGPASSWORD
`

Optional plain SQL backup (larger, but readable):
`ash
pg_dump -h "" -p "" -U "" -F p "" > "/db_.sql"
`

## 3. Media backup
Database backup does **not** include uploaded files. Back up media/ separately.

### Windows PowerShell
`powershell
Compress-Archive -Path "C:\Users\Dusa\Desktop\NLP\meeting\media\*" -DestinationPath "\media_.zip" -Force
`

### Linux
`ash
tar -czf "/media_.tar.gz" -C /path/to/project media
`

## 4. Restore procedure
Restore into a **clean target database** (test/staging first). Stop app/workers before restoring.

### Windows PowerShell (custom dump)
`powershell
 = 
# create empty target DB first (example)
# createdb --host= --port= --username= meeting_intelligence_restore_test
pg_restore 
  --host= 
  --port= 
  --username= 
  --dbname=meeting_intelligence_restore_test 
  --clean --if-exists 
  "\db_YYYYMMDD_HHMMSS.dump"
Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
`

### Linux
`ash
export PGPASSWORD=""
createdb -h "" -p "" -U "" meeting_intelligence_restore_test
pg_restore \
  --host="" \
  --port="" \
  --username="" \
  --dbname=meeting_intelligence_restore_test \
  --clean --if-exists \
  "/db_YYYYMMDD_HHMMSS.dump"
unset PGPASSWORD
`

### Restore plain SQL
`ash
psql -h "" -p "" -U "" -d meeting_intelligence_restore_test -f "/db_YYYYMMDD_HHMMSS.sql"
`

## 5. Restore media files
Restore media to the same project media/ path (or configured storage).

### Windows PowerShell
`powershell
Expand-Archive -Path "\media_YYYYMMDD_HHMMSS.zip" -DestinationPath "C:\Users\Dusa\Desktop\NLP\meeting\media_restored" -Force
`

### Linux
`ash
mkdir -p /path/to/project/media_restored
tar -xzf "/media_YYYYMMDD_HHMMSS.tar.gz" -C /path/to/project/media_restored
`

After verification, swap/replace the target media/ directory during a maintenance window.

## 6. Consistency and verification
1. Restore DB and media from the same backup window.
2. Point app to restore-test DB and restored media.
3. Run:
   `powershell
   python manage.py check
   python manage.py migrate
   python manage.py showmigrations
   `
4. Manually verify:
   - login works
   - organization/meeting records present
   - meeting files download
   - notifications/tasks display
5. Record backup timestamp, file names, checksum, and restore test result.

## 7. Retention policy (manual)
Do **not** auto-delete backups without an explicit approved retention policy. Example policy to document in ops runbook:
- daily backups kept 14 days
- weekly backups kept 8 weeks
- monthly backups kept 6 months
- deletion requires approved script/job and audit log

## 8. Optional management command
A custom Django management command for backups can be added only if it wraps OS tools safely (no password args, no secret logging, clear return codes). For now, use native PostgreSQL tools as documented above.
