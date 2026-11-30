"""PDF layout: the HTML is built from the tailored text plus the master CV's structure. The one real-browser
test is skipped where no Chrome/Edge is installed."""
import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import render_pdf as rp  # noqa: E402
import cv_lint
from jobradar.career import Career, Item  # noqa: E402

CONTACT = {"name": "Alex Example", "email": "alex@example.com", "phone": "+44 1234 567890",
           "location": "Leeds, UK · Open to relocation to NL",
           "links": "https://www.linkedin.com/in/alex, https://github.com/alex"}


def career() -> Career:
    c = Career(contact=CONTACT)
    add = lambda i, t, s, ctx="": c.items.__setitem__(i, Item(i, t, s, ctx))  # noqa: E731
    add("P01", "Application security engineer with 6+ years.", "Summary")
    add("P02", "Hands-on in pentesting.", "Summary")
    add("P05", "Impact: found a chain of flaws before go-live.", "Key achievements")
    add("B01", "Security for banks and airlines.", "Experience", "ExampleSec (formerly Acme) — Leeds — Jan 2021 to Present")
    add("B02", "Led threat modelling for a client.", "Experience", "Staff Consultant — ExampleSec — Jan 2024 to Present")
    add("B03", "Ran pentests for a bank.", "Experience", "Associate — Acme — Jan 2021 to Dec 2023")
    add("B04", "Wrote web and API tests.", "Experience", "Analyst — OldCo (now NewCo) — Paris — Jan 2018 to Dec 2020")
    add("B05", "https://github.com/alex/oss: a code review method.", "Experience", "Projects and writing")
    add("K01", "Application security: pentesting, code review", "Skills")
    add("K02", "Languages: Python, Java", "Skills")
    add("E01", "Example University: B.Sc. Computer Science (2010 – 2014)", "Education")
    add("C03", "A chain of flaws was found.", "Seeing across systems")
    add("C15", "One example of it.", "Seeing across systems: the example (optional)")
    add("C09", "The bank accepted the findings.", "Explaining risk")
    return c


DATA = {"key": "0" * 16, "headline": "Senior Application Security Engineer: penetration testing, threat modelling, AI/LLM security",
        "sections": [{"heading": "x", "bullets": [{"source_id": i, "text": t} for i, t in [
            ("P01", "Application security engineer with 6+ years."), ("P02", "Hands-on in pentesting."),
            ("P05", "Impact: found a chain of flaws before go-live."),
            ("B01", "Security for banks and airlines."), ("B02", "Led threat modelling for a client."),
            ("B03", "Ran pentests for a bank."), ("B04", "Wrote web and API tests."),
            ("B05", "https://github.com/alex/oss: a code review method."),
            ("E01", "Example University: B.Sc. Computer Science (2010 – 2014)")]]}],
        "skills": [], "cover_letter": [{"source_id": i, "text": t} for i, t in [
            ("C01", "I am applying for the role."), ("C02", "It matches my work."), ("C03", "A chain of flaws was found."),
            ("C15", "One example of it."), ("C09", "The bank accepted the findings."), ("C13", "I would need visa sponsorship."),
            ("C14", "Thank you for your time.")]]}


def test_headline_uses_the_designs_middots():
    assert rp.pretty_headline(DATA["headline"]) == \
        "Senior Application Security Engineer · Penetration Testing · Threat Modelling · AI/LLM Security"


def test_resume_layout_follows_the_design():
    h = rp.resume_html(DATA, career(), CONTACT)
    order = [h.index(s) for s in ('<p class="profile">', "<h2>Key achievements", "<h2>Experience", "<h2>Skills",
                                  "Projects &amp; writing", "<h2>Education")]
    assert order == sorted(order)                                     # the design's section order
    assert 'Application security engineer with 6+ years. <span class="nw">Hands-on</span> in pentesting.' in h   # one paragraph
    assert "<h2>Profile" not in h
    assert "<b>Impact:</b> found a chain" in h                        # bold label on a key achievement
    assert '<span class="co">ExampleSec <small>(formerly Acme)</small></span>' in h
    assert "Leeds · Jan 2021 – Present" in h                          # city and dates, right-aligned meta
    assert "Staff Consultant</b><span class=\"sub\"> · ExampleSec</span>" in h and "Associate</b>" in h
    assert 'class="desc">Security for banks and airlines.' in h        # the company's one-line description
    assert "OldCo <small>(now NewCo)</small>" in h and "Paris · Jan 2018 – Dec 2020" in h   # a 4-part role is its own company
    assert '<a href="https://github.com/alex/oss">github.com/alex/oss</a>: a code review method.' in h
    assert "<p><b>Application security:</b> pentesting, code review</p>" in h
    assert 'Example University</b>: B.Sc. Computer Science</p><span class="meta">2010 – 2014</span>' in h   # years stay in the entry's text, not a right-hand column
    assert 'mailto:alex@example.com' in h and "linkedin.com/in/alex" in h and "size: A4" in h


def test_cover_letter_layout_follows_the_design():
    h = rp.cover_html(DATA, career(), CONTACT, "Security Engineer", "ExampleCo", date(2026, 9, 30))
    assert "30 September 2026" in h and "ExampleCo" in h and "Dear Hiring Manager," in h
    assert "Re:" not in h and "size: Letter" in h        # no "Re:" line (the user, 2026-10-12)
    assert "I am applying for the role. It matches my work." in h     # C01 + C02 are one paragraph
    assert h.index("What I would bring to the team:") < h.index("<b>Seeing across systems.</b>") < h.index("Explaining risk.")
    assert "<li>One example of it.</li>" in h                          # an optional block is a sub-point of the one before
    assert h.index("Explaining risk") < h.index("I would need visa sponsorship.") < h.index("Kind regards,")


def test_skills_grid_uses_the_tailored_skill_lines_else_all_master_lines():
    c = career()
    assert "<p><b>Languages:</b> Python, Java</p>" in rp.resume_html(DATA, c, CONTACT)        # none chosen: every master line
    tailored = {**DATA, "sections": DATA["sections"] + [{"heading": "Skills", "bullets": [
        {"source_id": "K02", "text": "Languages: Java, Python"}]}]}
    h = rp.resume_html(tailored, c, CONTACT)
    assert "<p><b>Languages:</b> Java, Python</p>" in h and "Application security:</b>" not in h   # chosen lines only, as worded


def test_markdown_links_in_a_bullet_become_teal_links():
    h = rp.rich("[Thick Client Security Assessment](https://medium.com/@a), a blog series & more")
    assert h == '<a href="https://medium.com/@a">Thick Client Security Assessment</a>, a blog series &amp; more'


def test_text_is_escaped():
    d = {**DATA, "sections": [{"heading": "x", "bullets": [{"source_id": "P01", "text": "a <script>x</script> & b"}]}]}
    h = rp.resume_html(d, career(), CONTACT)
    assert "<script>" not in h and "a &lt;script&gt;x&lt;/script&gt; &amp; b" in h


@pytest.mark.skipif(rp.find_browser() is None, reason="no Chrome or Edge installed")
def test_prints_a_real_pdf(tmp_path):
    out = tmp_path / "resume.pdf"
    rp.print_pdf(rp.resume_html(DATA, career(), CONTACT), out)
    assert out.read_bytes()[:5] == b"%PDF-" and out.stat().st_size > 1000


def test_posting_title_hyphen_is_tidied_and_volunteering_takes_its_label_from_the_heading():
    c = career()
    c.items["B09"] = Item("B09", "Ran sessions for young people.", "Experience", "Volunteering — Helpers Abroad — 2023")
    data = dict(DATA, sections=[{"heading": "x", "bullets": DATA["sections"][0]["bullets"] + [{"source_id": "B09", "text": "Ran sessions for young people."}]}])
    assert '<b>Helpers Abroad</b>: Ran sessions for young people.</p><span class="meta">2023</span>' in rp.resume_html(data, c, CONTACT)


def test_highlight_bolds_only_listed_achievement_phrases():
    h = rp.resume_html({**DATA, "highlight": ["chain of flaws", "not there"]}, career(), CONTACT)
    assert "<b>Impact:</b> found a <b>chain of flaws</b>" in h and "not there" not in h


def test_hyphenated_words_never_break_and_tags_are_left_alone():
    out = rp.keep_hyphens('<a href="https://a-b.example/x-y">insider-threat and source-code-level</a>')
    assert out == ('<a href="https://a-b.example/x-y"><span class="nw">insider-threat</span> and '
                   '<span class="nw">source-code-level</span></a>')


def test_fonts_are_inlined_from_the_project():
    css = rp.font_css()
    assert css.count("@font-face") == 5 and "font-style: italic" in css and "fonts.googleapis" not in css


def test_company_summary_is_dropped_only_when_the_config_says_so(tmp_path):
    cfg = tmp_path / "config.json"
    assert rp.without_company_summary(DATA, career(), cfg) == DATA          # no config: keep it
    cfg.write_text('{"cv_company_summary": false}', encoding="utf-8")
    h = rp.resume_html(rp.without_company_summary(DATA, career(), cfg), career(), CONTACT)
    assert "Security for banks and airlines" not in h and 'class="co">ExampleSec' in h and "Led threat modelling" in h


def test_cv_and_letter_use_only_the_three_type_sizes():
    import re
    allowed = {rp.NAME_PT, rp.LEAD_PT, rp.BODY_PT}
    for h in (rp.resume_html(DATA, career(), CONTACT), rp.cover_html(DATA, career(), CONTACT, "Engineer", "ExampleCo")):
        sizes = re.findall(r"font-size:\s*([\d.]+)(pt|em)", h)
        assert sizes and all(float(n) in allowed if unit == "pt" else float(n) == 1 for n, unit in sizes), sizes


def test_a_company_heading_survives_without_a_bullet_of_its_own():
    c = career()
    del c.items["B01"]
    c.experience_headings = ["ExampleSec (formerly Acme) — Leeds — Jan 2021 to Present",
                             "Staff Consultant — ExampleSec — Jan 2024 to Present", "Associate — Acme — Jan 2021 to Dec 2023",
                             "Volunteering — Helpers — 2023"]
    blocks = rp.experience_structure(c)
    assert blocks[0]["company"] == "ExampleSec (formerly Acme)" and blocks[0]["city"] == "Leeds"
    assert [r["title"] for r in blocks[0]["roles"]] == ["Staff Consultant", "Associate"]
    assert not any(r["title"] == "Volunteering" for b in blocks for r in b["roles"])


def test_roles_named_by_title_and_dates_sit_under_the_company_heading():
    c = career()
    c.experience_headings = ["ExampleSec — Leeds — Jan 2021 to Present", "Staff Consultant — Jan 2024 to Present",
                             "Consultant — Jan 2021 to Dec 2023"]
    c.items = {}
    blocks = rp.experience_structure(c)
    assert [b["company"] for b in blocks] == ["ExampleSec"]
    assert [(r["title"], r["dates"]) for r in blocks[0]["roles"]] == [
        ("Staff Consultant", "Jan 2024 to Present"), ("Consultant", "Jan 2021 to Dec 2023")]
    assert cv_lint.is_company_level(c.experience_headings[0], c.experience_headings)
    assert not cv_lint.is_company_level(c.experience_headings[1], c.experience_headings)
