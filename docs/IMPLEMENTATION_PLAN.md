# OfferSeer implementation plan

This plan splits the delivery plan in [DESIGN.md §4](DESIGN.md#4-delivery-plan) into stages you can validate one at a time.

Every stage works the same way:

- It lands as **one PR** against `main`, from a branch named `stage-N-<name>`.
- Work on the next stage starts only after you have validated the current one and merged it.
- Each PR description repeats the stage's checklist, so you can validate from the PR alone.
- The app keeps working at the end of every stage, and stages only add to it. Data you enter in one stage survives into later ones through database migrations.
- Automated tests run on every PR. The checklist below covers what you check by hand.

Assumed decisions, from [DESIGN.md §5](DESIGN.md#5-open-decisions--risks):

- **Shell:** Go (Wails v2) with a React/TypeScript UI and a Python sidecar. (Changed from Tauri/Rust during Stage 0.)
- **Gmail:** IMAP with an App Password. Google sign-in (OAuth) is a fallback, built later only if it turns out to be needed.

Stage 0 starts once you confirm or change these.

---

## Stage 0: Skeleton
*Part of M0.*

**What's built**

- **Repo layout:** `app/` (Go shell with Wails; React UI in `app/frontend/`), `core/` (Python core: FastAPI on 127.0.0.1 with a per-launch token), `worker/` (empty for now), `docs/`.
- **Database:** SQLite with migrations, ULID ids and `updated_at`.
- **Encrypted storage:** secrets are kept in the OS keyring.
- **Device profile:** detected automatically. *Compute* is the workstation (GPU found); *light* is the Surface.
- **Shell:** the sidebar from the mockups, with every screen as an empty placeholder, plus the stage colour code as shared UI tokens.
- **CI:** lint and tests for Python and TypeScript, plus Linux and Windows builds.

**How you validate**

- [ ] `make dev` opens the app on your Linux workstation. The sidebar has all 8 entries, and Settings shows the device profile as "compute".
- [ ] The Windows installer from the PR's CI run (artifact **OfferSeer-Windows**) installs without admin rights, and opens on the Surface, which shows as "light". Note any antivirus warning (risk 9).
- [ ] Closing the app also stops the Python process (check Task Manager / `ps`).
- [ ] The data folder location is shown in Settings, and its contents are only on your disk.

## Stage 1: Manual tracker
*Part of M1/M2. You can use the app for real from here.*

**What's built**

- **Data model:** applications, companies, contacts and the timeline.
- **State machine:** all 14 states and the transition rules from DESIGN.md §3.4a, enforced in the core with unit tests.
- **Add / edit form:** role, company, channel, referral, recruiter (in-house or agency), job link and notes.
- **Applications screen** as mocked:
  - funnel widget with "In this stage now" / "Reached this stage"
  - stage, channel and date filters, plus search
  - table with stage chips
- **Detail panel:** timeline, stage changes, reopen and withdraw.
- **Ghosting:** after 30 days with no reply following the application, or 14 days after an interview (both configurable).

**How you validate**

- [ ] Run `make seed` (adds the 70 sample applications to your data folder), then `make dev`. The Applications funnel shows the mockup's numbers: Applied 64 reached, Acknowledged 41, Screening 13, Interviewing 9, Final round 3, Offer 1; Ghosted 29, Rejected 11.
- [ ] Click funnel stages, the off-funnel chips, "Reached this stage", search and the channel and date filters: the table follows, and Clear filters resets it.
- [ ] Add 5–10 of your real applications by hand, with different channels and stages, including an agency recruiter who hasn't named the employer. `make unseed` then removes only the sample ones; yours stay.
- [ ] Each state only offers the moves the state diagram allows: withdrawing from any active or paused stage, and reopening from every closed state. "Fix a mistake…" can undo a wrong move.
- [ ] Funnel counts match your table. Clicking a stage filters the table.
- [ ] Back-dating an application past 30 days with no reply marks it as Ghosted. Changing the days in Settings → Ghosting takes effect.
- [ ] Export CSV opens a "Save as" dialog and the file opens in a spreadsheet.
- [ ] Restart the app: everything is still there.

## Stage 2: Gmail connection
*Part of M1.*

**What's built**

- **Setup flow:** Connections → Connect Gmail. You paste an app password, and the app signs in to test it. Then you choose import rules (hiring systems, subject keywords, a Gmail label, skip Promotions/Social, a start date, or your own Gmail search) and check them with a live preview.
- **Read-only import:** the mailbox is opened with IMAP `EXAMINE` and messages are fetched with `BODY.PEEK`, so nothing is marked as read. No command that changes the mailbox exists in the code. Only matching emails are downloaded. The originals go to `blobs/` in the data folder (mode 0600); sender, subject, date, Gmail thread id and labels go to the database.
- **App password:** kept only in the OS keyring (GNOME Keyring or Windows Credential Manager), under `OfferSeer / gmail:<address>`. Without a secure keyring, the app refuses to connect.
- **Connections screen:** connected, importing (with progress), needs-reconnecting (with "Still works / Paused") and disconnected states. Also: check now, edit rules, disconnect (forgets the password and keeps the emails), the reconnect dialog, and the connection history.
- **Broken connection:** after 3 failed sign-ins in a row, the app stops trying (so Google doesn't lock the account). It then shows a banner on every screen and a badge on Connections. Network errors are simply retried at the next check.
- **Sync schedule:** runs at launch, every 15 minutes while the app is open, and on "Check now". It is incremental: it uses the IMAP UID high-water mark, deduplicates by Gmail message id, and never imports the same email twice, even after rule changes.

**How you validate**

Run `make dev`, open **Connections**. Google account preparation and troubleshooting: [GMAIL_SETUP.md](GMAIL_SETUP.md).

- [ ] Click **Connect Gmail**. Use the "Open Google app passwords ↗" link to create an app password named "OfferSeer", then paste it. A wrong password shows Google's answer in plain words.
- [ ] Step 2: **Preview** shows a count and the newest matching emails you'd expect. Try the label rule or **Advanced** search, then **Start importing**. The Connections card shows progress, then the imported count.
- [ ] In Gmail, emails that were unread before the import are **still unread**.
- [ ] The app password is in the keyring, not in any file: `grep -r "<first 4 letters of the app password>" ~/.local/share/OfferSeer` finds nothing, and `secret-tool search service OfferSeer` (Linux) shows it.
- [ ] Send yourself an email matching the rules (e.g. subject "Interview"). **Check now** imports it, and the count goes up by 1. Clicking again adds nothing.
- [ ] Revoke the app password in your Google account. Click **Check now** 3 times: a red banner appears on every screen. **Fix now** → paste a new app password, and the banner disappears. Emails that arrived in between are imported.
- [ ] **Disconnect**: the keyring entry is gone and the imported count stays.

## Stage 3: Emails → applications
*Rest of M1.*

**What's built**

- **Rule-based classification:** ATS templates (Greenhouse, Lever, Workday and others), with each email sorted as a receipt, rejection, interview invite, scheduling, recruiter outreach or offer.
- **Local LLM (Ollama, ~8B model):** a fallback on the workstation for emails the rules don't recognise.
- **Matching:** emails are matched to applications. A receipt creates an application in Acknowledged; a recruiter email creates one in Approached.
- **Automatic moves:** stages only move forward automatically. Reopening by email always goes to the review queue.
- **Review queue:** confirm or correct, with the reason the app wasn't sure. Your corrections become new rules.
- **On the Surface (light profile):** emails the rules can't handle wait in the review queue, or until the workstation processes them in Stage 7.

**How you validate**

- [ ] After importing your inbox, the Applications list is built automatically. Compare it against what you know you applied to.
- [ ] Check a sample of 30 emails, then tally correct / wrong / sent to review. The target is ≥90% correct or sent to review, with no wrong automatic moves backwards.
- [ ] Correcting an email in the review queue updates the application, and a similar email arriving later is handled correctly.
- [ ] No network traffic goes anywhere except Gmail and localhost. Check with `ss -tp` or a firewall log.

## Stage 4: Dashboard & analytics
*Part of M2.*

**What's built**

- **Dashboard:** funnel, conversion rates with confidence ranges, time to first reply, ghosting rate, and weekly volume.
- **Breakdowns:** by channel and by referral.
- **Inbound funnel:** recruiter approaches, kept separate from outbound applications.
- **Sample-size warnings:** small samples are shown as low confidence.

**How you validate**

- [ ] Export the applications to CSV, work out 3–4 rates yourself in a spreadsheet, and compare them with the dashboard.
- [ ] Segments with fewer than 5 applications are visibly marked as low confidence.
- [ ] The dashboard's "Biggest drop" matches what the funnel shows.

## Stage 5: Document library
*Part of M2.*

**What's built**

- **Uploads:** resumes, cover letters and other files, stored in the local content-addressed store.
- **Resumes:** base resumes, plus tailored copies linked to an application.
- **Library actions:** browse, search, open, "save as" and reuse. Links from applications to documents work in both directions.

**How you validate**

- [ ] Upload your base resume and two tailored copies, and link them to applications.
- [ ] Find a cover letter by searching for a word in its text, then "save as" a new copy for another application.
- [ ] The application detail lists its documents, and the document page lists the applications it was sent with.

## Stage 6: OneDrive, OneNote & encrypted backup
*Parts of M3 and M6.*

**What's built**

- **Microsoft sign-in (MSAL):** Connections → Microsoft, as in the mockups. It asks only for `Files.Read`, `Notes.Read` and `Files.ReadWrite.AppFolder`.
- **Folder sync:** you pick OneDrive folders, which are synced by delta query. Files are indexed and stay in OneDrive until they're opened.
- **OneNote:** the sections you pick are imported as notes.
- **Encrypted backup:** age-encrypted snapshots go to the OneDrive app folder. A recovery phrase is set up in the app, and restore is tested.

**How you validate**

- [ ] Connect OneDrive and pick your interview and resume folders. The files appear in the library.
- [ ] The backup file in OneDrive's `Apps/OfferSeer` folder can't be opened without the recovery phrase.
- [ ] Wipe the local data folder and restore from the backup: everything comes back.

## Stage 7: Two devices
*M2b.*

**What's built**

- **Pairing:** the workstation and the Surface are paired.
- **Single-writer hand-off:** a lease plus snapshots. Taking over the lease is explicit, and the other device opens read-only.
- **Lazy downloads:** files are downloaded on the Surface only when opened.
- **Result bundles:** the workstation's AI results are passed to the Surface.
- **Sync status:** the Connections screen shows which device holds the lease and when it last uploaded.

**How you validate**

- [ ] Work on the workstation, close the app, then open it on the Surface. Your latest changes are there.
- [ ] Open the app on both devices. The second one opens read-only and offers "take over".
- [ ] Unplug the network on the Surface and open the app. It works read-only and says why.

## Stage 8: Job descriptions & tailoring
*Rest of M3.*

**What's built**

- **Capturing job descriptions:** from a URL, pasted text, a PDF or an email.
- **Skill extraction:** skills and requirements are extracted with the local LLM.
- **Requirements coverage:** coverage for a resume against a job description, before and after tailoring.
- **Tailor for this job:** creates a copy, lets you edit it in Word and picks up your changes.
- **Diffs and bullet stats:** a diff against the base resume, plus per-bullet stats with "add to base" / "consider removing" suggestions.

**How you validate**

- [ ] Capture 3 job descriptions in different ways. The extracted requirements look right to you.
- [ ] Tailor a resume for one of them. Coverage goes up, and the diff shows exactly your edits.

## Stage 9: Interviews
*M4.*

**What's built**

- **Transcription:** faster-whisper plus speaker diarization on the workstation, or import of VTT transcripts from Teams/Zoom.
- **Interview breakdown:** questions and answers are split out, scored against a rubric, and feedback is extracted.
- **Interview screen:** as mocked, with manual fix-up of speakers.

**How you validate**

- [ ] Transcribe one real recording. Note the speed (target: about 1 hour of audio in under 10 minutes on the RTX 3080) and how often speakers are wrong.
- [ ] The questions and your answers are split correctly in at least 8 out of 10 cases.

## Stage 10: Privacy & AI
*Part of M5.*

**What's built**

- **Cloud AI on request:** starts from where you are in the app, with a preview of exactly what would be sent and what's hidden. Nothing is sent without your confirmation.
- **Call log:** every call is linked to its application, item and result.
- **Privacy & AI screen:** as mocked.

**How you validate**

- [ ] Send one item to cloud AI. The preview matches what was sent, and the log entry links back to the application and the result.
- [ ] With cloud AI turned off, no request to any AI provider is made (check with a firewall log).

## Stage 11: Skill gaps & coaching
*Rest of M5.*

**What's built**

- **Profile:** your skills and evidence, built from resumes and interviews.
- **Gap scoring:** gaps are scored across job descriptions, interview feedback and rejections.
- **Skill gaps screen:** as mocked, with a coaching plan and links to interviews and applications.

**How you validate**

- [ ] The top 5 gaps look plausible to you, and each one links to the job descriptions or interviews behind it.

## Stage 12: Hardening & release
*M6.*

**What's built**

- **Export and wipe:** export to CSV/JSON and "wipe everything".
- **Packaging:** packages for both devices, with code signing if needed. Includes auto-backup on close.
- **Reliability:** a performance pass on the Surface, and crash and error reporting to a local log only.

**How you validate**

- [ ] Use the app daily for a week on both devices, and note any problem in the review list.
- [ ] Export, wipe and restore all work.
