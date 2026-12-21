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
- **Files and backup:** Google Drive, so the app relies on one ecosystem for now. OneDrive and OneNote are not planned
  at this stage. (Changed from OneDrive before Stage 5, which also moved ahead of the Document library.)
- **Drive sign-in:** Google OAuth, because app passwords don't work for Drive. It uses your own Google Cloud project in
  [Personal mode](https://support.google.com/cloud/answer/15549945), which needs no verification and has no 7-day
  expiry, but works only for the Google account that created it. Giving the app to other people needs another setup.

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

- **Reading emails:** each imported email is turned into readable text. HTML is converted, and quoted earlier messages ("On … wrote:") are cut off, so a reply is judged by what's new in it.
- **Rule-based classification:** emails are recognised by hiring-system senders (Greenhouse, Lever, Workday, Ashby and 20 more), job boards and wording. Each email is sorted as a receipt, rejection, interview invite, scheduling, follow-up or request (reminders, requests for information or documents, check-ins: attached to the application without changing its stage), offer, recruiter outreach, feedback or not job-related, and the company and role are read from the subject and first lines. Rejections are checked before receipts. Job alerts and newsletters are ignored.
- **Local AI (Ollama, ~8B model):** a fallback on the compute device for emails the rules don't recognise. It talks only to Ollama on localhost and refuses any other address, and its output is constrained to a JSON schema. If the rules and the AI disagree, the email goes to review showing both opinions. On a light device, or with local AI off or not running, unrecognised emails go straight to review.
- **Matching:** an email is matched to an application by its Gmail thread, then by company (and role). A receipt with no match creates an application in Acknowledged; recruiter outreach creates one in Approached. Emails are processed oldest first, so stages move in the order things happened.
- **Automatic moves:** stages only move forward automatically: receipt → Acknowledged, first invite → Screening, next invite → Interviewing, offer → Offer, rejection → Rejected. An older email never moves anything back. An email from the company also resets the ghosting timer, and it undoes a "Ghosted" that its date proves wrong.
- **Review queue:** anything uncertain lands here, with the reason the app wasn't sure. That includes low confidence, several matching applications, no matching application, reopening a closed or paused application, a rejection once you have an offer or have accepted one, and an email with both an offer and a refusal (or a refusal only about terms, like salary), which always need you. You confirm or correct the type, the application (or create one) and the stage. "Treat similar emails from this sender the same way" saves a rule that's applied to future emails and to the rest of the queue.
- **Application timeline:** shows the emails behind each application, with "Open in Gmail ↗" and "Wrong? Send to review". The latter undoes the automatic stage change if it's still the latest.
- **Merging duplicates:** the Applications screen shows "N possible duplicates" (same Gmail thread, same company and role, or same company with an unknown role) and walks you through them. **Merge with…** on any application does the same by hand. Merging combines the stage history (in date order, with repeated or backward steps hidden, not deleted), notes and emails. It fills in missing details, and lets you choose the company and role name. The other company spelling is remembered, so later emails under it go to the merged application instead of creating a new one. "Not the same" stops a pair being suggested again. A copy of each merged-away application is kept.
- **Settings → Local AI:** turn it on or off, choose the model, and check whether Ollama is running.

**Before you start (optional, for local AI on the workstation)**

```sh
curl -fsSL https://ollama.com/install.sh | sh   # installs Ollama as a local service
ollama pull llama3.1:8b                          # ~5 GB, once
```

Then **Settings → Local AI → Check Ollama** should say *Ready*. Without Ollama everything still works; more emails go to the review queue.

**How you validate**

Run `make dev`. Emails already imported in Stage 2 are processed at launch, and new ones after each Gmail check (or click **Sort N new emails** on the Review queue).

- [ ] The Applications list fills in from your emails. Compare it against what you know you applied to. Open a few and check the emails on their timeline.
- [ ] Check a sample of 30 emails, then tally correct / wrong / sent to review. The target is ≥90% correct or sent to review, with no wrong automatic moves backwards. Use **Wrong? Send to review** on anything wrong.
- [ ] In the Review queue, correct an email and tick **Treat similar emails from this sender the same way**. The application updates, and a similar email from that sender later is handled without asking (its timeline entry says "sorted by your rule").
- [ ] Applications → **Review** the possible duplicates and merge them. The merged application's timeline shows both histories and all emails, in order. Also try **Merge with…** on a duplicate it didn't suggest. Then **Check now** in Connections: a new email for that job joins the merged application instead of creating a new one.
- [ ] No network traffic goes anywhere except Gmail and localhost. Check with `ss -tp | grep -v 127.0.0.1` while the app runs: only `imap.gmail.com:993` should appear.
- [ ] Optional: stop Ollama (`sudo systemctl stop ollama`). Unrecognised emails go to review, saying the local AI isn't running.

## Stage 4: Dashboard & analytics
*Part of M2.*

**What's built**

- **Dashboard:** funnel, conversion rates with confidence ranges, time to first reply, ghosting rate, and weekly volume.
  It also shows the reply rate of each week's applications and the rejection rate (§3.4a of the design).
- **Breakdowns:** by channel and by referral (referral vs cold, with the probability that referrals do better).
- **Inbound funnel:** recruiter approaches, kept separate from outbound applications. An application is inbound if its
  channel is Recruiter or it started in Approached. So "Applications sent" is lower than "applied" on the Applications
  screen, which counts both.
- **Sample-size warnings:** small samples are shown as low confidence: under 5 is marked "low confidence", 5–9 "small
  sample", and both are greyed. "Biggest drop" only judges steps that at least 5 applications got to, up to Offer.
- **Unknown dates:** when a reply is the first sign of an application, its date applied is only a copy of the reply's
  date. Such applications count in every rate, but not in the weekly chart, "this week" or days to reply.
- **Definitions:** "How these numbers are counted" at the bottom of the Dashboard gives each rule. A reply is Screening
  or further, or a rejection, hold or closed position. A receipt is not a reply, and Ghosted is no reply.

**How you validate**

To validate on sample data without touching your own, use the throwaway data folder. Quit `make dev` first: both use
port 1420. (`make dev` always opens your real data folder.)

```sh
make seed DATA="$PWD/.offerseer-dev"
make dev-web    # then open http://127.0.0.1:1420
```

In the CSV export, leave out the rows with channel `recruiter` (and any that started in Approached), then follow "How
these numbers are counted". The export has no history, so it can't show a reply that was followed by reopening or
another stage change (say, Rejected → Applied): the Dashboard's response and rejection counts can then be higher than
the spreadsheet's.

- [ ] Export the applications to CSV, work out 3–4 rates yourself in a spreadsheet, and compare them with the dashboard.
- [ ] Segments with fewer than 5 applications are visibly marked as low confidence.
- [ ] The dashboard's "Biggest drop" matches what the funnel shows.

## Stage 5: Google Drive & encrypted backup
*Parts of M3 and M6.*

**Before you start**

- [ ] Create a Google Cloud project in Personal mode, signed in as the account whose Drive you'll use. The mode can't be
      changed later, and an existing project can't be switched to it.
- [ ] Enable the Google Drive API and get an OAuth client for a desktop app. Both devices use this same client.
      Keep its ID and secret out of git.

**What's built**

- **Google sign-in:** Connections → Google Drive, as in the mockups, in your browser (OAuth with PKCE, returning to 127.0.0.1). The client
  secret and token are kept in the OS keyring. Gmail keeps its app password, so either connection works without the
  other. A setup guide is added next to GMAIL_SETUP.md.
- **Permissions:** only these two:
  - `drive.readonly`, to follow folders. Google lets the app read all of Drive with it, so the app itself limits what
    it stores to the folders you pick. The narrower `drive.file` can't replace it: picking a folder with that isn't
    reported to give access to the files inside.
  - `drive.file`, to write backups. It can change only files the app created or was explicitly given.
- **Folder sync:** you pick folders in the app, and they and their subfolders are followed through the Drive changes
  API, including renames, moves and deletions. Files are indexed by name and stay in Drive until they're opened. The
  backup folder is never indexed.
- **Google Docs, Sheets and Slides:** exported when opened. Google limits exports to 10 MB, so larger ones open in the
  browser instead.
- **Synced files list:** on the Drive card in Connections, until the Document library arrives in Stage 6.
- **Broken connection:** expired or revoked access shows the same banner and badge as Gmail. Reconnecting with a
  different Google account is refused.
- **Encrypted backup:** **Back up now** puts an age-encrypted snapshot of the database and stored files in a visible
  `OfferSeer` folder in My Drive, and prunes old snapshots, as Drive shares its storage with Gmail. Automatic backup on
  close comes in Stage 12.
- **Privacy wording:** texts that will stop being true with backups are corrected: "Upload your emails anywhere" under
  "never" in Gmail setup, "Email text never leaves the device" in Settings, and the Gmail guide and README.
- **Restore:** a recovery phrase is set up in the app. An empty data folder offers to restore, and never replaces or
  prunes existing backups.

**How you validate**

- [ ] Connect Google Drive and pick your interview and resume folders. Their files, including those in subfolders,
      appear in the synced files list, and nothing from outside them does.
- [ ] Add, rename and move a file out of a picked folder. The list follows after the next sync.
- [ ] Open a PDF and a Google Doc from the list.
- [ ] Remove OfferSeer's access in your Google account. The banner appears and Gmail keeps importing. Reconnect, and
      sync resumes without duplicates.
- [ ] The client secret and token are in the keyring, not in the data folder.
- [ ] Download the backup from My Drive's `OfferSeer` folder. It can't be opened without the recovery phrase.
- [ ] Quit the app, move the local data folder aside (don't delete it) and restore from the backup with the phrase.
      Applications, history, emails, settings and the list of synced files all come back.
- [ ] While the app runs, it connects only to Gmail, Google's sign-in and Drive servers, and localhost.
- [ ] Gmail setup and Settings no longer say that emails never leave the device.
- [ ] Wait 8 days and sync again: it doesn't ask you to sign in.

## Stage 6: Document library
*Part of M2.*

**What's built**

- **Uploads:** resumes, cover letters and other files, stored in the local content-addressed store.
- **Files from Drive:** the files synced in Stage 5 show up in the library with their source, and an identical upload
  isn't listed twice. Linking one to an application saves a local copy, so what you sent survives later edits in Drive.
- **Resumes:** base resumes, plus tailored copies linked to an application.
- **Library actions:** browse, search, open, "save as" and reuse. Links from applications to documents work in both directions.
  Drive files that haven't been downloaded can be found by name only.

**How you validate**

- [ ] Upload your base resume and two tailored copies, and link them to applications.
- [ ] Your Drive files appear in the library. Link one, edit it in Drive: the application still has the version you linked.
- [ ] Find a cover letter by searching for a word in its text, then "save as" a new copy for another application.
- [ ] The application detail lists its documents, and the document page lists the applications it was sent with.
- [ ] Back up and restore again: uploads, linked copies and their links come back.

## Stage 7: Two devices
*M2b.*

**What's built**

- **Pairing:** the workstation and the Surface are paired. Each signs in to the same Google account.
- **Single-writer hand-off:** a lease plus snapshots, passed through Google Drive and encrypted. Taking over the lease is explicit, and the other device opens read-only.
- **Lazy downloads:** files are downloaded on the Surface only when opened.
- **Result bundles:** the workstation's AI results are passed to the Surface.
- **Sync status:** the Connections screen shows which device holds the lease and when it last uploaded.
- **To settle first:** how two devices taking the lease at the same moment are detected. Drive allows several files with
  the same name, and its v3 upload reference documents no "write only if unchanged" option.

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
