"""Rule-based email classification (DESIGN.md 3.3, tier 1).

Labels: application_received, rejection, interview_invite, scheduling, offer, recruiter_outreach,
feedback, other (not job-related). Each result has a confidence; below the review threshold the email
goes to the review queue (or to the local AI first, on the compute device).

Order matters: rejections are checked before receipts ("Thank you for applying… unfortunately…").
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

LABELS = (
    "application_received", "rejection", "interview_invite", "scheduling", "follow_up", "offer",
    "recruiter_outreach", "feedback", "other",
)  # fmt: skip

LABEL_TEXT = {
    "application_received": "Application received",
    "rejection": "Rejection",
    "interview_invite": "Interview invite",
    "scheduling": "Scheduling",
    "follow_up": "Follow-up or request",
    "offer": "Offer",
    "recruiter_outreach": "Recruiter outreach",
    "feedback": "Feedback",
    "other": "Not job-related",
}

# Hiring systems, by sender domain (sub-domains included).
ATS = {
    "greenhouse.io": "Greenhouse", "greenhouse-mail.io": "Greenhouse", "lever.co": "Lever",
    "myworkday.com": "Workday", "workday.com": "Workday", "ashbyhq.com": "Ashby",
    "smartrecruiters.com": "SmartRecruiters", "icims.com": "iCIMS", "jobvite.com": "Jobvite",
    "bamboohr.com": "BambooHR", "breezy.hr": "Breezy", "workable.com": "Workable", "workablemail.com": "Workable",
    "recruitee.com": "Recruitee", "teamtailor.com": "Teamtailor", "teamtailor-mail.com": "Teamtailor",
    "personio.com": "Personio", "personio.de": "Personio", "successfactors.com": "SuccessFactors",
    "successfactors.eu": "SuccessFactors", "taleo.net": "Taleo", "jazzhr.com": "JazzHR",
    "applytojob.com": "JazzHR", "pinpointhq.com": "Pinpoint", "rippling.com": "Rippling",
}  # fmt: skip

JOB_BOARDS = {
    "linkedin.com": "LinkedIn", "indeed.com": "Indeed", "glassdoor.com": "Glassdoor", "stepstone.de": "StepStone",
    "monster.com": "Monster", "ziprecruiter.com": "ZipRecruiter", "otta.com": "Otta", "welcometothejungle.com": "Welcome to the Jungle",
    "wellfound.com": "Wellfound", "xing.com": "XING", "seek.com.au": "SEEK", "reed.co.uk": "Reed",
    "totaljobs.com": "Totaljobs", "dice.com": "Dice", "hired.com": "Hired",
}  # fmt: skip

FREE_MAIL = {"gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com", "icloud.com",
             "me.com", "proton.me", "protonmail.com", "gmx.de", "gmx.net", "web.de", "aol.com"}  # fmt: skip

# (label, confidence, patterns). Checked against "subject\nbody" in lower case, in this order.
_P = re.compile


def _M(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.M)


# An offer taken back, stated as done: not a condition ("will be withdrawn if you don't sign").
# One pattern, so several phrasings in an email can't add up to enough confidence to file it without asking.
_TAKE_BACK = r"(?:withdraw|rescind|revoke|retract)"
_WITHDRAWN = r"(?:withdrawn|rescinded|revoked|retracted)"
_THE_OFFER = r"(?:your|the|our|this)\s+(?:(?:job|employment)\s+)?offer\b"
_UNCONDITIONAL = r"(?![^.!?]{0,60}\b(?:if|unless)\b)"
OFFER_WITHDRAWN = _P(
    rf"\b(?:we\s+are|we['’]re|i\s+am|i['’]m)\s+(?:withdrawing|rescinding|revoking|retracting)\s+{_THE_OFFER}"
    rf"{_UNCONDITIONAL}"
    r"|\bwe(?:\s+must|\s+(?:have|had|need|regret|are\s+forced)\s+to|\s+decided\s+to"
    r"|(?:\s+have|['’]ve)\s+(?:had|decided|made\s+the\s+(?:\w+\s+)?decision)\s+to)"
    rf"\s+{_TAKE_BACK}\s+{_THE_OFFER}{_UNCONDITIONAL}"
    r"|\boffer(?:\s+of\s+employment)?(?:\s+(?:that\s+)?we\s+(?:made|extended)(?:\s+to\s+you)?)?"
    rf"\s+(?:has|have)\s+(?:(?:now|unfortunately|regrettably)\s+)?been\s+{_WITHDRAWN}\b"
    r"|\bno\s+longer\s+(?:able|in\s+a\s+position)\s+to\s+(?:offer\s+you\s+(?:the|this)\s+(?:position|role|job)\b"
    rf"|(?:proceed\s+with|honou?r)\s+{_THE_OFFER})"
    rf"|^[^\n]{{0,60}}\boffer\s+{_WITHDRAWN}\b{_UNCONDITIONAL}"
)

# Offer wording, looked for in emails that also read as a refusal ("pleased to offer you the role. Unfortunately we
# can't match the salary"). Those always ask you, so this errs towards finding an offer.
_NOT_A_JOB = (
    r"(?!\s+(?:(?:some|any|detailed|brief|our|a|the)\s+)*"
    r"(?:feedback|advice|tips|best\s+wishes|parking|(?:chance|opportunity)\s+to\s+re-?apply))"
)
# These say there is an offer, whatever comes before them ("we can't improve on our offer").
OFFER_STATED = _P(
    r"\b(?:pleased|delighted|happy|excited|thrilled|glad|proud|pleasure)\s+to\s+(?:be\s+able\s+to\s+)?"
    rf"(?:(?:offer|extend)\s+(?:to\s+)?you\b{_NOT_A_JOB}|(?:make|extend|present|confirm)\b[^.!?]{{0,30}}\boffer\b)"
    r"|\b(?:your|our)\s+(?:\w+\s+)?offer\b"
    r"|\b(?:delighted|pleased|excited|thrilled)\s+(?:to\s+have\s+you|that\s+you(?:['’]ll|\s+will))\s+join"
    r"|\byou(?:['’]ve)?\s+got\s+the\s+job\b|\b(?:role|job|position)\s+is\s+yours\b|\bwelcome\s+(?:aboard|to\s+the\s+team)\b"
    r"|\b(?:want|like|love|decided|delighted)\s+to\s+hire\s+you\b|\bstarting\s+salary\s+(?:of|is|will\s+be)\b"
    r"|\boffering\s+(?:you\s+)?an?\s+(?:starting\s+)?salary\b"
)
# These don't when negated in the same clause ("we are unable to offer you the role").
OFFER_NAMED = _P(
    rf"\boffer(?:ing)?\s+you\b{_NOT_A_JOB}"
    r"|\b(?:an?|the|this)\s+(?:(?:formal|written|verbal|revised|job)\s+)?offer\b"
    r"(?!\s+(?:of\s+employment\s+)?to\s+(?:another|other|someone|a\s+different)\b)"
    r"|\boffer\s+(?:of\s+employment|letter)\b|\b(?:job|verbal)\s+offer\b"
    r"|\b(?:contract\s+of\s+employment|employment\s+contract)\b"
)
_CLAUSE_END = _P(r"[.!?;:,]|\n[ \t]*\n|\b(?:but|however|and|so|though|although|while)\b")
_NEGATION = _P(r"\b(?:not|no|cannot|never|unable)\b|n['’]t\b")
# "Unfortunately we can't match the salary": no to the terms, not to you (the offer may have been made by phone).
REFUSAL_OF_TERMS = _P(
    r"\b(?:unfortunately|regret\s+to\s+inform)\b[^.!?]{0,160}"
    r"\b(?:salary|compensation|current\s+pay|base\s+pay|bonus|equity|relocation|start\s+date|negotiable)\b"
)
# Refusal wording that is as common in an offer (about salary, dates, perks) as in a rejection.
_SOFT_REFUSALS = (
    r"\bunfortunately\b.{0,200}\b(not|won't|will not|unable|decided|other candidates|another candidate)",
    r"\bregret to inform\b",
)

PATTERNS: list[tuple[str, float, list[re.Pattern]]] = [
    ("rejection", 0.92, [
        _P(_SOFT_REFUSALS[0]),
        _P(r"\b(not|won't|will not) (be )?(moving|move|proceed(ing)?|progress(ing)?) (forward|further)\b"),
        _P(r"\bdecided (to )?(pursue|proceed|move forward) with other\b"), _P(r"\bother candidates\b.{0,80}\b(closely|better)"),
        _P(_SOFT_REFUSALS[1]), _P(r"\b(have|has) not been (selected|successful)\b"), _P(r"\bnot been shortlisted\b"),
        _P(r"\bposition has (now )?been filled\b"), _P(r"\bno longer (being )?consider"), _P(r"\bunsuccessful\b"),
    ]),
    # Before "offer", whose words these emails share. Below the threshold: too costly to get wrong.
    ("rejection", 0.75, [OFFER_WITHDRAWN]),
    ("offer", 0.9, [
        _P(r"\b(pleased|delighted|happy|excited) to (extend|offer) you\b"), _P(r"\boffer of employment\b"),
        _P(r"^.{0,80}\b(job offer|offer letter|your offer)\b"), _P(r"\bverbal offer\b"),
    ]),
    ("application_received", 0.92, [
        _P(r"\bthank(s| you) for (applying|your application|submitting your application)\b"),
        _P(r"\b(we('ve| have)|has been) received( your application)?\b.{0,60}application"),
        _P(r"\bapplication (has been )?(received|submitted)\b"), _P(r"\breceived your application\b"),
        _P(r"\bthank(s| you) for (your )?interest in\b.{0,120}\b(position|role|opportunit|team|career)"),
        _P(r"\byour application (to|for|at)\b.{0,80}\b(received|submitted|is in)\b"),
    ]),
    ("scheduling", 0.85, [
        _P(r"^(invitation|updated invitation|accepted|declined|new event|canceled event|cancelled event):"),
        _P(r"\b(has been|is) (scheduled|confirmed|rescheduled)\b"), _P(r"\binterview confirmation\b"),
        _P(r"\bcalendly\.com\b"), _P(r"\bgoodtime\.io\b"), _P(r"\breschedul"),
    ]),
    ("interview_invite", 0.78, [
        _P(r"\b(invite|invitation) (you )?(to|for) (an? )?(interview|call|chat|conversation|assessment|technical)"),
        _P(r"\binterview invitation\b"), _P(r"\b(like|love|happy) to (schedule|set up|arrange|invite you)\b"),
        _P(r"\b(share|send|provide) (me |us )?your availability\b"), _P(r"\bnext (round|stage|step) of (the|our) (interview|process)"),
        _P(r"\b(move|moving) (you )?forward (to|with) (the )?(next|an? interview)"), _P(r"\bphone screen\b"),
        _P(r"\b(take[- ]home|coding) (assignment|challenge|test)\b"),
    ]),
    # Reminders, requests for information or documents, check-ins: attach to the application, no stage change.
    # After interview_invite, so "could you share your availability" stays an invite.
    ("follow_up", 0.82, [
        _P(r"^.{0,40}\b(reminder|friendly reminder|gentle reminder|action required|action needed|following up|follow[- ]up|checking in|request for information|rfi)\b"),
        _P(r"\b(just|quick|friendly|gentle) (a )?(reminder|follow[- ]up|nudge)\b"), _P(r"\b(this is a|as a) reminder\b"),
        _P(r"\b(i('m| am)|we('re| are)|just) (following|checking) (up|in)\b"), _P(r"\bhaven'?t (heard back|received)\b"),
        _P(r"\b(please|kindly) (complete|fill (in|out)|submit|upload|send( us)?|provide|confirm|sign|return)\b"),
        _P(r"\b(could|can|would) you (please )?(send|provide|confirm|complete|fill|upload|let (me|us) know)\b"),
        _P(r"\b(need|require|missing) (some |a few )?(additional|more|further) (information|details|documents?)\b"),
        _P(r"\b(complete|finish) your (application|assessment|profile|questionnaire|form)\b"),
        _P(r"\b(references?|right to work|work permit|background check|reference check|id verification|portfolio|work samples?|salary expectations|notice period)\b.{0,60}\b(send|provide|share|confirm|complete|need|required|request)"),
        _P(r"\b(still|remain) interested\b"), _P(r"\b(deadline|due|expires?)\b.{0,40}\b(assessment|test|form|application|documents?)\b"),
    ]),
    ("feedback", 0.6, [_P(r"^.{0,80}\bfeedback\b"), _P(r"\binterview feedback\b")]),
    ("recruiter_outreach", 0.65, [
        _P(r"\b(came across|found|saw|impressed by) your (profile|background|experience|cv|resume)\b"),
        _P(r"\b(exciting|great|new) (opportunit|role|position)\b.{0,200}\b(interested|open to|chat|call)\b"),
        _P(r"\bare you open to\b.{0,80}\b(role|opportunit|position)"), _P(r"\bi('m| am) (a |the )?(recruiter|talent partner|headhunter)\b"),
        _P(r"\b(i|we) (am|are) (hiring|recruiting) for\b"),
    ]),
]  # fmt: skip

OTHER_PATTERNS = [
    _P(r"\bjob alert\b"), _P(r"\bjobs? (you may be|that might be) interested\b"), _P(r"\brecommended jobs?\b"),
    _P(r"\bnew jobs? (for you|matching|near)\b"), _P(r"\bnewsletter\b"), _P(r"\bweekly digest\b"),
    _P(r"\b(people|recruiters?) (viewed|looked at) your profile\b"), _P(r"\bunsubscribe\b.{0,40}\balerts?\b"),
]  # fmt: skip

# Company and role, read from the subject (and the first lines of the body).
_ROLE = r"(?P<role>[A-Z][\w/&+.()' -]{1,80}?)"
_CO = r"(?P<co>[A-Z0-9][\w&.'’ -]{1,60}?)"
_END = r"(?=\s*(?:[!.,:;|–—-]\s|[!.]?$|\s+(?:has|have|is|was|team|position|role|and|at|in|-)\b))"
COMPANY_ROLE_PATTERNS = [
    _M(rf"\b(?i:applying|application|applied|interest) (?:to|for|at) (?:the )?{_ROLE} (?:position |role |job )?(?:at|with) {_CO}{_END}"),
    _M(rf"\b{_ROLE} (?:position |role )?at {_CO}{_END}"),
]  # fmt: skip
COMPANY_PATTERNS = [
    _M(rf"\b(?i:applying|application|applied|interest) (?:to|at|with) {_CO}{_END}"),
    _M(rf"\b(?:from|at|with|join) (?:the )?{_CO} (?:team|talent|recruiting|hiring)\b"),
    _M(rf"\b(?i:careers?) at {_CO}{_END}"),
    _M(rf"\s[|–—-] {_CO}$"),  # "Offer letter - Fernway"
    _M(rf"\b(?i:interview) (?:with|at) {_CO}(?=\s*(?:[@(|–—-]|$|\s+(?:for|on)\b))"),
]  # fmt: skip
ROLE_PATTERNS = [
    _M(rf"\b(?:for|of) (?:the|our|an?) {_ROLE} (?:position|role|job|opening|vacancy)\b"),
    _M(rf"\b(?i:update|regarding|re|status) (?:on|of|about|:) (?:your application for )?(?:the )?{_ROLE}{_END}"),
    _M(rf"\b(?i:application) (?:for|to) (?:the )?{_ROLE}(?: position| role)?{_END}"),
]  # fmt: skip

_SENDER_NOISE = re.compile(
    r"\b(recruiting|recruitment|talent( acquisition| team)?|careers?|hiring( team)?|hr|jobs|people( team)?|"
    r"no[- ]?reply|notifications?|team|via \w+|at|@.*)\b",
    re.I,
)
_GENERIC_NAMES = {"", "greenhouse", "lever", "workday", "ashby", "linkedin", "indeed", "notifications", "noreply"}


@dataclass
class Classification:
    label: str
    confidence: float
    method: str  # rule | learned | llm
    reason: str
    company: str | None = None
    role_title: str | None = None
    ats: str | None = None
    job_board: str | None = None
    evidence: list[str] = field(default_factory=list)
    # What the wording has in it, whichever label won.
    offer_wording: bool = False
    refusal_wording: bool = False
    terms_refusal: bool = False

    @property
    def mixed_offer(self) -> bool:
        """An offer and a refusal in one email: only you can tell which it is."""
        return self.offer_wording and (self.label == "rejection" or (self.label == "offer" and self.refusal_wording))


def domain_of(addr: str | None) -> str:
    return (addr or "").rpartition("@")[2].lower()


def _lookup(domain: str, table: dict[str, str]) -> str | None:
    parts = domain.split(".")
    for i in range(len(parts) - 1):
        hit = table.get(".".join(parts[i:]))
        if hit:
            return hit
    return None


def ats_of(addr: str | None) -> str | None:
    return _lookup(domain_of(addr), ATS)


def board_of(addr: str | None) -> str | None:
    return _lookup(domain_of(addr), JOB_BOARDS)


def subject_key(subject: str | None) -> str:
    """Subject with names, numbers and replies removed: 'Re: Interview with Ana (#123)' -> 'interview with'."""
    s = (subject or "").lower()
    s = re.sub(r"^((re|fwd?|aw|wg|tr)\s*:\s*)+", "", s)
    s = re.sub(r"[\d#()\[\]]+", " ", s)
    words = [w for w in re.findall(r"[a-z]+", s) if len(w) > 2][:6]
    return " ".join(words)


def _clean_name(value: str | None) -> str | None:
    if not value:
        return None
    v = re.sub(r"\s+", " ", value).strip(" .,:;-–—'\"’")
    v = re.sub(r"^(the|a|an)\s+", "", v, flags=re.I)
    if not v or len(v) > 80 or v.lower() in _GENERIC_NAMES:
        return None
    return v


def company_from_sender(from_name: str | None, from_addr: str | None) -> str | None:
    """Best guess at the employer from the sender.

    - Hiring systems send as the company: "Brightloom" <no-reply@greenhouse.io> -> Brightloom.
    - Company teams: "Brightloom Recruiting" <jobs@brightloom.com> -> Brightloom.
    - A person at a company domain: "Dana K." <dana@quarryhealth.com> -> Quarryhealth (from the domain).
    """
    raw = (from_name or "").strip()
    has_team_word = bool(_SENDER_NOISE.search(raw))
    cleaned = _clean_name(_SENDER_NOISE.sub(" ", raw))
    if cleaned and (ats_of(from_addr) or has_team_word):
        return cleaned
    domain = domain_of(from_addr)
    if domain and domain not in FREE_MAIL and not ats_of(from_addr) and not board_of(from_addr):
        parts = domain.split(".")
        if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "ac"):
            core = parts[-3]
        else:
            core = parts[-2] if len(parts) >= 2 else parts[0]
        if core not in ("mail", "email", "e", "info", "jobs", "careers"):
            return core.capitalize()
    return None


def extract(subject: str, body: str, from_name: str | None, from_addr: str | None) -> tuple[str | None, str | None]:
    head = subject + "\n" + "\n".join(body.splitlines()[:12])
    company = role = None
    for p in COMPANY_ROLE_PATTERNS:
        m = p.search(head)
        if m:
            company, role = _clean_name(m.group("co")), _clean_name(m.group("role"))
            break
    if not company:
        for p in COMPANY_PATTERNS:
            m = p.search(subject) or p.search(head)
            if m and _clean_name(m.group("co")):
                company = _clean_name(m.group("co"))
                break
    if not role:
        for p in ROLE_PATTERNS:
            m = p.search(head)
            if m:
                role = _clean_name(m.group("role"))
                break
    if company and company.lower() in ("us", "our team", "you", "your"):
        company = None
    if not company:
        company = company_from_sender(from_name, from_addr)
    return company, role


def has_offer_wording(subject: str, body: str) -> bool:
    subject, body = subject.lower(), body.lower()
    if re.search(r"\boffer\b", subject) or OFFER_STATED.search(body):
        return True
    for m in OFFER_NAMED.finditer(body):
        clause = _CLAUSE_END.split(body[max(0, m.start() - 200) : m.start()])[-1]
        if not _NEGATION.search(clause):
            return True
    return False


def classify_rules(subject: str | None, body: str, from_name: str | None, from_addr: str | None, *,
                   bulk: bool = False, has_calendar: bool = False) -> Classification:  # fmt: skip
    subject = subject or ""
    text = (subject + "\n" + body).lower()
    ats, board = ats_of(from_addr), board_of(from_addr)
    company, role = extract(subject, body, from_name, from_addr)
    base = {"company": company, "role_title": role, "ats": ats, "job_board": board}
    base["offer_wording"] = has_offer_wording(subject, body)

    for label, conf, patterns in PATTERNS:
        hits = [p.pattern for p in patterns if p.search(text)]
        if not hits:
            continue
        if len(hits) > 1:  # several independent signals agree: more sure, up to 0.9
            conf = max(conf, min(0.9, conf + 0.04 * (len(hits) - 1)))
        if label == "scheduling" and has_calendar:
            conf = 0.92
        if ats and label in ("application_received", "rejection", "interview_invite"):
            conf = min(0.97, conf + 0.04)
        if label == "recruiter_outreach" and (ats or bulk):
            conf = 0.5  # hiring systems and mailing lists don't do personal outreach
        if label == "interview_invite" and re.search(r"\b(interview|screen|call)\b.{0,40}\b(on|at) \w+day\b", text):
            # could be an invite or a confirmation of one already arranged
            conf = min(conf, 0.7)
        if label == "rejection":
            base["refusal_wording"] = True
            soft = all(h in _SOFT_REFUSALS for h in hits) and not OFFER_WITHDRAWN.search(text)
            if soft and not re.search(r"\b(other candidates|another candidate)\b", text):
                base["terms_refusal"] = bool(REFUSAL_OF_TERMS.search(text))
                if base["offer_wording"]:
                    label, conf = "offer", 0.6  # most likely an offer with bad news in it
        source = f"{ats} template" if ats else "the wording"
        return Classification(
            label, conf, "rule", f"matched {source}: {LABEL_TEXT[label].lower()}", evidence=hits, **base
        )

    if has_calendar:
        return Classification("scheduling", 0.9, "rule", "calendar invitation", **base)
    if any(p.search(text) for p in OTHER_PATTERNS) or (bulk and board):
        return Classification("other", 0.9, "rule", "job alert or newsletter", **base)
    if bulk:
        return Classification("other", 0.7, "rule", "mailing list, no job-related wording found", **base)
    return Classification("other", 0.3, "rule", "no hiring-system template or known wording matched", **base)
