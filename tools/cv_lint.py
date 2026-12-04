"""Mechanical form checks for CV and cover-letter text. No LLM here.

    python tools/cv_lint.py master              # the master CV + cover blocks: register problems in the lines
    python tools/cv_lint.py <application folder> # a tailored.json: register + section rules

The rules are in .claude/skills/tailor-application/writing-rules.md. This finds what a pattern can find (meta-commentary,
hedges, dangling hyphens, stacked hedges, repeated phrases, capitalisation, missing static sections or skills rows, a role cut
too thin, an achievement that restates an experience bullet, a Profile that is mostly the master's text). Tone, tense and whether a section does its job are the copy-editor
reviewer's (application-review). Returns (errors, warnings) of plain strings; jd_check.py tailor fails on the errors.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from jobradar.career import Career, load_career  # noqa: E402

# (pattern, message): a CV or letter line must not contain these.
BANNED = [
    (r"\([^)]*\b(too|not yet|yet to|unmeasured|no measured|early days)\b[^)]*\)", "a parenthetical that admits a limit: the stories carry limits, the CV does not"),
    (r"\b(afterwards|came (later|first|before|after)|followed later)\b", "chronology aside: belongs in a story"),
    (r"\((?:from|of|in|at) other [^)]*\)|,\s*from other \w+\b", "a parenthetical about where people came from: usually implied, cut it"),
    (r"\bfrom (?:about|around|roughly|approximately) .{3,40} to (?:about|around|roughly|approximately)\b", "informal \"from about X to about Y\": state the result once"),
    (r"\b\w+-\s+and\s+\w+-\w+", "dangling hyphen (\"passenger- and customer-data\"): drop the hyphens"),
    # Casual talk (the user's rule, 2026-10-01): a draft is written prose, not speech.
    (r"\b(I|we) (?:do not|don't|won't|will not|can't|cannot) (?:have|know|make|claim)\b", "spoken disclaimer (\"I don't have ...\"): state what was done; limits belong in the stories"),
    (r"\byet\s*[.;,)]|\b(?:a lot|kind of|sort of|pretty (?:much|good)|really|basically)\b|\bmuch (?:less|more|faster|better)\b", "casual phrasing (\"yet\", \"a lot\", \"much less\", \"really\"): write it as plain, specific prose"),
]
# Decided wording (\"expedited\", \"go-live fast approaching\" ...) is data, not code: writing-rules.md section 7, read by the reviewers.
# Only in prose lines (P, B, C, S): the acronym belongs in Skills.
RAG_PROSE = re.compile(r"\(RAG\)|\bRAG\b")
STACKED_HEDGE = re.compile(r"\b(about|around|approximately|roughly)\b", re.I)
# Product and technology names that really are camel-cased; any other lowercase-to-uppercase join is two words run together.
CAMEL_OK = {"AppSec", "CloudWatch", "DPoP", "GenAI", "JavaScript", "LiteLLM", "TypeScript", "UltraViolet", "WebRTC", "mTLS", "SaaS", "HackerOne", "GitHub", "GitLab", "LinkedIn", "OAuth", "OpenAPI", "GraphQL", "DevOps", "DevSecOps", "PostgreSQL", "MySQL", "MongoDB", "NodeJS", "PowerShell", "SonarQube", "CrowdStrike", "SentinelOne", "ServiceNow", "BitLocker", "OpenAI", "ChatGPT", "SecOps", "AppSec", "iOS", "macOS", "eBPF", "OpenID", "OpenSSL", "ThreatModeler", "IriusRisk", "BurpSuite"}
LABEL_ONLY = re.compile(r"^\s*(?:\w+\s+){0,2}briefed\b", re.I)
MEDIUM = re.compile(r"medium\.com", re.I)
# Soft-skill filler (the user's rule, 2026-10-01): every CV says it, a filter matches nothing on it, and only evidence counts.
FILLER = re.compile(r"\b(team player|strong (?:communication|interpersonal)|excellent (?:communication|interpersonal)|hard-?working|detail-oriented|self-motivated|results-driven|go-getter|fast learner|passionate about)\b", re.I)
# Category words instead of names (rule 14): an exact-phrase screen matches the tool, standard or language, not "scripting ability".
VAGUE = re.compile(r"\b(familiar(?:ity)? with|knowledge of|exposure to|(?:scripting|networking|coding|programming) (?:skills|ability)|(?:security|industry) certifications?|(?:various|multiple|several) (?:tools|frameworks|platforms|languages)|experience (?:with|in) (?:various|multiple|several))\b", re.I)
STOP = set("a an the of and or to in on for with by as at from that which this it its their our my into over across is are was were be been being have has had".split())


def _content_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9+/'-]{3,}", text.lower()) if w not in STOP}


def _phrases(text: str) -> set[tuple]:
    """Content three-word phrases of a line (no "and", not all stop words): what the within-line check counts."""
    words = re.findall(r"[a-z']+", re.sub(r"https?://\S+", " ", text.lower()))
    return {t for i in range(len(words) - 2) if not (set(t := tuple(words[i:i + 3])) <= STOP) and "and" not in t}


def cross_line_repeats(lines: dict[str, str]) -> list[tuple[str, str, str]]:
    """(id, id, phrase) for every three-word phrase two different lines share: the within-line check cannot see these."""
    ids, out = list(lines), []
    ph = {i: _phrases(lines[i]) for i in ids}
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            if shared := sorted(ph[ids[a]] & ph[ids[b]]):
                out.append((ids[a], ids[b], " ".join(shared[0])))
    return out


def line_issues(sid: str, text: str) -> tuple[list[str], list[str]]:
    """(errors, warnings) for one CV/letter line."""
    errs, warns = [], []
    for rx, msg in BANNED:
        if re.search(rx, text, re.I):
            errs.append(f"[{sid}] {msg}")
    if sid[0] in "PBCS" and RAG_PROSE.search(text) and sid[0] != "S":
        errs.append(f"[{sid}] \"RAG\" belongs in Skills only, not in a sentence")
    if re.search(r"\b(my|our) own\b", text, re.I):
        warns.append(f"[{sid}] \"my own ...\": cut it if the ownership is implied; keep it only as a contrast")
    if sid[0] in "PB" and re.search(r"\b(I|me|my|we|our)\b", text):
        warns.append(f"[{sid}] first person in a CV line (I/me/my/we/our): the fact belongs in the letter or the stories")
    if sid[0] in "PBK" and FILLER.search(text):
        warns.append(f"[{sid}] soft-skill filler (team player, strong communication ...): say what the person did, or cut it")
    if sid[0] in "PBK" and (m := VAGUE.search(text)):
        warns.append(f"[{sid}] vague category (\"{m.group(0)}\"): name the tool, standard, language or certificate, if the stories back it")
    for tok in re.findall(r"[A-Za-z][A-Za-z0-9]*", re.sub(r"https?://\S+", " ", text)):
        if re.search(r"[a-z][A-Z]", tok) and tok not in CAMEL_OK:
            warns.append(f"[{sid}] \"{tok}\" looks like two words run together (missing space): fix it, or add a real product name to CAMEL_OK")
    if len(STACKED_HEDGE.findall(text)) >= 2:
        warns.append(f"[{sid}] two hedges (about/around) in one line: state the figure once")
    if sid[0] in "PB" and re.search(r"\bcomparable\b", text, re.I) and not re.search(r"\b(usual|typical|normal|than|compared|versus|vs)\b", text, re.I):
        warns.append(f"[{sid}] \"comparable\" without a baseline: say compared with what (\"an assessment's usual delivery\"), writing-rules.md 3.19")
    if sid[0] in "PB" and LABEL_ONLY.match(re.sub(r"^\w+:\s*", "", text)):
        warns.append(f"[{sid}] \"Briefed ...\" shows attendance, not impact: add what the audience did or decided")
    words = re.findall(r"[a-z']+", re.sub(r"https?://\S+", " ", text.lower()))
    seen: dict[tuple, int] = {}
    for i in range(len(words) - 2):
        tri = tuple(words[i:i + 3])
        if not set(tri) <= STOP:
            seen[tri] = seen.get(tri, 0) + 1
    if rep := [" ".join(t) for t, n in seen.items() if n > 1 and not set(t) & {"and"}][:2]:
        warns.append(f"[{sid}] repeats a phrase inside the line: {rep}")
    return errs, warns


def skill_items(text: str) -> list[str]:
    body = text.split(":", 1)[1] if ":" in text else text
    # split on commas outside parentheses
    out, depth, cur = [], 0, ""
    for ch in body:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return [x for x in out + [cur.strip()] if x]


def skill_issues(sid: str, text: str, label: str) -> list[str]:
    bad = []
    for item in skill_items(text):
        # every item starts with a capital letter (the user's rule, 2026-10-01, replacing the lowercase rule): "Secure code review", "AWS"
        if item[:1].islower():
            bad.append(f"[{sid}] skill \"{item}\" starts with a lowercase letter: capitalise it (every item, including the first)")
        if "/" in item and re.search(r"JavaScript/TypeScript", item):
            bad.append(f"[{sid}] list languages separately (\"JavaScript, TypeScript (Node.js)\"), not \"{item}\"")
    return bad


def is_company_level(ctx: str, contexts: list[str]) -> bool:
    name = re.sub(r"\s*\(.*?\)", "", ctx.split(" — ")[0]).strip()
    after = contexts[contexts.index(ctx) + 1:] if ctx in contexts else []
    if len(ctx.split(" — ")) >= 3 and after:
        following = next((c for c in after if c != ctx), "")
        if len(following.split(" — ")) == 2:      # "Company — City — dates" followed by "Title — dates" roles
            return True
    return any(c != ctx and len(c.split(" — ")) >= 3 and name and name in c.split(" — ")[1] for c in contexts)


def long_sentences(text: str, limit: int = 40) -> list[str]:
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) > limit]


def master_issues(career: Career) -> tuple[list[str], list[str]]:
    errs, warns = [], []
    for sid, it in career.items.items():
        if sid[0] in "PBC":   # stories are raw logs: not linted
            e, w = line_issues(sid, it.text)
            errs += e
            warns += w
        if sid[0] == "C":   # a letter copies these, and a letter sentence over 40 words is an error
            for sent in long_sentences(it.text):
                errs.append(f"[{sid}] has a sentence of {len(sent.split())} words (limit 40): split it: \"{sent[:60]}...\"")
        if sid[0] == "K":
            label = it.text.split(":", 1)[0]
            errs += skill_issues(sid, it.text, label)
    loc = career.contact.get("location", "")
    if re.search(r"relocation to\b", loc, re.I):
        errs.append(f"header location \"{loc}\": write \"Open to relocation\" with no destination")
    if MEDIUM.search(career.contact.get("links", "")):
        errs.append("header links carry a Medium link: blog links live in the Projects entry only")
    for sid, it in career.items.items():
        if sid[0] == "B" and re.search(r"\bWebRTC\b", it.text) and not re.search(r"\[[^\]]*WebRTC[^\]]*\]\(https?://", it.text):
            warns.append(f"[{sid}] the WebRTC article needs its own clickable link")
    return errs, warns


def taper_warnings(roles: list[tuple[str, int, int]]) -> list[str]:
    """roles: (name, bullets kept, bullets the master has), most recent first. A more recent role should not
    carry fewer bullets than an older one when it has more to give (the user, 2026-10-02: recency tapers)."""
    out = []
    for (new, kept_new, avail_new), (old, kept_old, _) in zip(roles, roles[1:]):
        if kept_old > kept_new and avail_new > kept_new:
            out.append(f"role \"{new}\" has {kept_new} bullets but the older role \"{old}\" has {kept_old}: taper with recency (the most recent role gets the most, 4-5; the next 3-4; older roles 2-3)")
    return out


BANK_TERM = "a Fortune 100 global financial and banking institution"
DEFINED_BANK = r"fortune 100 (?:global financial and banking institution|bank\b)"   # either form introduces "the bank"


def ad_overlaps(text: str, jd: str) -> list[str]:
    """Runs of five or more words the letter shares with the ad, in order (rule: reword the ad, never copy it). Short runs are skill nouns."""
    wd = lambda t: re.findall(r"[a-z0-9+/']+", t.lower())
    ad, words = wd(jd), wd(text)
    grams = {tuple(ad[i:i + 5]) for i in range(len(ad) - 4)}
    out, i = [], 0
    while i <= len(words) - 5:
        if tuple(words[i:i + 5]) in grams:
            j = i + 5
            while j < len(words) and tuple(words[j - 4:j + 1]) in grams:
                j += 1
            out.append(" ".join(words[i:j]))
            i = j
        else:
            i += 1
    return out


def _stems(sentence: str, skip: set[str]) -> list[str]:
    """Content words of a sentence, crudely stemmed, without stop words and without words every letter shares with the ad (skill nouns, the role title)."""
    out = []
    for w in re.findall(r"[a-z][a-z'-]{3,}", sentence.lower()):
        w = re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 5 else w
        if w not in STOP and w not in skip:
            out.append(w)
    return out


def ad_paraphrases(text: str, jd: str, skip: set[str] = frozenset(), min_pairs: int = 4) -> list[tuple[str, str]]:
    """(letter sentence, ad sentence) pairs where the letter keeps the ad's content words in the ad's order with up to one word between
    (a swapped synonym or a reordered clause does not hide it). Warns only: shared domain words alone can trip it."""
    skip = {re.sub(r"(ing|ed|es|s)$", "", w) if len(w) > 5 else w for w in skip}
    pairs = lambda q: {(q[i], q[j]) for i in range(len(q)) for j in (i + 1, i + 2) if j < len(q)}
    split = lambda t: [x for x in re.split(r"(?<=[.!?])\s+|\n+", t) if len(x.split()) >= 6]
    ad = [(a, pairs(_stems(a, skip))) for a in split(jd)]
    out = []
    for sent in split(text):
        mine = pairs(_stems(sent, skip))
        for a, ap in ad:
            if len(mine & ap) >= min_pairs:
                out.append((sent, a))
                break
    return out


def static_profile() -> bool:
    """"static_profile": true in the profile's config.json: the Profile is the master's, identical on every CV."""
    path = ROOT / os.environ.get("JOBRADAR_PROFILE", "profile") / "config.json"
    try:
        return bool(json.loads(path.read_text(encoding="utf-8")).get("static_profile", False))
    except (OSError, ValueError):
        return False


def tailored_issues(data: dict, career: Career) -> tuple[list[str], list[str]]:
    errs, warns = [], []
    chosen: dict[str, str] = {}
    for sec in data.get("sections", []):
        for b in sec.get("bullets", []) if isinstance(sec, dict) else []:
            if isinstance(b, dict) and "source_id" in b:
                chosen[str(b["source_id"])] = str(b.get("text", ""))
    for sid, text in chosen.items():
        if sid not in career.items:
            continue
        if sid[0] in "PB":
            e, w = line_issues(sid, text)
            errs += e
            warns += w
        if sid[0] == "K":
            errs += skill_issues(sid, text, text.split(":", 1)[0])
    for c in data.get("cover_letter", []):
        if isinstance(c, dict) and "source_id" in c:
            e, w = line_issues(str(c["source_id"]), str(c.get("text", "")))
            errs += e
            warns += w
    # a letter is a fast read: no optional sub-points / sub-bullets (the user, 2026-10-05)
    for c in data.get("cover_letter", []):
        sid = c.get("source_id") if isinstance(c, dict) else None
        if sid and career.has(sid) and "(optional)" in career.items[sid].section:
            errs.append(f"cover letter uses the optional sub-point [{sid}]: a letter is a fast read, so no sub-bullets; say it inside the parent block")
    # no sentence over 40 words in a letter (the user, 2026-10-05: long stacked sentences lose a recruiter)
    for c in data.get("cover_letter", []):
        if isinstance(c, dict) and str(c.get("source_id", ""))[:1] in ("C", "S"):
            for sent in long_sentences(str(c.get("text", ""))):
                    errs.append(f"cover letter [{c['source_id']}] has a sentence of {len(sent.split())} words (limit 40): split it: \"{sent[:60]}...\"")
    # plain language and skim-ability for a recruiter (the user, 2026-10-05, after the Apple review)
    jargon = ("attack surface", "sibling codebase", "confused-deputy", "confused deputy", "xss", "ssrf", "idor", "gateway", "subscriber-push")
    for c in data.get("cover_letter", []):
        if isinstance(c, dict) and str(c.get("source_id", ""))[:1] in ("C", "S"):
            low = str(c.get("text", "")).lower()
            if hits := [w for w in jargon if w in low]:
                warns.append(f"cover letter [{c['source_id']}] uses terms a recruiter may not know {hits}: say what it meant in plain words (the CV keeps the technical terms)")
            if c["source_id"] not in ("C01", "C02", "C12", "C13", "C14") and len(str(c.get("text", "")).split()) > 120:
                warns.append(f"cover letter [{c['source_id']}] is {len(str(c.get('text', '')).split())} words: a block is a fast read, aim for about 100 and keep the top details only")
    # a block covers several angles, so its master title is only a default: each letter labels the angle it uses (the user, 2026-10-05)
    unlabeled = [c.get("source_id") for c in data.get("cover_letter", []) if isinstance(c, dict)
                 and c.get("source_id") not in ("C01", "C02", "C12", "C13", "C14") and not c.get("label")
                 and not (career.has(c.get("source_id", "")) and career.items[c["source_id"]].section)]
    if unlabeled:
        errs.append(f"cover letter blocks {unlabeled} have no label: master cover blocks carry candidate labels, not titles; set a \"label\" naming the job need each block answers in this letter")
    # "the bank" must come after the defined term in the same document (the user, 2026-10-02: B05, B06 and B10 say "the bank")
    cv_lines = [str(b.get("text", "")) for sec in data.get("sections", []) if isinstance(sec, dict)
                for b in sec.get("bullets", []) if isinstance(b, dict)]
    letter_lines = [str(c.get("text", "")) for c in data.get("cover_letter", []) if isinstance(c, dict)]
    jd_file = ROOT / "work" / "jd" / str(data.get("key", "")) / "jd.txt"
    if letter_lines and jd_file.is_file():
        for c in data.get("cover_letter", []):
            for run in ad_overlaps(str(c.get("text", "")) if isinstance(c, dict) else "", jd_file.read_text(encoding="utf-8", errors="ignore")):
                errs.append(f"cover letter [{c.get('source_id')}] copies the ad: \"{run}\" is a run of five or more words from the job description; "
                            "say it in your own words (skill nouns and tool names may stay)")
    if letter_lines and jd_file.is_file():
        jd_text = jd_file.read_text(encoding="utf-8", errors="ignore")
        skill_words = set(re.findall(r"[a-z]{3,}", " ".join(career.items[i].text for i in career.items if i.startswith("K")).lower()))
        try:
            skill_words |= set(re.findall(r"[a-z]{3,}", str(json.loads((jd_file.parent / "meta.json").read_text(encoding="utf-8")).get("title", "")).lower()))
        except (OSError, ValueError):
            pass
        for c in data.get("cover_letter", []):
            for mine, theirs in ad_paraphrases(str(c.get("text", "")) if isinstance(c, dict) else "", jd_text, skill_words):
                warns.append(f"cover letter [{c.get('source_id')}] follows an ad sentence closely (same content words, same order): \"{mine[:90]}\" ~ \"{theirs[:90]}\"; "
                             "build the line from your own story instead")
    for doc, lines in (("CV", cv_lines), ("cover letter", letter_lines)):
        for t in lines:
            if re.search(DEFINED_BANK, t, re.I):
                break
            if re.search(r"\bthe bank\b", t, re.I):
                errs.append(f"{doc}: \"the bank\" appears before \"{BANK_TERM}\" introduces it: keep an earlier line with "
                            "the defined term (Key achievements P05), or spell the term out")
                break
    loc = data.get("location", "")
    if isinstance(loc, str) and re.search(r"relocation to\b", loc, re.I):
        errs.append("location: write \"Open to relocation\" with no destination")

    def norm(s: str) -> str:
        return " ".join(s.split()).lower()

    # static sections: present and verbatim
    for sid, it in career.items.items():
        static = (sid[0] == "E") or (sid[0] == "B" and it.context.startswith(("Projects", "Volunteering")))
        if static:
            if sid not in chosen:
                errs.append(f"[{sid}] is a static section line (projects, volunteering, education): it is never cut")
            elif norm(chosen[sid]) != norm(it.text):
                errs.append(f"[{sid}] is a static section line: copy it from the master unchanged")
    # skills: every row present
    rows = [sid for sid, it in career.items.items() if sid[0] == "K"]
    if missing := [r for r in rows if r not in chosen]:
        errs.append(f"skills rows missing {missing}: keep every row, reorder or trim the items inside instead")
    # depth floor per role
    contexts = [it.context for it in career.items.values() if sid_is_role(it)]
    by_ctx: dict[str, list[str]] = {}
    for sid, it in career.items.items():
        if sid_is_role(it):
            by_ctx.setdefault(it.context, []).append(sid)
    for ctx, ids in by_ctx.items():
        if is_company_level(ctx, contexts):
            continue
        floor = min(3, len(ids))
        kept = [i for i in ids if i in chosen]
        if len(kept) > 5:
            warns.append(f"role \"{ctx.split(' — ')[0]}\" has {len(kept)} bullets; 3-5 reads best")
        # the user, 2026-10-02 (a relevant bullet was dropped for page fit): every master bullet of a role stays unless it matches nothing in the JD;
        # a drop needs its reason in tailored.json "dropped"; only the cap of 5 lets a role with more than 5 master bullets drop some freely
        why = data.get("dropped") if isinstance(data.get("dropped"), dict) else {}
        unexplained = [i for i in ids if i not in chosen and not re.match(r"no JD match:\s*\S.{10,}", str(why.get(i, "")))]
        if len(unexplained) > max(0, len(ids) - 5):
            errs.append(f"role \"{ctx.split(' — ')[0]}\": master bullet(s) {unexplained} dropped without a reason. Keep every master bullet unless it matches nothing in the JD (page fit is not a reason: shorten wording); to drop one, record \"dropped\": {{\"{unexplained[0]}\": \"no JD match: what the JD asks for that this line does not touch\"}} in tailored.json")
        if len(kept) < floor:
            errs.append(f"role \"{ctx.split(' — ')[0]}\" has {len(kept)} bullets; keep at least {floor} (master has {len(ids)}); dropped: {[i for i in ids if i not in chosen]}")
    roles = [(ctx.split(' — ')[0], len([i for i in ids if i in chosen]), len(ids))
             for ctx, ids in by_ctx.items() if not is_company_level(ctx, contexts)]
    warns += taper_warnings(roles)
    # Key achievements are headlines: about 35 words at most; a second proof point, a recognition or a follow-on belongs elsewhere (the user, 2026-10-02)
    for a in (s for s in chosen if s[0] == "P" and career.items.get(s) and career.items[s].section == "Key achievements"):
        n = len(chosen[a].split())
        if n > 35:
            warns.append(f"Key achievement [{a}] is {n} words; keep to 35 or fewer (one or two lines): state the outcome only, drop the secondary clause (a second proof point, a recognition, a follow-on, or how it landed, which the matching experience bullet carries) in this copy")
    # key achievement restates an experience bullet
    ach = [s for s in chosen if s[0] == "P" and career.items.get(s) and career.items[s].section == "Key achievements"]
    # one list style per section (writing-rules section 3 rule 9; the user, 2026-10-05: "Chained logic flaws: found" beside "AI security: Found"):
    # after the label every Key achievement starts with a capital, as the master lines do
    after = {a: m.group(1) for a in ach if (m := re.match(r"^[^:]{1,60}:\s+(\S)", chosen[a]))}
    if len({c.isupper() for c in after.values()}) > 1:
        lower = [a for a, c in after.items() if not c.isupper()]
        errs.append(f"Key achievements mix capital and lower-case starts after the label ({lower} start lower-case): begin every one with a capital after the colon, as the master lines do")
    for a in ach:
        wa = _content_words(re.sub(r"^\w[\w ]*:\s*", "", chosen[a]))
        for b in (s for s in chosen if s[0] == "B"):
            wb = _content_words(chosen[b])
            if wa and wb and len(wa & wb) / min(len(wa), len(wb)) >= 0.6:
                warns.append(f"Key achievement [{a}] restates experience bullet [{b}] ({len(wa & wb)} shared words): tell the event once, the bullet carries the method")
    # a phrase repeated across Profile lines (the user, 2026-10-02: "large-scale systems" twice in one Profile): the Profile is read
    # as one paragraph. Not checked against the bullets: an achievement and its experience bullet name the same event by design,
    # and the Profile may name a skill the bullets also show.
    summ_lines = {s: chosen[s] for s in chosen if s in career.items and career.items[s].section == "Summary" and s != "P00"}
    for a, b, ph in cross_line_repeats(summ_lines):
        warns.append(f"Profile lines [{a}] and [{b}] both say \"{ph}\": say it once, reword the second")
    if static_profile():   # the user, 2026-11-26: the Profile is not tailored; every master line, unchanged, in master order
        master = [s for s, it in career.items.items() if it.section == "Summary" and s != "P00"]
        used = [s for s in chosen if s in career.items and career.items[s].section == "Summary" and s != "P00"]
        if used != master:
            errs.append(f"the Profile is static: use {master} in that order (found {used})")
        for s in used:
            if norm(chosen[s]) != norm(career.items[s].text):
                errs.append(f"[{s}] is a static Profile line: copy it from the master unchanged")
        return errs, warns
    # Profile is the main place to converge with the JD: a Summary that is mostly the master's text was not tailored
    summ = [s for s in chosen if s in career.items and career.items[s].section == "Summary" and s != "P00"]
    changed = [s for s in summ if norm(chosen[s]) != norm(career.items[s].text)]
    n_prof = sum(len(chosen[s].split()) for s in summ)
    if n_prof > 65:
        warns.append(f"Profile is {n_prof} words; keep it to about 40-60 (2-3 sentences, three lines): keep who the person is and the one or two strengths the JD asks for, and leave the proof to Key achievements")
    if len(summ) >= 3 and len(changed) < 3:
        warns.append(f"Profile: only {len(changed)} of {len(summ)} Summary lines differ from the master; rewrite it for this role in the JD's vocabulary (writing-rules.md section 2) and list the converged terms")
    return errs, warns


def sid_is_role(it) -> bool:
    return it.id[0] == "B" and not it.context.startswith(("Projects", "Volunteering")) and bool(it.context)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target", help="'master' or an application folder")
    args = ap.parse_args(argv)
    career = load_career()
    if args.target == "master":
        errs, warns = master_issues(career)
    else:
        import json
        folder = Path(args.target)
        if not folder.is_absolute() and not folder.exists():
            folder = ROOT / "profile" / "applications" / args.target
        errs, warns = tailored_issues(json.loads((folder / "tailored.json").read_text(encoding="utf-8")), career)
    for e in errs:
        print(f"ERROR: {e}")
    for w in warns:
        print(f"WARNING: {w}")
    print(f"{len(errs)} errors, {len(warns)} warnings")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
