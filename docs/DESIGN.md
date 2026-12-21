# OfferSeer — Requirements & Solution Design

Status: draft v0.1 (2026-12-14; updated 2026-12-17: Google Drive replaces OneDrive and OneNote)

## 1. Goal

A private, local-first desktop app that tracks a job search end-to-end, measures performance
(conversion rates, timing, channel effectiveness), incorporates feedback and interview
artifacts, and turns all of it into a **prioritized list of skill/experience gaps** with a
coaching plan.

## 2. Requirements

### 2.1 Clarified context

| Topic | Decision |
|---|---|
| Mail | Gmail |
| Files | Personal Google Drive, so the app relies on one ecosystem at this stage |
| Form factor | Desktop app |
| AI privacy | Local by default; cloud LLM only on explicit per-request opt-in, with redaction preview |
| Artifacts | Video/audio recordings, Teams/Zoom transcripts, notes (Google Docs/Word/Markdown), tailored resumes & cover letters, referral info, company/market insights |
| Job descriptions | Pasted URL/text (snapshotted), PDFs in a watched Google Drive folder, extracted from emails |
| Storage | Local disk; encrypted backup snapshots to Google Drive |
| Uploads | Files can be uploaded into the app and later retrieved and reused (e.g. a resume or cover letter as the base for a new application) |
| Scale | Current search, < 200 applications |
| Referrals | Referral source per application; company/market insights notes |
| Hardware | **Workstation:** Linux, RTX 3080 10 GB, 32 GB RAM, 12 cores. **Surface Pro 7:** Windows, 8 GB RAM, Intel Core ~1.5 GHz (4 cores), integrated GPU |
| Devices | Both devices are used during the job search, possibly on the same day; each must work offline and see the same data |

### 2.2 Functional requirements

**FR-1 Ingestion**
- FR-1.1 Incrementally sync job-related Gmail messages (confirmations, rejections, scheduling, recruiter conversations, feedback).
- FR-1.2 Incrementally sync a user-chosen Google Drive folder tree (recordings, transcripts, notes, resumes, JD PDFs, including Google Docs, Sheets and Slides).
- FR-1.3 Manual entry: paste JD URL/text, add application, add referral, add insight note.
- FR-1.4 Every ingested item keeps a link to its source (Gmail message id, Drive file id). Emails are copied on import. Drive files are only indexed until they're opened, processed or linked to an application, which saves a local snapshot.

**FR-2 Application tracking**
- FR-2.1 Auto-create/link applications from emails (company, role, requisition id, ATS).
- FR-2.2 Stage timeline per application, following the state machine in §3.4a: Saved or Approached (recruiter outreach) → Applied → Acknowledged → Screening → Interviewing → Final round → Offer → Accepted, plus Not pursued, Withdrawn, On hold, Ghosted (inferred after N days of silence), Rejected and Position closed.
- FR-2.3 Attributes: source channel (cold apply, referral, recruiter inbound, network), recruiter (contact, in-house or agency, whether the client is disclosed), referrer, job board, resume/cover-letter version used, seniority, location/remote, salary range.
- FR-2.4 Review queue for low-confidence auto-classifications; every auto decision is user-correctable and corrections are remembered.
- FR-2.5 The application view is the hub for one job: its timeline, the documents sent (tailored resume, cover letter), its interviews (each linking to its interview review, with weak answers flagged), and the skill gaps for this job (JD must-haves not shown, weak interview answers, feedback), each linking to the gap and its coaching plan.
- FR-2.6 Two dedicated views, always in the sidebar on every device: **Connections** (Gmail and Google Drive
  sources with status and actions, import rules, devices, backups, connection history; the same view shows
  the broken state with reconnect actions) and **Privacy & AI** (where data goes, local AI status, cloud AI
  settings and the traceable cloud AI log, export / delete your data).
- FR-2.7 Applications list filters: a **pipeline funnel** across the top (Applied → Acknowledged → Screening →
  Interviewing → Final round → Offer → Accepted) whose segments narrow with the number that reached each
  stage; each segment shows how many are in that stage now and how many reached it (with %), and clicking
  it filters the list. A switch chooses "in this stage now" or "reached this stage". States off the funnel
  are clickable counts beside it: Before applying (Saved, Approached), Paused (On hold, Ghosted), Closed
  (Rejected, Withdrawn, Position closed, Not pursued). Plus search, channel, base resume, date applied,
  role type, quick toggles (follow-up due, has an interview, has feedback), a live match count and
  "Clear filters". Counts respect the other active filters.

**FR-3 Artifact processing**
- FR-3.1 Transcribe audio/video locally with speaker diarization; import existing VTT/DOCX transcripts directly.
- FR-3.2 Parse DOCX, PDF, Markdown, exported Google Docs into text.
- FR-3.3 Link artifacts to applications (by folder convention, filename, date proximity to interview events, or manually).

**FR-4 Feedback**
- FR-4.1 Extract feedback statements from emails, notes, and transcripts.
- FR-4.2 Tag each with themes (e.g. "system design depth", "communication", "domain experience") and polarity.

**FR-5 Performance analytics**
- FR-5.1 Funnel conversion per stage, overall and segmented by channel, role type, seniority, base resume, tailoring depth / JD coverage, company size.
- FR-5.2 Timing: time-to-first-response, time-in-stage, ghost rate, response rate by weekday/time-to-apply.
- FR-5.3 Show uncertainty (confidence intervals, sample size); flag segments too small to conclude anything.
- FR-5.4 Trends over time (weekly cohorts).

**FR-6 Gap analysis & coaching**
- FR-6.1 Extract required/nice-to-have skills and experiences from each JD.
- FR-6.2 Build a candidate profile from resumes, notes, and interview answers (skill + evidence + strength).
- FR-6.3 Compute gaps: requirements frequent in target JDs, weakly evidenced in profile, and/or correlated with rejection or negative feedback.
- FR-6.4 Interview analysis: questions asked, which answers were weak (structure, specificity, metrics), talk ratio, recurring question types.
- FR-6.5 Produce a ranked gap list with evidence links and a concrete coaching plan; track gap closure over time.

**FR-7 Insights**
- FR-7.1 Company notes, salary data points, insider tips; linked to companies and applications.

**FR-8 Document library**
- FR-8.1 Upload files (drag-and-drop or file picker): resumes, cover letters, portfolios, certificates, JD PDFs, notes. The original file is stored byte-for-byte.
- FR-8.2 Browse, search (by name, tag, kind, and full text; name only for Drive files not downloaded yet), preview, open in the default app, download / "save as", copy text to clipboard.
- FR-8.3 Base + tailored model (no "v2, v3" numbering): the user keeps a few **base** resumes (e.g. "Product analytics", "BI & reporting"); every application gets its own **tailored copy**, derived from a base (or from another tailored copy). Edits to a base are tracked as revisions, but they are not the unit of analysis.
- FR-8.4 Each application records exactly which tailored copy and cover letter were sent; one tailored copy belongs to one application.
- FR-8.5 "Tailor for this job": pick a base (suggested by similarity to the job description), and the app makes a named copy and opens it in Word/LibreOffice, listing the JD must-haves the resume doesn't yet show. Saving links the copy to the application automatically; no "new version?" prompt.
- FR-8.6 Tailoring analysis: for each copy, % changed vs its base, bullets added/reworded/removed, and JD coverage before → after tailoring.
- FR-8.6a Performance: outcomes by base resume, by tailoring depth / JD coverage, and **per bullet**: resumes are split into bullets, similar wording is matched across copies, and each bullet shows how many copies used it and their reply rate. Suggestions: "add to base" for bullets that recur in tailored copies and do well; "consider removing" for weak ones. Shown with sample sizes and a confounding caveat (bullets are often added for jobs that fit better).
- FR-8.7 Files that arrive via Google Drive sync or email attachments show up in the same library (with their source noted); identical files are de-duplicated by content hash (Drive reports none for Google Docs, Sheets and Slides, so those are tracked by file id).
- FR-8.8 (later) Templates with placeholders ({{company}}, {{role}}, {{hiring_manager}}) for cover letters, and an optional draft tailored to a JD by the local LLM (or by the cloud model only on opt-in).

### 2.3 Non-functional requirements

- **NFR-1 Privacy:** no telemetry; no third-party storage; raw data never leaves the machine except (a) encrypted backup and device sync through the user's own Google Drive and (b) explicit, previewed, redacted cloud-LLM requests. All cloud calls are logged locally.
- **NFR-2 Least privilege:** mail is read-only by use. Drive uses `drive.readonly` and `drive.file` only. The first can read the whole Drive, so the app itself keeps to the picked folders. The second can write only files the app created or was explicitly given.
- **NFR-3 Local compute:** transcription, embeddings, classification, extraction run on local GPU/CPU.
- **NFR-4 Correctability & traceability:** every derived fact links to its source; user edits override automation.
- **NFR-5 Incremental & idempotent sync:** re-running sync never duplicates; processing is resumable.
- **NFR-6 Security at rest:** secrets in OS keyring; optional DB encryption; backups encrypted client-side.
- **NFR-7 Portability:** export everything to CSV/JSON/Markdown; delete-all in one action.
- **NFR-8 Cross-platform:** runs on Linux and Windows 10/11 from the same codebase.
- **NFR-9 Multi-device:** two devices share one dataset via the user's Google Drive, end-to-end encrypted.
  Devices are used one at a time (never simultaneously); switching devices picks up the latest state
  automatically, and no edit is silently lost.
- **NFR-10 Runs on modest hardware:** the "light" profile (Surface Pro 7) uses < ~500 MB RAM for the
  app, needs no GPU, and does not install ML dependencies. Heavy jobs run on a "compute" device.

### 2.4 Out of scope (v1)
Auto-applying, scraping job boards in bulk, LinkedIn message ingestion (only email notifications are visible), multi-user, mobile.

## 3. Solution design

### 3.1 Architecture overview

```
┌──────────────────── Desktop app (Go shell, Wails v2) ────────────────────┐
│  UI: React + TypeScript  (dashboards, timeline, review queue, coaching)  │
│            │  HTTP on 127.0.0.1:<random port> + per-launch token         │
│  ┌─────────▼─────────────────── Python core (sidecar) ────────────────┐  │
│  │ API layer (FastAPI)                                                │  │
│  │ ├─ Connectors:  Gmail (IMAP)  · Google Drive (REST v3, OAuth)      │  │
│  │ ├─ Job queue (persistent, resumable; SQLite-backed)                │  │
│  │ ├─ Pipeline:  parse → classify → extract → resolve → enrich        │  │
│  │ ├─ ML runtime: faster-whisper · pyannote · Ollama (LLM, embeddings)│  │
│  │ ├─ Analytics: funnel, cohorts, stats, gap scoring                  │  │
│  │ └─ Cloud gateway (opt-in): redact → preview → send → log           │  │
│  └─────────┬──────────────────────────────────────────────────────────┘  │
└────────────┼─────────────────────────────────────────────────────────────┘
             ▼
  ~/.local/share/offerseer/
    offerseer.db      SQLite (+FTS5 full-text, +sqlite-vec embeddings)
    blobs/            content-addressed raw files (emails .eml, media, docs, JD snapshots, uploads)
    derived/          transcripts, extracted text, previews
  ~/OfferSeer/Working/  editable working copies opened in external apps (cleaned up after re-import)
             │  encrypted DB snapshot + blobs (hand-off)    │ encrypted backups (on demand, on close)
             ▼                                               ▼
  My Drive/OfferSeer/sync/                      My Drive/OfferSeer/backups/
             ▲          (ciphertext only — Google never sees plaintext)
             │
  Surface Pro 7 (Windows): same app, "light" profile, without the ML runtime
```

The same app runs on every device. A device runs either the **compute** profile (workstation:
everything, including the ML runtime) or the **light** profile (Surface: everything except
transcription, LLM, and embedding jobs, which are queued and picked up by the compute device).
See §3.8.

**Why this shape**
- **Go shell (Wails) + Python sidecar:** a small Go program opens the native window and starts
  and stops the Python core; Python gives the ML ecosystem (Whisper, pyannote, document parsers,
  stats). The UI talks to the core over loopback HTTP bound to 127.0.0.1 with a random per-launch
  token. *Simpler fallback:* pywebview around the same React UI, all-Python packaging.
- **SQLite:** single file, zero-ops, plenty for <200 apps and thousands of messages; FTS5 for
  search, sqlite-vec for semantic search over transcripts/feedback.
- **DB not in a sync folder:** SQLite inside a live-synced folder risks corruption. Each device keeps
  its own local SQLite; the active device hands its state over as an encrypted snapshot through the
  app's folder in Google Drive (§3.8).
- **Wails over Electron:** it uses the system webview (WebView2, preinstalled on Windows 10/11) and
  takes a fraction of Electron's memory, which matters on an 8 GB Surface. The shell is Go rather than Rust
  (Tauri): similar footprint, and the Windows build needs no C compiler.

### 3.2 Connectors

**Gmail — IMAP with App Password (recommended) vs Gmail API**
- IMAP with an App Password (requires 2-Step Verification) needs no Google Cloud project and is
  read-only by how we use it. The Gmail API would need OAuth with a restricted scope. An app in
  "Testing" gets refresh tokens that expire every 7 days; a Personal mode project (see Google Drive
  below) avoids that, so OAuth is a workable fallback, though a password change revokes its tokens.
- Gmail IMAP extensions give what we need: `X-GM-RAW` (Gmail search syntax server-side, so we only
  download job-related mail), `X-GM-THRID` (thread ids), `X-GM-LABELS`, `X-GM-MSGID` (stable ids).
- Filter: a configurable Gmail query, seeded with ATS sender domains (greenhouse, lever, workday,
  ashby, smartrecruiters, icims, …), keywords ("application", "interview", "unfortunately", …),
  and an optional user label (e.g. `JobSearch`). Only matching messages are downloaded.
- Incremental sync by UID/`X-GM-MSGID` high-water mark.

**Google Drive — Drive API v3**
- **Sign-in:** OAuth for a desktop app (system browser, PKCE, redirect to 127.0.0.1). App passwords don't
  work for Drive. The client belongs to the user's own Google Cloud project in **Personal mode**: no
  verification and no 7-day expiry, but only the Google account that created it can sign in, and the mode
  can't be changed later. Both devices use the same client, so both can write the app's files.
- **Scopes:**
  - `drive.readonly` (restricted) to follow folders. It can read the whole Drive; the app stores nothing
    from outside the picked folders.
  - `drive.file` for backups and device sync. It can't replace `drive.readonly`: picking a folder with it
    isn't reported to give access to the files inside.
- **Sync:** the picked folders and their subfolders are listed once, then followed through the changes API.
  That feed covers the whole Drive, so changes outside those folders are discarded. Files are tracked by id,
  because names aren't unique. The app's own `OfferSeer` folder is never indexed.
- **Google Docs, Sheets and Slides:** exported when opened or processed. Exports are limited to 10 MB;
  larger ones open in the browser.
- Suggested (optional) folder convention that boosts auto-linking:
  `JobSearch/<Company>/<Role>/{recordings,notes,resume,jd}/`.
- **Notes:** kept as Google Docs or files in a picked folder. OneNote import isn't planned at this stage,
  and the Google Keep API is meant for enterprise administrators.

**Manual capture**
- Paste URL → fetch once with a plain HTTP client, extract main text (trafilatura), store HTML + text
  snapshot (postings vanish). Paste raw text as fallback (for sites that block fetching).

**Connection health & reconnecting**
- Credentials are per device (each device's keychain); the Surface has its own Gmail app password
  ("OfferSeer – Surface") and its own Google Drive sign-in, through the same OAuth client.
- Gmail: an authentication failure (password changed, app password deleted, 2-Step Verification
  turned off) stops retries after 3 attempts to avoid locking the account, marks Gmail "Needs
  reconnecting", and keeps the last-seen message id. Reconnecting = paste a new app password for the
  same address; sync resumes from that message id, with no duplicates.
- Google Drive: a revoked or expired refresh token (access removed, or unused for six months) marks Drive
  "Sign-in expired". Gmail keeps working, as the two connections are independent. Reconnecting opens the
  system browser; a different Google account from the one holding the sync folder and backups is refused.
  While disconnected, folder sync, device hand-off and backups are paused; the other device opens read-only.
- A banner on every screen and a badge on the Connections view show broken connections; the connection
  history records each failure, retry and reminder.

### 3.2a Document library

- **Upload:** files dropped into the UI are hashed (SHA-256), copied into `blobs/`, and registered as a
  `source_item(kind=upload)` plus a `document_version`. The original bytes are never modified, so
  any version can be retrieved exactly as it was sent.
- **Retrieve & reuse:** the Go shell gives native "open with default app", "save as…", and drag-out of the
  window. "Tailor for this job" copies the chosen base to `~/OfferSeer/Working/` with a meaningful
  name (`Resume - Acme - Senior PM.docx`) and opens it in the editor.
- **Edit round-trip:** a file watcher on `Working/` detects saves and stores each save as the
  application's tailored copy (the latest save before the send date is what counts as sent; an
  email attachment from your own address overrides it, matched by hash). Editing a base the same
  way creates a base revision. Working copies are removed after a configurable number of days.
- **Diff & bullets:** DOCX/PDF text is split into sections and bullets; bullets are matched across
  copies by normalized text plus embedding similarity (so light rewording counts as the same
  bullet), giving the per-copy diff and the per-bullet statistics.
- **Text & previews:** the same parsers as the pipeline extract text (for search, skill evidence,
  JD matching); PDF/DOCX previews are rendered to images in `derived/` for the in-app viewer.
- **Linking:** when an application is created (manually or from an email), the app suggests the
  base that best matches the job description; email attachments sent from your own address are
  matched by hash, which links them automatically.
- **Optional write-back:** copying uploads into your own `JobSearch` folder in Drive would need more access
  than the app asks for, so it is **not planned**; the encrypted backup already protects uploads.

### 3.3 Processing pipeline

Each item flows through idempotent stages recorded in a `jobs` table (resumable after crash).
Each stage declares whether it needs the **compute** profile: on a light device, parsing,
rule-based classification, and statistics run locally; transcription, LLM, and embedding stages
are queued for the compute device and their results arrive through sync.

1. **Parse** — `.eml` → headers/body (HTML→text, quoted-reply stripping); DOCX (python-docx), PDF
   (PyMuPDF), VTT, MD, exported Google Docs.
2. **Transcribe** (media only) — faster-whisper `large-v3-turbo`, int8/float16 on the 3080
   (~10–20× realtime); pyannote diarization (model downloaded once, runs offline); label speakers
   as *Me* / *Interviewer N* via a short enrollment sample of your voice.
3. **Classify** — two tiers:
   - Rules first: ATS sender patterns, subject templates → high-confidence labels
     (`application_received`, `rejection`, `interview_invite`, `scheduling`, `offer`,
     `recruiter_outreach`, `feedback`, `other`).
   - Local LLM (Ollama, ~8B instruct model, JSON-schema constrained output) for the rest.
   - Confidence < threshold → review queue. User corrections become few-shot examples / rules.
4. **Extract** — LLM structured extraction: company, role title, req id, location, stage event +
   date, interviewer names, feedback statements; from JDs: skills & experiences with
   `must|nice`, years, seniority.
5. **Resolve** — attach to an Application: Gmail thread id → req id → fuzzy (company, role) match
   within a time window → else create a new Application (pending review). Company name
   normalization (aliases, ATS sub-domains).
6. **Enrich** — embeddings (local embedding model via Ollama) for semantic search & clustering;
   feedback theme tagging; skill normalization against a taxonomy.

### 3.4 Data model (core tables)

All primary keys are ULIDs (globally unique, time-sortable) rather than auto-increment integers, so
rows created on different devices never collide. Items from external sources get deterministic ids
(e.g. derived from the Gmail message id or Drive file id), so both devices ingesting the same
email produce the same row.

```
company(id, name, aliases, size, industry)
application(id, company_id, role_title, seniority, location, req_id, ats,
            source_channel[cold|referral|recruiter|network], referrer_contact_id,
            recruiter_contact_id?, recruiter_type[in_house|agency]?, client_disclosed,
            job_board, jd_artifact_id, salary_min, salary_max, current_stage, created_at)
stage_event(id, application_id, stage, occurred_at, source_item_id, confidence, user_verified)
            -- application also stores closed_from_stage, e.g. Withdrawn from Offer = offer turned down
source_item(id, kind[email|file|manual|upload], external_id, blob_hash, fetched_at, meta_json)
document(id, kind[resume|cover_letter|portfolio|certificate|jd|note|other], title, tags[], archived)
document_version(id, document_id, role[base_revision|tailored|upload], derived_from_version_id?,
                 application_id?, source_item_id, blob_hash, filename, mime, size, text_path,
                 pct_changed?, jd_coverage_before?, jd_coverage_after?, created_at)
application_document(application_id, document_version_id, role[resume|cover_letter|other],
                     sent_at)                                  -- exactly what was sent where
bullet(id, canonical_text, embedding)                          -- matched across copies
version_bullet(document_version_id, bullet_id, section, text_as_written, change[same|added|reworded])
artifact(id, application_id?, kind[recording|transcript|note|resume|cover_letter|jd|insight],
         source_item_id, text_path, created_at)
transcript_segment(id, artifact_id, start, end, speaker, text)
feedback(id, application_id, source_item_id, text, polarity, themes[], stage)
skill(id, canonical_name, category, aliases)
requirement(id, application_id, skill_id, importance[must|nice], years?, evidence_span)
evidence(id, skill_id, artifact_id, strength[0..1], span, kind[resume|answer|note])
interview_qa(id, artifact_id, question, answer_span, question_type, rubric_json, score)
contact(id, name, relation, company_id, notes)       -- referrers
insight(id, company_id?, application_id?, kind[salary|culture|process|tip], text, source)
correction(id, entity, entity_id, field, old, new, at) -- powers learning from edits
cloud_call_log(id, at, device_id, provider, model, purpose, application_id?, artifact_id?,
               sent_text_path, hidden_counts_json, tokens, cost, result_ref)  -- traceable both ways
device(id, name, profile[compute|light], last_seen)
sync_state(local_generation, last_upload_at, lease_held[bool])  -- single-writer hand-off
imported_result(job_id, imported_at)                  -- idempotent import of worker result bundles
blob_presence(blob_hash, local[bool], remote[bool])   -- lazy blob download on light devices
```

### 3.4a Application state machine

| State | Kind | Meaning | Entered by |
|---|---|---|---|
| Saved | start | Job saved, not applied yet | You (pasted JD, manual entry); reopened from Not pursued |
| Approached | active | A recruiter contacted you about a role; you haven't applied | Recruiter outreach email (in-house or agency), or you (e.g. a LinkedIn message) |
| Applied | active | You submitted the application | You, or a confirmation email |
| Acknowledged | active | Employer confirmed receipt | ATS confirmation email; **creates the application** if no existing one matches |
| Screening | active | Recruiter call scheduled or done | Scheduling email / calendar invite |
| Interviewing | active | Interview rounds 1…n, take-home tasks | Interview invite / calendar invite |
| Final round | active | Last interviews before a decision | Invite naming a final round, or you |
| Offer | active | Offer received, negotiating | Offer email, or you |
| Accepted | closed (success) | You accepted the offer | You; can be reopened, or become Rejected if the offer is withdrawn |
| Not pursued | closed | Saved, but you decided not to apply | You; can be reopened |
| Withdrawn | closed | You said no or pulled out: from any active stage (Approached … Offer, incl. turning down an offer) or a paused one (On hold, Ghosted) | You, or your reply / withdrawal email; can be reopened |
| On hold | paused | Employer paused hiring | Email, or you; resumes to the same stage |
| Ghosted | paused | No reply for N days (30 after applying, 14 after an interview; adjustable) | Timer; a new reply revives it |
| Rejected | closed | Employer said no, incl. offer rescinded | Rejection email, or you; also from Ghosted (late rejection) and from Accepted (offer withdrawn); can be reopened |
| Position closed | closed | Role filled or cancelled, not a verdict on you | Email, or you; can be reopened |

Rules:
- **Creation:** a new application starts where the first evidence puts it: Saved (you save a job),
  Applied (you add it), Acknowledged (an "application received" email matching no existing
  application), Approached (a recruiter's outreach), or a later stage when the first email is one (a recruiter's invite → Screening; during
  the first import, a rejection → Rejected). Matching uses thread id, requisition id and fuzzy
  company + role (§3.3 Resolve).
- **Recruiter outreach:** Approached → Screening when you're interested (or → Applied if the
  recruiter submits you); → Withdrawn when you're not. As an active stage it can also end as Ghosted
  (30 days with no reply from either side), Rejected (the client passes) or Position closed. Agency recruiters often don't name the employer: the application shows "Undisclosed (via
  <agency>)" and is merged into the right company once it's known. One recruiter may pitch several
  roles; each is its own application, linked to the recruiter as a contact.
- **Reopening:** every closed state (Accepted, Not pursued, Withdrawn, Rejected, Position closed) can return to an active stage: by you, or by a later email (employer comes back, role
  reopens). It goes to the stage the evidence implies; reopening by email is confirmed in the review
  queue; the full history is kept and analytics still count the earlier outcome as an event.
- **Withdrawn offer:** Accepted can become Rejected. An email never does this by itself: it's
  confirmed in the review queue.
- **Offers with bad news:** once there's an offer (Offer, or paused from it), an email never makes the application
  Rejected by itself: refusal wording there is as likely to be about terms. At any stage, an email with both an offer
  and a refusal, or a refusal that's only about terms (salary, bonus, start date), is confirmed in the review queue.
- Automatic moves only go forward and may skip stages (the furthest evidenced stage wins); every move
  is a `stage_event` with its source item and confidence; low confidence goes to the review queue.
- Backward moves happen only as user corrections; automatic updates never override a user-verified stage.
- Analytics use the furthest stage reached. Withdrawn, Not pursued and Position closed are excluded
  from rejection rates; Ghosted counts as "no reply".

```mermaid
stateDiagram-v2
    [*] --> Saved: you save a job
    [*] --> Applied: you add it as applied
    [*] --> Acknowledged: receipt email, no match
    [*] --> Approached: recruiter reaches out
    Saved --> Applied: you apply
    Saved --> NotPursued: you skip it
    NotPursued --> Saved: reopen
    state Active {
        Approached --> Screening: interested
        Approached --> Applied: recruiter submits you
        Applied --> Acknowledged
        Acknowledged --> Screening
        Screening --> Interviewing
        Interviewing --> FinalRound
        FinalRound --> Offer
    }
    Offer --> Accepted: you accept
    Accepted --> Active: reopen
    Accepted --> Rejected: offer withdrawn (you confirm)
    Active --> Withdrawn: you say no / pull out (incl. turning down an offer)
    Withdrawn --> Active: reopen
    Active --> OnHold: employer pauses
    OnHold --> Active: resumes (same stage)
    OnHold --> Withdrawn: you withdraw
    Active --> Ghosted: no reply in N days
    Ghosted --> Active: reply arrives
    Ghosted --> Rejected: late rejection
    Ghosted --> Withdrawn: you withdraw
    Active --> Rejected: employer says no / offer rescinded
    Rejected --> Active: reopen
    Active --> PositionClosed: role filled or cancelled
    PositionClosed --> Active: reopen
```

#### Stage colour code (same everywhere in the app)

Every stage has one colour. The funnel, stage filters, table chips, application timeline, dashboard, document outcomes, review queue and the state diagram all use it. The colour is never the only cue: a stage always shows its name as well.

| Group | Stages | Colour |
|---|---|---|
| Before applying | Saved, Approached | violet `#6A4BB8` (one colour for the group) |
| Active | Applied → Acknowledged → Screening → Interviewing → Final round → Offer | blue ramp, darker = further along: `#6990DC`, `#4F7FDA`, `#3268CF`, `#2457C5`, `#1B459E`, `#123172` |
| Success | Accepted | green `#17803D` |
| Paused | On hold, Ghosted | orange `#B5600D` (one colour for the group), dashed outline |
| Closed | Rejected, Withdrawn, Position closed, Not pursued | grey `#5F6779` (one colour for the group) |

- A stage chip has a pale group tint behind it, a dot in the stage colour, and dark text (#14171F). Text is never drawn in the stage colour.
- A stage not reached yet shows as a dashed outline with a hollow dot.
- Each colour has at least 3:1 contrast with white. The lowest is Applied at 3.17:1.

### 3.5 Analytics

- **Funnel:** stage-to-stage conversion, overall and segmented (channel, base resume and tailoring depth, role
  family, seniority, JD-match score bucket, company size). With <200 applications most segments
  are small: show **Wilson confidence intervals** and sample sizes, grey out n<10, and use
  Bayesian (Beta-Binomial) comparisons for "referral vs cold" style questions instead of
  bare percentages.
- **Inbound vs outbound:** recruiter approaches get their own funnel (Approached → Screening → … →
  Offer) and response metrics (how many approaches you take up, how far they get), so they don't
  inflate the reply rate of applications you send.
- **Timing:** time-to-first-response distribution, time-in-stage, ghost rate (survival curve —
  Kaplan-Meier handles still-open applications correctly).
- **Cohorts:** weekly application cohorts to see whether changes (new resume, new targeting)
  moved outcomes.
- **JD-match score:** coverage of a JD's must-have requirements by your evidence; plotted against
  outcome to test "am I applying to roles I'm not competitive for?".

### 3.6 Gap analysis & coaching

1. **Demand:** aggregate requirements across target JDs (weighted: must > nice; recent > old;
   roles you most want can be starred for extra weight).
2. **Supply:** your profile = skills evidenced in resumes, notes, and *interview answers*
   (strength scored from specificity: concrete examples, metrics, ownership).
3. **Signals of failure:** requirements over-represented in rejected vs. advanced applications;
   feedback themes; interview questions with low rubric scores.
4. **Gap score** per skill ≈ demand × (1 − supply strength) × failure-signal weight; ranked list
   with drill-down to the exact JD lines, feedback quotes, and transcript moments behind it.
5. **Interview review:** per transcript — question list, type (behavioral/technical/system
   design/motivation), STAR structure check, filler/hedging rate, talk ratio, answer length;
   recurring weak question types across interviews.
6. **Coaching plan:** for the top gaps, generate study/practice actions and mock questions;
   re-score over time to show gap closure.

Local LLM handles all of the above. For deeper synthesis (e.g. "review my last 5 interview
transcripts and write a coaching plan") the user can opt into a cloud model; the gateway
redacts names/emails/companies/phone numbers (local NER + regex), shows the exact payload,
and sends only on confirmation.

Cloud requests always start **in context**: from a "with cloud AI" button on the item they
concern (an interview, a job description, a skill gap). The preview dialog names that item and its
application, the task, exactly what will be sent, what was hidden, the cost estimate, and where the
result will be saved. The result is stored on that item and appears on the application's timeline.
The Privacy & AI view holds only the settings (on/off, provider and key, always-hidden categories, spending
limit) and the log; each log row links to its application, its source item, the exact text sent,
and its result.

### 3.7 Privacy & security

- Core listens on 127.0.0.1 only; random port and bearer token per launch.
- Secrets (Gmail app password, Drive client secret and refresh token, backup key) in the OS keyring (Secret Service).
- Data dir mode 0700; optional SQLCipher DB encryption (recommended if disk isn't full-disk encrypted).
- Uploaded files live in `blobs/` and are included in the encrypted backups. Working copies opened in
  external editors are necessarily plaintext; they are kept in one folder and cleaned up after re-import.
- Backups: `age`-encrypted tarball of DB + blobs → `OfferSeer/backups/` in My Drive; key stays local
  (+ printable recovery phrase). The folder is visible, unlike Drive's hidden app data folder, so the user
  can check it. Made on demand, and on close once Stage 12 is built. Old snapshots are pruned, because
  Drive shares its storage quota with Gmail. An empty data folder never replaces or prunes existing backups.
- No analytics/telemetry; dependency models downloaded once, then offline.
- One-click export (JSON/CSV/Markdown) and full wipe.
- Note: recordings involve other people — keep processing local and respect consent rules
  for recordings in your jurisdiction.

### 3.8 Multi-device: Windows Surface + Linux workstation

**Device profiles**

| | Compute (workstation) | Light (Surface Pro 7) |
|---|---|---|
| UI, tracking, review queue, manual entry | ✓ | ✓ |
| Document library: upload, open, versions, edit round-trip | ✓ | ✓ |
| Gmail / Google Drive sync, parsing, rule-based classification | ✓ | ✓ |
| Analytics & dashboards (pure statistics) | ✓ | ✓ |
| Transcription, diarization | ✓ (GPU) | queued → compute device |
| LLM classification/extraction, embeddings, gap scoring | ✓ (Ollama) | queued → compute device |
| Cloud-LLM opt-in gateway | ✓ | ✓ (with the same redaction + preview) |
| Semantic search | ✓ | uses embeddings synced from the compute device; keyword (FTS5) search always available |

The profile is detected from the hardware on first run (GPU/RAM) and can be overridden. If a light
device has no compute device available for a while, it keeps working; queued items show as
"waiting for workstation", and the user may choose the cloud opt-in for an urgent item instead.
A small CPU model (e.g. Whisper `base` int8) could optionally run on the Surface for short
voice notes, but it is off by default because of speed and battery.

**Sync design: single writer with hand-off (Google Drive as an encrypted relay)**

The devices are never used at the same time, so only one device is the **active writer** at any
moment. This avoids merging concurrent edits altogether.

- **Lease:** a small encrypted `lease` file in `OfferSeer/sync/` in My Drive records the active device, the
  database generation number, and a heartbeat timestamp.
- **On open:** the device checks the lease. If its local generation is behind, it downloads the
  latest encrypted database snapshot (it is small: tens of MB for < 200 applications, since large
  files live in blobs), then takes the lease.
- **While working:** the active device uploads a fresh snapshot periodically (e.g. every 10 minutes
  of activity) and on idle, sleep, or close, bumping the generation number.
- **Simultaneous take-over (open, see §5):** Drive allows several files with the same name, and its v3
  upload reference documents no "write only if unchanged" option, so the lease alone can't rule out
  two devices taking it at the same moment.
- **On close:** final upload, lease released. Opening the app on the other device then picks up
  exactly where you left off.
- **Stale lease** (e.g. the Surface went to sleep without closing the app): the lease expires after
  a heartbeat timeout. Taking over earlier is possible with an explicit "Take over from Surface"
  action, which first shows how old that device's last upload is.
- **Offline open:** if Google Drive is unreachable, the device opens normally when it was the last
  writer (its copy is current); otherwise it opens **read-only** with an "unsynced" banner, or
  you can choose to work anyway. If that creates two diverging copies, on reconnect the app keeps
  both and shows a side-by-side review to pick which wins (the other is kept as a backup). Because
  all ids are ULIDs and every row carries an `updated_at`, a field-level merge assistant can be
  added later if this turns out to happen in practice.
- **Blobs** (uploads, recordings, JD snapshots) are encrypted individually and uploaded once by
  content hash (`OfferSeer/sync/blobs/<hash>.age`). The Surface downloads blobs **lazily**: documents and
  transcripts on demand, large recordings only if explicitly opened.

**Background compute while the Surface is active.** The workstation's worker may be running while
you use the Surface. To keep a single writer, the worker never touches the shared database:
it reads queued jobs from the latest snapshot, writes its output (transcripts, extractions,
embeddings) as encrypted, append-only **result bundles** to `OfferSeer/sync/results/`, and the active
device imports them, so results show up on the Surface within minutes. Imports are idempotent
(keyed by job id), and automatic results never overwrite values you have verified or corrected.

**Keys and pairing:** the first device generates the data key. A new device is paired by scanning a
QR code / entering a one-time code shown on an existing device, or by entering the recovery phrase.
Keys are stored in the OS keyring on each device (Windows Credential Manager / Secret Service).

**Alternatives considered**
- *Workstation as server, Surface as thin client over VPN (e.g. Tailscale):* simpler data model, but
  the Surface would be useless when the workstation is off or unreachable, and it adds a
  networking dependency. Rejected as the primary path; it could be added later for remote compute.
- *Shared SQLite file in a Google Drive folder:* a sync client can sync a half-written database
  and corrupt it; Google Drive for desktop also has no Linux version. Rejected.
- *Multi-writer change-log sync (field-level merge with logical clocks):* supports simultaneous use,
  but that isn't needed, and the merge logic would be the riskiest code in the app. Deferred; ULIDs
  and `updated_at` columns keep this path open.

**Windows specifics**
- Data dir `%LOCALAPPDATA%\OfferSeer`, working copies in `Documents\OfferSeer\Working`.
- Installer: per-user NSIS installer (Go shell + the light Python core as a PyInstaller folder; no PyTorch,
  no CUDA → small download). The compute profile ships as a separate optional "worker" package,
  which in practice is installed only on the Linux workstation.
- UI is touch- and pen-friendly (larger targets, works in tablet mode and at 2736×1824 / 200% scaling).

### 3.9 Technology summary

| Concern | Choice |
|---|---|
| Desktop shell | Go + Wails v2 (fallback: pywebview) |
| UI | React, TypeScript, Vite, a chart library (e.g. Recharts/ECharts), TanStack Table |
| Core | Python 3.12, FastAPI, Pydantic, SQLAlchemy/SQLModel, Alembic |
| Storage | SQLite + FTS5 + sqlite-vec; content-addressed blob store |
| Mail | `imaplib`/`imapclient` with Gmail extensions |
| Google Drive | OAuth 2.0 with PKCE + Drive API v3 (REST) |
| Docs | python-docx, PyMuPDF, webvtt-py, trafilatura, markdownify; docxtpl (templates, later); watchdog (edit round-trip) |
| Speech | faster-whisper (large-v3-turbo), pyannote.audio |
| LLM / embeddings | Ollama: ~8B instruct model (JSON mode), local embedding model |
| Stats | pandas/polars, scipy, lifelines (survival) |
| Cloud (opt-in) | Claude API via gateway with redaction + consent |
| Sync | Single-writer lease + encrypted SQLite snapshots (SQLite online backup API), `age` encryption, Drive API v3 on the app's `OfferSeer` folder |
| Packaging | uv for Python; core split into `core` (light) and `worker` (ML extras); PyInstaller folder build shipped next to the Go shell; tarball on Linux, NSIS installer on Windows; CI builds both |

## 4. Delivery plan

| Milestone | Scope | Outcome |
|---|---|---|
| **M0 Skeleton** | Repo layout, Python core (core/worker split) + SQLite schema with ULIDs and `updated_at` + migrations, Go (Wails) shell, auth plumbing, keyring, device profile detection; CI builds for Linux and Windows | App launches on both devices, settings screen |
| **M1 Mail → tracker** | Gmail IMAP sync, rules + LLM classification, application resolution, review queue, timeline | Applications list auto-built from inbox |
| **M2 Metrics + library** | Funnel, timing, ghosting, segmentation with CIs, manual edits, referral/channel fields; document library basics: upload base resumes and tailored copies, browse/search, open, save as, link to applications | Performance dashboard; resumes and cover letters reusable |
| **M2b Two-device sync** | Lease + encrypted snapshot hand-off via Google Drive, blob sync (lazy on the Surface), pairing, worker result bundles from workstation to Surface | Same data on Surface and workstation |
| **M3 JDs & documents** | URL/text capture, Google Drive sync, doc parsing, tailor-for-this-job + edit round-trip, diffs, per-bullet performance, JD skill extraction, match score | JD-aware analytics |
| **M4 Interviews** | Transcription + diarization, VTT import, Q&A segmentation, rubric scoring, feedback extraction | Interview review screen |
| **M5 Gaps & coaching** | Profile/evidence, gap scoring, coaching plans, cloud opt-in gateway, insights notes | Ranked gap list + plan |
| **M6 Hardening** | Encrypted backups, export/wipe, packaging, tests on real data | Daily-usable release |

Milestones group the work by topic. The build order is in the [implementation plan](IMPLEMENTATION_PLAN.md):
Google Drive sync (from M3) and encrypted backups (from M6) are Stage 5, ahead of M2's document library (Stage 6).

M1 + M2 alone already beat job-board trackers (cross-board, from your inbox, with real metrics).

## 5. Open decisions / risks

1. **Gmail access:** IMAP + App Password (recommended) vs Gmail API (needs a Google Cloud project).
   Setup flow (mocked): enable 2-Step Verification → create an app password named "OfferSeer" → paste
   it with the Gmail address → "Connect and test" (mailbox opened read-only with IMAP EXAMINE, so nothing
   is marked read) → choose import rules with a live preview of matching emails. Google sign-in (OAuth)
   stays as a fallback for accounts where app passwords are not allowed, or if Google withdraws them.
2. **Desktop shell:** decided: Go (Wails v2) + Python sidecar. Tauri (Rust) was replaced with Go during Stage 0.
3. **Local model quality:** ~8B models are good at classification/extraction; synthesis is weaker —
   mitigated by the opt-in cloud gateway. 14B quantized models fit 10 GB VRAM but tightly and
   can't co-run with Whisper.
4. **Diarization accuracy** on Teams/Zoom mixed audio — voice enrollment + manual speaker fix-up UI.
5. **Classification of non-ATS emails** (direct recruiter mail) — review queue + learning from corrections.
6. **Small sample sizes** — the UI must discourage over-reading noisy segments.
7. **Hand-off edge cases** — forgetting to close the app on one device (stale lease) or opening
   offline on the device that wasn't the last writer; covered by lease expiry, explicit take-over,
   read-only mode, and a "sync status" indicator showing which device holds the lease and when it
   last uploaded.
8. **Surface latency for AI results** — items processed only when the workstation is on; cloud
   opt-in is the escape hatch.
9. **Windows packaging** of the Python sidecar (antivirus false positives on unsigned PyInstaller
   binaries) — test early in M0; consider code signing.
10. **Drive access is broad:** `drive.readonly` can read the whole Drive. Keeping to the picked folders is
    enforced only by the app, so it needs tests.
11. **Personal mode is single-user:** giving the app to other people needs their own Google projects, or an
    External project, which shows a warning and is capped at 100 users until Google verifies it.
12. **Simultaneous lease take-over on Drive** (§3.8): settle before Stage 7.
