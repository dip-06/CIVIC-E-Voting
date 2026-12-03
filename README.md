# CIVIC E-Voting — Operations Runbook
 
Quick reference for commands used repeatedly during development and demo
prep. Keep this file in the project root (`paradigmShift\RUNBOOK.md`).
 
---
 
## 1. Start the server
 
Every new PowerShell window loses its environment variables, so these three
lines must be run together, in order, **every time** you open a fresh
terminal to start uvicorn.
 
```powershell
$env:DATABASE_URL = "postgresql://postgres:[YOUR_PASSWORD]@db.xxxxxxxxxxxx.supabase.co:5432/postgres"
$env:ADMIN_ACCOUNTS = "admin@example.edu=Election Administrator"
$env:ADMIN_API_KEY = "demo-secret"
.\venv\Scripts\python.exe -m uvicorn app.main:app --reload
```
 
> Replace the bracketed password and admin email with your real values.
> Never paste the real connection string into chat, a commit, or a
> screenshot — treat it as a secret the same way as a password.
 
Open the app at: `http://127.0.0.1:8000/ui/`
Open the API docs at: `http://127.0.0.1:8000/docs`
 
---
 
## 2. Full clean reset (wipe all test data, keep the schema)
 
Use this whenever test votes/candidates need to be cleared out but you
want to keep the same database and tables. Run in the Supabase SQL editor.
 
```sql
truncate table ledger_entries restart identity;
delete from spent_tokens;
delete from published_roots;
delete from published_results;
delete from candidate_profiles;
update voters set has_claimed_token = false, token_hash = null, has_voted = false, used_at = null;
delete from portal_settings where key = 'nominations_open';
```
 
Then also clear the election key so nominations can reopen:
 
```powershell
Remove-Item "C:\Users\maina\OneDrive\Desktop\vs code\paradigmShift\tally_public_key.json" -ErrorAction SilentlyContinue
Remove-Item "C:\Users\maina\OneDrive\Desktop\vs code\paradigmShift\scripts\shares\*.json" -ErrorAction SilentlyContinue
```
 
**Rule of thumb:** always check the ledger is actually empty before
deleting the key file, since deleting it makes any already-cast ballots
permanently undecryptable:
 
```sql
SELECT count(*) FROM ledger_entries;
```
If this is `0`, it's safe to delete the key file above. If it's not `0`,
either keep the key and don't delete it, or accept that those votes are
being discarded as test data.
 
---
 
## 3. Full schema wipe (only if columns/tables changed)
 
`Base.metadata.create_all()` never alters existing tables — it only
creates missing ones. If you've added or renamed a column in `models.py`
or `portal_models.py`, drop the affected tables and let the server
recreate them on next startup.
 
```sql
DROP TABLE IF EXISTS voters, otp_codes, ledger_entries, published_roots,
  spent_tokens, candidates, candidate_profiles, voter_profiles,
  published_results, portal_settings CASCADE;
```
 
Then restart uvicorn — the tables are recreated automatically, empty.
 
> This deletes everything. Only run it when you're fine losing all
> current voters, candidates, and ballots (normal during development,
> never during a live demo).
 
---
 
## 4. Checking what's actually in the database
 
```sql
-- how many ballots exist
SELECT count(*) FROM ledger_entries;
 
-- when each ballot was cast (useful for spotting ballots cast under an old key)
SELECT sequence, created_at FROM ledger_entries ORDER BY sequence;
 
-- confirm anonymity: no voter_id column should exist here at all
SELECT * FROM spent_tokens LIMIT 5;
 
-- confirm a voter's own state
SELECT email, has_claimed_token, has_voted FROM voters WHERE email = 'test@example.edu';
```
 
---
 
## 5. Admin: reopening nominations
 
Nominations are controlled by two independent things — know which one is
actually blocking you before you try to fix it:
 
| Blocker | How to check | How to clear |
|---|---|---|
| `tally_public_key.json` exists (ballot finalised) | `Test-Path "...\paradigmShift\tally_public_key.json"` | Delete the file (only if ledger is empty — see §2) |
| `portal_settings.nominations_open = '0'` (admin toggle is off) | `SELECT * FROM portal_settings WHERE key='nominations_open';` | `UPDATE portal_settings SET value='1' WHERE key='nominations_open';` or use the admin panel toggle |
 
The key-file check always wins — even if the toggle says "open," a
finalised ballot still blocks new candidates.
 
---
 
## 6. Common test scripts
 
```powershell
# Stage 5 — anonymous voting flow, Python demo
.\venv\Scripts\python.exe scripts\demo_voter_flow.py
 
# Stage 6 — Paillier/Shamir math check, no server needed
.\venv\Scripts\python.exe scripts\test_tally_math.py
 
# Stage 6 — one-time key ceremony (legacy path; the admin panel now does this in-browser instead)
$names = Invoke-RestMethod http://127.0.0.1:8000/portal/candidate-names
.\venv\Scripts\python.exe scripts\setup_election_keys.py --candidates $names
 
# Tally + publish from the terminal (legacy path; the admin panel's "Run tally" button now does this)
$env:ADMIN_API_KEY = "demo-secret"
.\venv\Scripts\python.exe scripts\committee_decrypt.py --publish
```
 
---
 
## 7. Port / stale server issues
 
If you get a 404 on a route you know exists, or the server seems to be
running old code, an earlier uvicorn process is probably still bound to
the port.
 
```powershell
netstat -ano | findstr :8000
taskkill /PID <pid> /F
```
Repeat until `netstat` prints nothing for that port, then restart uvicorn
from the project root (not from inside `app\` or `scripts\`).
 
---
 
## 8. Security reminders
 
- Treat the Supabase database password as a secret at all times. If it's
  ever pasted into chat, a screenshot, or a public place, rotate it
  immediately: Supabase → Project Settings → Database → Reset database
  password.
- Never commit `.env`, `*.pem`, or the `keys\`/`scripts\shares\` folders.
  Confirm `.gitignore` covers them before your first commit.
- `ADMIN_API_KEY` and `ADMIN_ACCOUNTS` are also secrets in the sense that
  anyone who knows them can publish results or approve candidates —
  don't paste them into chat either.
 
---
 
## 9. Election day order of operations
 
1. Candidates register (`/portal/candidate-profile`) while nominations are open.
2. Admin finalises the ballot (`/portal/admin/finalize`) — generates the
   election key in the admin's browser, downloads committee share files,
   permanently fixes the candidate list.
3. Voters register (OTP → profile) and cast votes.
4. Admin (or any 3-of-5 committee members) runs the tally — either via
   the admin panel's "Run tally" button with the downloaded share files,
   or `committee_decrypt.py --publish` from the terminal.
5. Results appear on the Audit page and in each candidate's portal.
 
Once step 2 has happened, nominations cannot reopen without discarding
the election key (and any votes already cast against it — see §2).
 