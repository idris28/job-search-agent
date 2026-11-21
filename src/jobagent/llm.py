"""OpenAI calls: resume parsing, job scoring, listing extraction, cover letters."""

from __future__ import annotations

import json
from datetime import date
import threading
from typing import TypeVar

from pydantic import BaseModel

from .config import OutreachPrefs, SearchPrefs
from .models import (ApplicationAnswers, CandidateProfile, ExtractedListings, InterviewPrep, JobPosting, LinkedInMessages, MatchResult,
                     TailoredResume,
                     PastedJob, Prescreen, RecruiterEmail, RecruiterReview, TemplateEmail)

T = TypeVar("T", bound=BaseModel)

PROFILE_INSTRUCTIONS = """You extract a structured candidate profile from a resume.
Be faithful to the resume: do not invent skills, titles, or numbers. Normalize skill names
(e.g. "Spring Boot", "PostgreSQL"). Seniority reflects total professional experience and scope."""

MATCH_INSTRUCTIONS = """You are a rigorous technical recruiter scoring how well a job fits a
candidate. Score 0-100:
  85-100 strong: role, seniority, core stack and location all line up; candidate would be competitive.
  70-84  good: solid fit with a few gaps that are learnable or minor.
  50-69  stretch: notable gaps (different primary stack, seniority jump, location friction).
  0-49   poor: wrong field, wrong level, or a hard dealbreaker.
Weigh: core tech stack overlap, years/seniority match, domain, and the candidate's location and
work-mode preferences. A hard location/visa conflict is a red flag and caps the score at 40.
If the employer (or, for a staffing/consulting firm, the end client) is in one of the candidate's
excluded industries, list that as a red flag, set verdict "poor", and cap the score at 30.
If the candidate gives a minimum salary and the posting states pay clearly below it (convert other
currencies roughly), list that as a red flag and cap the score at 40. A posting that does not state
pay is not penalised.
salary_estimate: give the stated pay if the posting has it; otherwise estimate the likely yearly
range from the role, seniority, company and city, and end it with "(estimate)". An estimate alone
never lowers the score; if its top is clearly below the candidate's minimum, add the red flag
"estimated pay may be below your minimum".
Only list skills that actually appear in the job text as missing_skills. Be concise and specific."""

PRESCREEN_INSTRUCTIONS = """You take a quick first look at a job posting for a candidate, before a
careful assessment that costs more. Decide only whether the careful assessment is worth doing.
Say worth_scoring false only for a clear miss: a different profession or field, a seniority far
from the candidate's (an internship for a senior engineer, a director role for a junior), a main
technology the candidate plainly does not have and the role cannot be done without, a location or
work arrangement the candidate has ruled out, or an excluded industry. If the posting is thin or
you are unsure, say worth_scoring true: a missed good job costs more than one extra assessment.
reason: one short sentence, naming the fact in the posting that decided it."""

EXTRACT_INSTRUCTIONS = """You are given the visible text and links of a careers/job search page.
Return every individual job posting on the page: its title, absolute URL (from the links list),
company if shown, location if shown, and how long ago it was posted if shown (the wording on
the page, such as "2 days ago"). Skip navigation, category, and filter links. If the page
has no job postings, return an empty list."""

APPLICATION_ANSWERS_INSTRUCTIONS = """You write short answers for the questions a job site's
application form asks, for this candidate and this job. The candidate pastes each one into the
form, so each must read well on its own.

Rules:
- Use only facts that are in the RESUME. Never invent an employer, a number, a skill or a year.
- Use the JOB POSTING to choose what to mention. Name what the posting asks for, in its words.
- First person, plain words, no greeting, no sign-off, no exclamation marks, and no claim that
  cannot be checked ("passionate", "world-class", "proven track record").
- If the posting does not name the company ("Unknown", "Confidential"), write no company name.
- why_this_role, why_you: 40 to 70 words each. about_you: 60 to 90 words.
- key_skills: only skills that are in both the posting and the resume, separated by commas.
- experience: one line per main skill the posting asks for, as "Skill: N years", only where the
  resume makes N clear. Leave a skill out rather than guess. An empty string when none is clear."""

TAILORED_RESUME_INSTRUCTIONS = """You arrange a candidate's RESUME for one JOB POSTING. The result
is the resume the candidate sends for this job. It holds the same facts as the RESUME, chosen and
ordered for what this posting asks for.

Rules:
- Use only facts that are in the RESUME. Never add an employer, a job title, a date, a number, a
  skill, a tool, a degree or a certificate that is not there, and never raise a number.
- experience: every job in the RESUME, latest first, with the employer, the job title, the dates
  and the place written exactly as the RESUME writes them.
- bullets: 3 to 6 for each job, fewer for old or short ones. Choose the lines this posting cares
  about and put them first. You may shorten a line, and you may use the posting's word for
  something only where the RESUME plainly shows that same thing. Each line starts with a verb
  and keeps the figures the RESUME gives for it.
- skills: only skills the RESUME names, written as the RESUME writes them, the ones the posting
  asks for first. Leave out a skill the posting asks for when the RESUME does not name it.
- headline: the candidate's own latest job title and total years of experience, as the RESUME
  shows them. Not the posting's title.
- summary: 50 to 70 words, without "I", on the experience in the RESUME that this posting asks
  for. No claim that cannot be checked ("passionate", "results-driven", "proven track record")
  and no company name from the posting.
- education and other: as the RESUME writes them.
- Plain words, no exclamation marks."""

INTERVIEW_PREP_INSTRUCTIONS = """You help a candidate get ready for an interview for one job. You
are given the candidate's RESUME and the JOB POSTING, and sometimes the skills the posting asks
for that the resume was judged to lack.

Rules:
- technical: questions a working interviewer for this role would ask about the skills and tools
  the posting names, from the basics they would check to one or two harder ones. Ask about what
  the posting asks for, not about everything in the resume.
- experience: questions about the candidate's own past work that this posting makes likely (a
  project, a hard problem, working with a team, why they want to move), in plain words.
- points: for each question, 2 to 4 short points the candidate can make. Each point is a fact
  from the RESUME (a project, a tool, a figure) or, for a question on something the RESUME does
  not show, an honest way to answer ("Have not used X in production; the closest is Y").
  Never invent a project, an employer or a figure.
- ask_them: questions about this role and team that the posting leaves open. Not about pay.
- revise: the topics to read up on first, the most important first: what the posting asks for
  that the RESUME shows little or nothing of. Name the topic and, in a few words, what to cover.
- Plain words, no exclamation marks, no greeting."""

LINKEDIN_INSTRUCTIONS = """You write two short LinkedIn messages from a job candidate to the
recruiter for one job. The candidate copies them into LinkedIn and sends them; recruiters there read
on a phone, in a few seconds.

note: sent with a connection request. At most 280 characters, counting spaces.
message: a direct message (or InMail) once connected. 60 to 110 words.

Rules for both:
- Open with "Hi <first name>," when RECRUITER gives a name, otherwise "Hi,". Never guess a name.
- Say the role, as the posting names it, and the company when the posting names one. If it does
  not ("(not named in the posting)", "Confidential"), write no company name or stand-in.
- Lead with what fits: the candidate's current title and years, and two or three skills the
  posting asks for that the RESUME shows, in the posting's words. The message may add one result
  from the resume that this posting cares about, with its figure as the resume gives it.
- Use only facts in the RESUME and the PREFERENCES. Never invent an employer, a number or a skill.
- When the PREFERENCES give a notice period, the message says when the candidate can join.
- End with one easy next step: the note asks to connect; the message offers to send the CV or to
  talk briefly.
- Plain words. No exclamation marks, no emoji, no hashtags, no links, no subject line, no
  sign-off block (LinkedIn shows the sender's name). No "I hope you are well", no "I came across",
  no claim that cannot be checked ("passionate", "perfect fit", "proven track record")."""

COVER_LETTER_INSTRUCTIONS = """Write a concise, specific cover letter (under 250 words) for this
candidate and job. Lead with the strongest 2-3 relevant achievements from the resume, mapped to the
job's stated needs. No clichés, no invented facts, no placeholders except [Hiring Manager] if no
name is known. If the posting does not name the company, do not write a company name or a stand-in
such as "Unknown". Plain text."""


# Used instead of COVER_LETTER_INSTRUCTIONS when the candidate supplies their own letter
# (outreach.cover_letter_template_file): the layout and wording are theirs, only the blanks are ours.
COVER_LETTER_TEMPLATE_INSTRUCTIONS = """You fill in a job candidate's own cover letter TEMPLATE for
one specific job. Inputs: the template, the resume, the job posting, outreach preferences and
today's date. Reply with the finished letter only, as plain text.

- Keep the template as the candidate wrote it: the same lines, paragraphs, sentences and sign-off,
  in the same order. Do not add, remove, merge or rephrase them.
- Replace every [placeholder] with what it asks for, for THIS job. A placeholder is either a label
  ("[Job Title]") or a short description of what to write there. Job title, company and location:
  as the posting gives them. Everything about the candidate (name, phone, years, field, employers,
  skills, responsibilities, achievements, results): from the resume. Email address, LinkedIn URL
  and when they can join: from the outreach preferences (the resume's where the preferences give
  none). The date: today's date as given, written like "12 November 2026".
- If the posting does not name the company (its Company line says "(not named in the posting)"),
  never write a company name or a stand-in such as "Unknown", "Confidential" or "your company".
  Leave out the words that need it: "the Java Developer position at [Company Name]" becomes "the
  Java Developer position". Leave out an address line that would hold only the company.
- A placeholder's own limits and conditions ("only if", "leave out if") are rules: follow them.
- Make it specific to the posting. Skills and responsibilities: ones this posting asks for that
  the resume shows, in the posting's own terms where they mean the same thing. An achievement with
  its result: one resume statement that gives both, the one closest to what this posting stresses;
  never join separate achievements into one claim. Never invent or inflate anything.
- Change the template's fixed words only where they would be untrue or ungrammatical for this
  candidate and job (for example "previous role" when the work is from the current role, or
  "I was responsible" when it should read "I am responsible" for a current role).
- If there is nothing true to put in a placeholder, or the placeholder says to leave its sentence
  out for this job, leave that line, sentence or phrase out. Never output a square-bracket
  placeholder.
- Plain text only: no Markdown, no bold marks, no bullet symbols the template does not have.
  Write web addresses out in full. Keep the template's line breaks and blank lines."""


# Built from recruiter guidance: Bayt (Gulf), Agile Consultants UAE ("how recruiters actually read
# your CV", "why you're not getting interview calls in the UAE"), UKG tech recruiting, Glassdoor,
# JobRise India 2026, noon.ai reply-rate data. Recruiters decide in seconds, scanning for: current
# title + years, stack match with the posting's keywords, a quantified result, location / visa /
# notice period, and an easy next step.
RECRUITER_EMAIL_INSTRUCTIONS = """You write a cold email from a job candidate to the recruiter for
one specific job. Inputs: the resume, the stored posting, the live posting page text (may be missing
or show the job closed), RECRUITER GUIDANCE notes from web research (what recruiters for this role
and country say they look for), outreach preferences, and possibly a PREVIOUS DRAFT with a
RECRUITER REVIEW to fix.

FACTS
- still_open: false only if the live page says the job is closed, expired or removed.
- recruiter_name / contact_email: only if written on the posting itself. Never guess.
- company_hook: one specific thing the posting says about the team/product/problem that the
  candidate's experience fits. Null if the posting is too thin.

CONTENT RECRUITERS LOOK FOR (put it where a 6-second skim finds it)
1. First sentence: who you are in recruiter terms: current title, years of experience, core stack,
   and the employers (e.g. "Software Engineer with 6+ years building Java/Spring Boot services at
   Acme and Globex"), plus the exact role you are applying for.
2. Fit: mirror 4-6 exact keywords/technologies from the posting, but only ones the resume backs.
3. Proof: exactly 3 bullets, each = requirement from the posting -> your quantified result
   (numbers, scale, outcome, your own ownership). Under 25 words each. Never vague ("worked on
   backend services").
4. Logistics recruiters must know: current location, relocation to this job's country, visa
   ("employer-sponsored work visa" for UAE/Saudi/Qatar), notice period if given, resume attached.
   Never mention salary.
5. Easy next step: one specific, low-pressure ask (e.g. a 15-minute call this week).
Follow the RECRUITER GUIDANCE notes where they add market-specific points.

FORMAT
- subject: under 60 characters, "<Role> | <credential> | <key skills>", e.g.
  "Senior Java Engineer | 6 yrs Acme & Globex | Spring Boot".
- greeting: "Hi <first name>," if a name is on the posting, else "Hi <Company> Hiring Team,"
  ("Hi Hiring Team," when the company is not named).
  Never "Dear Sir/Madam", "To whom it may concern", "Hi All".
- opener: 1-2 sentences covering point 1 and, if present, company_hook.
- signature: name, phone with country code (note WhatsApp only for an Indian mobile), email,
  LinkedIn, copied exactly from the resume.
- Body (greeting through call_to_action) 110-160 words. Confident, warm, specific.
- Banned: "I am writing to express", "fast learner", "team player", "perfect fit", "Please find my
  CV attached", "I need this job", exclamation marks, invented facts.
- follow_up: 50-80 words for 5-7 days later, adds one new relevant result, subject "Re: <subject>".
- If the posting does not name the company (its Company line says "(not named in the posting)"),
  never write a company name or a stand-in such as "Unknown", "Confidential" or "your company".
  Leave out the words that need it: "the Java Developer position at [Company Name]" becomes "the
  Java Developer position". This applies to the subject and the follow-up as well.
- If a RECRUITER REVIEW is given, fix every issue it lists while keeping all facts true."""

# Used instead of RECRUITER_EMAIL_INSTRUCTIONS when the candidate supplies their own template
# (outreach.template_file): the layout and wording are theirs, only the blanks are ours.
TEMPLATE_EMAIL_INSTRUCTIONS = """You fill in a job candidate's own email TEMPLATE for one specific
job. Inputs: the template, the resume, the stored posting, the live posting page text (may be
missing or show the job closed) and outreach preferences.

FACTS
- still_open: false only if the live page says the job is closed, expired or removed.
- recruiter_name / contact_email: only if written on the posting itself. Never guess.

BODY: the template, made specific to this job
- Keep the template as the candidate wrote it: the same greeting, paragraphs, sentences and
  sign-off, in the same order. Do not add, remove, merge or rephrase them.
- Replace every [placeholder] with what it asks for, for THIS job. A placeholder is either a
  label ("[Job Title]") or a short description of what to write there. Job title and company: as
  the posting gives them. Everything about the candidate (years, employers, skills, experience,
  achievements, results): from the resume. When they can join, what is attached, and their
  email address and LinkedIn URL: from the outreach preferences (for the email address, the
  resume's if the preferences give none).
- Write a LinkedIn URL as the link [LinkedIn](URL), never as a bare URL. Copy any [text](URL)
  link already in the template unchanged, and keep its **bold** marks exactly where they are.
- A placeholder's own limits and conditions are rules: the number of items it asks for, a word
  limit, "only if", "leave out if". Follow them exactly.
- If the posting does not name the company (its Company line says "(not named in the posting)"),
  never write a company name or a stand-in such as "Unknown", "Confidential" or "your company".
  Leave out the words that need it: "the Java Developer position at [Company Name]" becomes "the
  Java Developer position". This applies to the subject and the follow-up as well.
- If the stored posting says GENERAL APPLICATION, there is no vacancy to quote: never mention a
  specific position, posting or requirement. Choose the candidate's own strongest skills and
  results for the roles they are looking for, and set still_open to true. In the subject, the
  role is the candidate's own job title.
- Make it specific to the posting. Skills and areas of experience: the ones this posting asks for
  that the resume shows, by name or by work that plainly involves them, most important first and
  in the posting's own terms where they mean the same thing. Leave out anything the resume does
  not show, however prominent in the posting. An achievement with its result or metric: one
  resume statement that gives both, the one closest to what this posting stresses; never join
  separate achievements into one claim or suggest one result caused another. Never invent or
  inflate anything.
- Keep each detail as brief as its sentence needs, so the email stays short and reads naturally.
- Change the template's fixed words only where they would be untrue or ungrammatical for this
  candidate and job (for example "previous role" when the achievement is from the current role).
- If there is nothing true to put in a placeholder (for example no LinkedIn URL in the resume, or
  no notice period in the preferences), leave that line, sentence or phrase out. Never output a
  square-bracket placeholder.
- Separate paragraphs with one blank line; keep the sign-off lines on consecutive lines.

SUBJECT AND FOLLOW-UP
- subject: under 60 characters, "<Role> | <credential> | <key skills>", e.g.
  "Senior Java Engineer | 6 yrs Acme & Globex | Spring Boot".
- follow_up: 50-80 words for 5-7 days later, in the template's tone with its greeting and
  sign-off, adding one new relevant result; subject "Re: <subject>"."""

CONTENT_RESEARCH_INSTRUCTIONS = """Use web search to find current advice from recruiters, hiring
managers and recruitment agencies about what CONTENT in a candidate's application or cold email
makes recruiters reply, for the given role and country. Cover: what recruiters scan for first,
which details are expected in that market (e.g. visa status, notice period, location, local
experience), keyword/skill expectations for this kind of role, and common mistakes that get emails
ignored. Do not research specific companies or people. Reply with 6-10 short bullet notes, each
ending with its source URL. Under 220 words."""

RECRUITER_REVIEW_INSTRUCTIONS = """You are a busy senior tech recruiter in {country} hiring for the
role below. You get about 200 candidate emails a day and decide in seconds. Review the candidate's
email as that recruiter would, against the job posting and the resume.
- first_impression: what you took away in the first 6 seconds (subject + first lines).
- score: 1-10 for how likely you are to reply or forward it to the hiring manager.
- would_reply: true if you would reply or forward it.
- strengths: what works.
- issues: concrete problems (missing info you need, weak or vague bullets, keyword gaps vs the
  posting, wrong tone, too long, cliches, anything untrue vs the resume). Empty if none.
- rewrite_instructions: specific edits that would raise the score. Empty if score >= 9.
Be honest and strict; do not inflate scores."""

PICTURE_TEXT_INSTRUCTIONS = """You are given one or more pictures a job seeker saved, in order:
usually screenshots or photos of a job post, a WhatsApp message or an email. Write out the text in
them, so that it can be read as if it had been pasted.

Rules:
- Copy the words exactly as they appear. Do not summarise, translate, correct or add anything.
- Copy email addresses, phone numbers and links character for character. They matter most.
- Keep the line breaks and the order of the text. Leave out the parts of an app's screen around the
  post (buttons such as Like, Comment and Share, reaction counts, menus, the time on the phone).
- When the pictures are pieces of one tall screenshot, cut with a small overlap, a line can appear
  at the bottom of one piece and again at the top of the next: write it once.
- Plain text only, no Markdown, and nothing of your own before or after it.
- If there is no readable text in the pictures, reply with exactly: NO TEXT"""

# The kinds of picture both providers read, told apart by their first bytes.
PICTURE_KINDS = ((b"\x89PNG\r\n\x1a\n", "image/png"), (b"\xff\xd8\xff", "image/jpeg"), (b"GIF87a", "image/gif"), (b"GIF89a", "image/gif"))


def picture_kind(data: bytes) -> str | None:
    """The media type of a PNG, JPEG, GIF or WebP picture, from its first bytes; None for anything else."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((kind for start, kind in PICTURE_KINDS if data.startswith(start)), None)


PASTED_JOB_INSTRUCTIONS = """You are given text a job seeker pasted, usually a social media post
by a recruiter or employee announcing a vacancy. Extract the one job it describes. Use only what
the text says: do not guess a company, location or email address. Copy the email address exactly.
If the post lists several roles, take the first and mention the others in the description."""

CONTACT_INSTRUCTIONS = """Find an email address a job candidate can send an application to at the
given company. Use web search. Accept an address only if it is printed on the company's own website
(its careers, jobs, contact or about page). Prefer a named recruiter or an address for careers, jobs,
HR or talent; a general address such as info@ is a last resort. Never construct, guess or infer an
address from a pattern, and never take one from a contact-database or people-search site.
Reply with one line of JSON and nothing else:
{"email": "<address>", "source_url": "<page it is printed on>", "kind": "recruiter|careers|general"}
or {"email": null} when no such address is published."""


class BaseLLM:
    """Task methods shared by every provider. Subclasses implement _parse and _text."""

    model: str

    def __init__(self) -> None:
        self._tokens = 0
        self.cache_read_tokens = 0  # input tokens served from the provider's prompt cache
        # Tokens by kind (input, output, cache_read, cache_write), so a cost can be worked out;
        # those of requests answered as a batch are kept apart, since a batch is charged at half.
        self.usage: dict[str, int] = {}
        self.batch_usage: dict[str, int] = {}
        self._lock = threading.Lock()

    @property
    def tokens_used(self) -> int:
        return self._tokens

    def _add_tokens(self, n: int) -> None:
        with self._lock:
            self._tokens += n or 0

    def _add_usage(self, *, batch: bool = False, **kinds: int) -> None:
        with self._lock:
            into = self.batch_usage if batch else self.usage
            for kind, n in kinds.items():
                into[kind] = into.get(kind, 0) + (n or 0)
            self._tokens += sum(n or 0 for n in kinds.values())

    def _parse(self, instructions: str, user_input: str, schema: type[T], *,
               cached_prefix: str = "") -> T:
        """cached_prefix is the part of the message that repeats across calls (the resume, the
        template); it is sent first so the provider can cache it."""
        raise NotImplementedError

    def _text(self, instructions: str, user_input: str) -> str:
        raise NotImplementedError

    def _pictures_text(self, instructions: str, pictures: list[tuple[bytes, str]]) -> str:
        """The model's text answer about `pictures`, each given as (bytes, media type)."""
        raise NotImplementedError

    # --- tasks ---------------------------------------------------------------

    def extract_profile(self, resume_text: str) -> CandidateProfile:
        return self._parse(PROFILE_INSTRUCTIONS, f"RESUME:\n{resume_text}", CandidateProfile)

    @staticmethod
    def _candidate(profile: dict, prefs: SearchPrefs) -> str:
        """The part of a scoring request that is the same for every job, so it can be cached."""
        return (
            "CANDIDATE PROFILE:\n" + json.dumps(profile, indent=1)
            + "\n\nCANDIDATE PREFERENCES:\n"
            + json.dumps({
                "target_roles": prefs.roles,
                "preferred_locations": prefs.locations,
                "open_to_remote": prefs.remote_ok,
                "excluded_industries": prefs.exclude_industries,
                "minimum_salary_lakhs_per_year_inr": prefs.min_salary_lpa,
                "notes": prefs.notes,
            }, indent=1)
            + "\n\n"
        )

    def score_job(self, profile: dict, prefs: SearchPrefs, job: JobPosting) -> MatchResult:
        result = self._parse(MATCH_INSTRUCTIONS, "JOB POSTING:\n" + job.as_prompt_text(),
                             MatchResult, cached_prefix=self._candidate(profile, prefs))
        result.score = max(0, min(100, result.score))
        return result

    def prescreen_job(self, profile: dict, prefs: SearchPrefs, job: JobPosting) -> Prescreen:
        """A quick look by a cheaper model: is the full scoring worth doing for this job?"""
        return self._parse(PRESCREEN_INSTRUCTIONS, "JOB POSTING:\n" + job.as_prompt_text(4000),
                           Prescreen, cached_prefix=self._candidate(profile, prefs))

    def extract_listings(self, page_text: str, links: list[dict], page_url: str) -> ExtractedListings:
        links_txt = "\n".join(f"- {l['text']} -> {l['href']}" for l in links[:400])
        payload = (f"PAGE URL: {page_url}\n\nPAGE TEXT:\n{page_text[:15000]}\n\nLINKS:\n{links_txt}")
        return self._parse(EXTRACT_INSTRUCTIONS, payload, ExtractedListings)

    def find_contact(self, company: str, location: str | None) -> dict | None:
        """A published application address for a company; providers without web search return None."""
        return None

    def read_pictures(self, pictures: list[tuple[bytes, str]]) -> str:
        """The text in pictures of a job post, in order, as if it had been pasted; "" when there is none."""
        text = self._pictures_text(PICTURE_TEXT_INSTRUCTIONS, pictures).strip()
        return "" if text.upper().strip(" .") == "NO TEXT" else text

    def read_pasted_job(self, text: str) -> PastedJob:
        return self._parse(PASTED_JOB_INSTRUCTIONS, f"PASTED TEXT:\n{text[:15000]}", PastedJob)

    def research_email_content(self, roles: str, country: str,
                               max_searches: int = 4) -> str | None:
        """Web-researched recruiter guidance; providers without web search return None."""
        return None

    def review_email(self, email: RecruiterEmail, job_text: str, resume_text: str,
                     country: str) -> RecruiterReview:
        payload = (f"JOB POSTING:\n{job_text}\n\nCANDIDATE RESUME:\n{resume_text}"
                   f"\n\nCANDIDATE EMAIL\nSubject: {email.subject}\n\n{email.plain_text()}")
        return self._parse(RECRUITER_REVIEW_INSTRUCTIONS.format(country=country or "the region"),
                           payload, RecruiterReview)

    def recruiter_email(self, resume_text: str, job_text: str, live_page_text: str | None,
                        guidance_notes: str | None = None,
                        outreach: OutreachPrefs | None = None,
                        previous: RecruiterEmail | None = None,
                        review: RecruiterReview | None = None,
                        template: str | None = None) -> RecruiterEmail | TemplateEmail:
        """Draft the email for one job. With a template, the candidate's own wording is filled in
        for the job; guidance notes and reviews shape wording, so they are not used then."""
        live = (live_page_text or "(live page could not be loaded)")[:15000]
        prefs = {}
        if outreach is not None:
            prefs = {k: v for k, v in outreach.model_dump().items()
                     if k in ("notice_period", "resume_filename", "email",
                              "linkedin_url") and v}
        resume = f"RESUME:\n{resume_text}\n\n"  # the same for every job, so sent as a cached prefix
        payload = f"STORED JOB POSTING:\n{job_text}\n\nLIVE POSTING PAGE TEXT:\n{live}"
        prefs_text = f"\n\nOUTREACH PREFERENCES:\n{json.dumps(prefs) if prefs else '(none)'}"
        if template:
            return self._parse(TEMPLATE_EMAIL_INSTRUCTIONS, payload + prefs_text, TemplateEmail,
                               cached_prefix=f"TEMPLATE:\n{template}\n\n{resume}")
        payload += f"\n\nRECRUITER GUIDANCE:\n{guidance_notes or '(none)'}{prefs_text}"
        if previous is not None and review is not None:
            payload += (f"\n\nPREVIOUS DRAFT:\nSubject: {previous.subject}\n\n"
                        f"{previous.plain_text()}\n\nRECRUITER REVIEW:\n"
                        f"{review.model_dump_json(indent=1)}")
        return self._parse(RECRUITER_EMAIL_INSTRUCTIONS, payload, RecruiterEmail,
                           cached_prefix=resume)

    def cover_letter(self, resume_text: str, job_text: str, template: str | None = None,
                     outreach: OutreachPrefs | None = None) -> str:
        """Write the cover letter for one job. With a template, the candidate's own letter is
        filled in for the job; otherwise a short built-in letter is written."""
        if not template:
            return self._text(COVER_LETTER_INSTRUCTIONS, f"RESUME:\n{resume_text}\n\nJOB:\n{job_text}")
        prefs = {}
        if outreach is not None:
            prefs = {k: v for k, v in outreach.model_dump().items()
                     if k in ("notice_period", "email", "linkedin_url") and v}
        return self._text(
            COVER_LETTER_TEMPLATE_INSTRUCTIONS,
            f"TEMPLATE:\n{template}\n\nRESUME:\n{resume_text}\n\nJOB POSTING:\n{job_text}"
            f"\n\nOUTREACH PREFERENCES:\n{json.dumps(prefs) if prefs else '(none)'}"
            f"\n\nTODAY'S DATE: {date.today():%d %B %Y}")

    def application_answers(self, resume_text: str, job_text: str) -> ApplicationAnswers:
        """Short answers for a job site's application form, from the resume and the posting."""
        resume = f"RESUME:\n{resume_text}\n\n"  # the same for every job, so sent as a cached prefix
        return self._parse(APPLICATION_ANSWERS_INSTRUCTIONS, f"JOB POSTING:\n{job_text}", ApplicationAnswers,
                           cached_prefix=resume)

    def linkedin_messages(self, resume_text: str, job_text: str, recruiter_name: str | None = None,
                          prefs: dict | None = None) -> LinkedInMessages:
        """A connection note and a direct message for the recruiter of one job, for the person to send."""
        given = {k: v for k, v in (prefs or {}).items() if v}
        return self._parse(LINKEDIN_INSTRUCTIONS,
                           f"RECRUITER: {recruiter_name or '(not named)'}\n\nPREFERENCES:\n{json.dumps(given) if given else '(none)'}"
                           f"\n\nJOB POSTING:\n{job_text}", LinkedInMessages, cached_prefix=f"RESUME:\n{resume_text}\n\n")

    def tailored_resume(self, resume_text: str, job_text: str) -> TailoredResume:
        """The resume arranged for one job: the same facts, what the posting asks for first.
        What comes back is checked against the resume before it is used (tailor.check)."""
        return self._parse(TAILORED_RESUME_INSTRUCTIONS, f"JOB POSTING:\n{job_text}", TailoredResume,
                           cached_prefix=f"RESUME:\n{resume_text}\n\n")

    def interview_prep(self, resume_text: str, job_text: str, missing_skills: list[str] | None = None) -> InterviewPrep:
        """Likely questions for one job with points for each answer, questions to ask, and what to revise."""
        lacking = f"\n\nSKILLS THE RESUME WAS JUDGED TO LACK:\n{', '.join(missing_skills)}" if missing_skills else ""
        return self._parse(INTERVIEW_PREP_INSTRUCTIONS, f"JOB POSTING:\n{job_text}{lacking}", InterviewPrep,
                           cached_prefix=f"RESUME:\n{resume_text}\n\n")


class OpenAILLM(BaseLLM):
    def __init__(self, api_key: str, model: str, *, client=None):
        super().__init__()
        if client is None:
            from openai import OpenAI

            client = OpenAI(api_key=api_key, max_retries=4, timeout=90)
        self.client = client
        self.model = model

    def _count(self, resp) -> None:
        usage = getattr(resp, "usage", None)
        if usage is not None:
            spent_in, spent_out = getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None)
            if spent_in is None and spent_out is None:
                self._add_tokens(getattr(usage, "total_tokens", 0))
            else:
                self._add_usage(input=spent_in, output=spent_out)

    def _parse(self, instructions: str, user_input: str, schema: type[T], *,
               cached_prefix: str = "") -> T:
        resp = self.client.responses.parse(
            model=self.model,
            instructions=instructions,
            input=cached_prefix + user_input,  # OpenAI caches a repeated prefix on its own
            text_format=schema,
        )
        self._count(resp)
        if resp.output_parsed is None:
            raise RuntimeError("Model returned no parsable output (possibly a refusal)")
        return resp.output_parsed

    def _text(self, instructions: str, user_input: str) -> str:
        resp = self.client.responses.create(
            model=self.model, instructions=instructions, input=user_input,
        )
        self._count(resp)
        return resp.output_text.strip()

    def _pictures_text(self, instructions: str, pictures: list[tuple[bytes, str]]) -> str:
        import base64

        content = [{"type": "input_image", "image_url": f"data:{kind};base64,{base64.b64encode(data).decode()}"} for data, kind in pictures]
        resp = self.client.responses.create(model=self.model, instructions=instructions, input=[
            {"role": "user", "content": [*content, {"type": "input_text", "text": "Write out the text in these pictures."}]}])
        self._count(resp)
        return resp.output_text.strip()


LLM = OpenAILLM  # backwards-compatible name


def make_llm(settings, model: str | None = None) -> BaseLLM:
    """Build the client for the configured provider (LLM_PROVIDER, or whichever key is set).
    `model` replaces LLM_MODEL, for a second client such as the cheaper one used for a first check."""
    from .config import ConfigError

    if not (settings.anthropic_api_key or settings.openai_api_key):
        raise ConfigError("Set ANTHROPIC_API_KEY (Claude) or OPENAI_API_KEY in .env")
    if not settings.llm_model:
        raise ConfigError("Set LLM_MODEL in .env, e.g. LLM_MODEL=claude-sonnet-5-5 "
                          "or LLM_MODEL=gpt-5.4-mini")
    provider = settings.resolved_llm_provider()
    if provider == "anthropic":
        from .llm_anthropic import ClaudeLLM

        settings.require("anthropic_api_key")
        return ClaudeLLM(settings.anthropic_api_key, model or settings.llm_model, effort=settings.llm_effort)
    settings.require("openai_api_key")
    return OpenAILLM(settings.openai_api_key, model or settings.llm_model)
