import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import copy  # noqa: E402

import cv_lint  # noqa: E402
import test_tailor  # noqa: E402  (shares the valid example tailoring)


def errs(sid, text):
    return cv_lint.line_issues(sid, text)[0]


def test_user_reported_phrases_are_errors():
    for bad in ("built a workflow (too new for measured results).", "The LLM workflow came afterwards.",
                "cut triage from about a day to about half a day",
                "across passenger- and customer-data systems",
                "onboarding the first four assessors (from other teams)"):
        assert errs("B01", bad), bad
    assert errs("P09", "an LLM-based (RAG) workflow")
    assert not errs("S01", "a RAG workflow I built")[:0]


def test_glued_words_warn_but_product_names_pass():
    assert any("run together" in w for w in cv_lint.line_issues("B35", "per-clientOIDC scopes")[1])
    assert any("run together" in w for w in cv_lint.line_issues("K03", "Trust-BoundaryAnalysis")[1])
    assert not any("run together" in w for w in cv_lint.line_issues("K09", "Sender-Constrained Tokens (DPoP), mTLS, CloudWatch")[1])


def test_my_own_is_a_warning_not_an_error():
    assert not errs("B05", "the assessment team of 4, my own team, reviewing")
    assert cv_lint.line_issues("B05", "the assessment team of 4, my own team, reviewing")[1]


def test_clean_line_passes():
    assert cv_lint.line_issues("B01", "Automated exploit revalidation in Python, cutting triage time by around 50%.") == ([], [])


def test_vague_category_warns():
    for bad in ("Familiar with endpoint tools.", "Scripting ability and networking skills.", "Holds security certifications."):
        assert any("vague" in w for w in cv_lint.line_issues("B01", bad)[1]), bad
    for good in ("Automated exploit revalidation in Python.", "Hold CompTIA Security+."):
        assert not any("vague" in w for w in cv_lint.line_issues("B01", good)[1]), good
    assert not any("vague" in w for w in cv_lint.line_issues("C03", "I have knowledge of this team.")[1])


def test_soft_skill_filler_warns():
    for bad in ("Team player with strong communication skills.", "Detail-oriented and self-motivated engineer."):
        assert any("filler" in w for w in cv_lint.line_issues("P01", bad)[1]), bad
    assert not any("filler" in w for w in cv_lint.line_issues("C03", "I am passionate about this team.")[1])
    assert not any("filler" in w for w in cv_lint.line_issues("B01", "Walked the VPs through the chain with live exploit demonstrations.")[1])


def test_briefed_without_impact_warns():
    assert cv_lint.line_issues("B06", "Briefed the Payments Senior VP and AppSec VPs.")[1]


def test_skill_capitalisation_and_language_list():
    assert cv_lint.skill_issues("K01", "Application security: Web, API, bug bounty triage", "Application security")
    assert not cv_lint.skill_issues("K02", "Vulnerability management: Bug bounty triage, CVSS", "Vulnerability management")
    assert cv_lint.skill_issues("K02", "Vulnerability management: bug bounty triage, CVSS", "Vulnerability management")
    assert not cv_lint.skill_issues("K07", "Languages: Java, Python, JavaScript, TypeScript (Node.js)", "Languages")
    assert cv_lint.skill_issues("K07", "Languages: Java, JavaScript/TypeScript (Node.js)", "Languages")


def test_static_lines_skills_rows_and_role_floor():
    d = copy.deepcopy(test_tailor.GOOD)
    for sec in d["sections"]:
        sec["bullets"] = [b for b in sec["bullets"] if b["source_id"][0] not in "EK"]
    e, _ = cv_lint.tailored_issues(d, test_tailor.CAREER)
    assert any("static section line" in x for x in e)
    assert any("skills rows missing" in x for x in e)
    d2 = copy.deepcopy(test_tailor.GOOD)
    d2["sections"][-1]["bullets"] = [b for b in d2["sections"][-1]["bullets"] if b["source_id"][0] != "B"]
    e2, _ = cv_lint.tailored_issues(d2, test_tailor.CAREER)
    assert any("keep at least" in x for x in e2)


def test_location_destination_is_an_error():
    d = copy.deepcopy(test_tailor.GOOD)
    d["location"] = "Bengaluru, India · Open to relocation to Geneva"
    assert any("Open to relocation" in x for x in cv_lint.tailored_issues(d, test_tailor.CAREER)[0])


def test_long_key_achievement_warns(monkeypatch):
    # the example career has no Key achievements section, so treat P02 as one
    monkeypatch.setattr(test_tailor.CAREER.items["P02"], "section", "Key achievements")
    d = copy.deepcopy(test_tailor.GOOD)
    d["sections"].append({"heading": "Key achievements", "bullets": [
        {"source_id": "P02", "text": "Impact: " + " ".join(["word"] * 45)}]})
    _, w = cv_lint.tailored_issues(d, test_tailor.CAREER)
    assert any("[P02] is" in x and "keep to 35 or fewer" in x for x in w)
    d["sections"][-1]["bullets"][0]["text"] = "Impact: " + " ".join(["word"] * 20)
    _, w = cv_lint.tailored_issues(d, test_tailor.CAREER)
    assert not any("keep to 35 or fewer" in x for x in w)


def test_taper_with_recency_warns():
    # newest first: (name, kept, available in the master)
    assert cv_lint.taper_warnings([("Staff", 3, 5), ("Associate", 5, 6)])
    assert not cv_lint.taper_warnings([("Staff", 5, 5), ("Consultant", 4, 4), ("Associate", 4, 6), ("Senior", 2, 2)])
    # a recent role that has no more to give is not flagged
    assert not cv_lint.taper_warnings([("Staff", 3, 3), ("Associate", 5, 6)])


def test_long_profile_warns(monkeypatch):
    # P01 and P02 are the example career's Summary lines
    d = copy.deepcopy(test_tailor.GOOD)
    for sec in d["sections"]:
        if sec["heading"] == "Summary":
            sec["bullets"] = [{"source_id": "P01", "text": "Application security engineer " + " ".join(["word"] * 70)}]
    _, w = cv_lint.tailored_issues(d, test_tailor.CAREER)
    assert any("Profile is" in x and "words" in x for x in w)
    for sec in d["sections"]:
        if sec["heading"] == "Summary":
            sec["bullets"][0]["text"] = "Application security engineer with seven years in code review."
    _, w = cv_lint.tailored_issues(d, test_tailor.CAREER)
    assert not any("Profile is" in x for x in w)


def test_the_bank_needs_the_defined_term_first():
    d = {"sections": [{"heading": "Experience", "bullets": [
        {"source_id": "B05", "text": "Provide technical oversight for the bank's assessment team of 4."}]}], "cover_letter": []}
    errs = cv_lint.tailored_issues(d, test_tailor.CAREER)[0]
    assert any("appears before" in e for e in errs)
    d["sections"].insert(0, {"heading": "Key achievements", "bullets": [
        {"source_id": "P05", "text": "Found four chained attack vectors in a Fortune 100 global financial and banking institution's platform."}]})
    assert not any("appears before" in e for e in cv_lint.tailored_issues(d, test_tailor.CAREER)[0])
    d["sections"][0]["bullets"][0]["text"] = "Found four chained flaws in a Fortune 100 bank's payment platform."
    assert not any("appears before" in e for e in cv_lint.tailored_issues(d, test_tailor.CAREER)[0])


def test_cross_line_repeats_catch_the_profile_case():
    # the 2026-10-02 case: "large-scale systems" in two Profile lines
    p01 = "Performs application security reviews on high-risk payments and large-scale systems, with 6+ years of penetration testing."
    p11 = "Builds LLM-based threat modelling workflows and security methodologies for distributed, large-scale systems."
    hits = cv_lint.cross_line_repeats({"P01": p01, "P11": p11})
    assert hits and hits[0][:2] == ("P01", "P11") and "large scale systems" in hits[0][2]
    # different wording, or only stop words in common: nothing
    assert not cv_lint.cross_line_repeats({"P01": p01, "P11": "Builds LLM-based threat modelling workflows for distributed systems."})
    assert not cv_lint.cross_line_repeats({"A": "It is the of the by it", "B": "It is the of the by it"})


def test_dropped_master_bullet_needs_a_reason():
    d = copy.deepcopy(test_tailor.GOOD)
    kept = {b["source_id"] for s in d["sections"] for b in s["bullets"]}
    # pick a role bullet and drop it from the CV
    role_ids = [i for i, it in test_tailor.CAREER.items.items() if cv_lint.sid_is_role(it) and i in kept]
    victim = role_ids[0]
    for s in d["sections"]:
        s["bullets"] = [b for b in s["bullets"] if b["source_id"] != victim]
    e, _ = cv_lint.tailored_issues(d, test_tailor.CAREER)
    assert any("dropped without a reason" in x and victim in x for x in e)
    d["dropped"] = {victim: "page fit"}                       # not a reason
    assert any("dropped without a reason" in x for x in cv_lint.tailored_issues(d, test_tailor.CAREER)[0])
    d["dropped"] = {victim: "no JD match: the ad asks for nothing about this kind of work"}
    assert not any("dropped without a reason" in x for x in cv_lint.tailored_issues(d, test_tailor.CAREER)[0])


def test_key_achievements_capital_after_label(monkeypatch):
    # the user, 2026-10-05: "Chained logic flaws: found" beside "AI security: Found" went unflagged
    for sid in ("P01", "P02"):
        monkeypatch.setattr(test_tailor.CAREER.items[sid], "section", "Key achievements")
    d = copy.deepcopy(test_tailor.GOOD)
    d["sections"].append({"heading": "Key achievements", "bullets": [
        {"source_id": "P01", "text": "Impact: found a flaw"}, {"source_id": "P02", "text": "Scale: Became the contact"}]})
    e, _ = cv_lint.tailored_issues(d, test_tailor.CAREER)
    assert any("mix capital and lower-case" in x for x in e)
    d["sections"][-1]["bullets"][0]["text"] = "Impact: Found a flaw"
    e, _ = cv_lint.tailored_issues(d, test_tailor.CAREER)
    assert not any("mix capital and lower-case" in x for x in e)


def test_letter_optional_sub_point_is_an_error(monkeypatch):
    # the user, 2026-10-05: sub-bullets are wrong in a cover letter (a fast read)
    d = copy.deepcopy(test_tailor.GOOD)
    sid = d["cover_letter"][0]["source_id"]
    monkeypatch.setattr(test_tailor.CAREER.items[sid], "section", "Parent block: detail (optional)")
    e, _ = cv_lint.tailored_issues(d, test_tailor.CAREER)
    assert any("optional sub-point" in x for x in e)



def test_letter_copying_the_ad_is_an_error():
    jd = "You will turn an unfamiliar codebase into a clear risk picture for leadership under time pressure."
    assert cv_lint.ad_overlaps("I like a clear risk picture, shown to leaders.", jd) == []
    assert cv_lint.ad_overlaps("I do this: into a clear risk picture for leadership, fast.", jd) == ["into a clear risk picture for leadership"]
    assert cv_lint.ad_overlaps("Application security engineer role with threat modelling.", "application security engineer role threat modelling") == []


def test_letter_paraphrasing_an_ad_sentence_warns():
    jd = "You will own security due diligence and secure integration for acquisitions, assessing a target's security posture pre-close and writing the security risk readout for leadership."
    near = "I would own the due diligence and integration of acquisitions, assessing the posture of a target before close and writing a risk readout for leadership."
    assert cv_lint.ad_paraphrases(near, jd)
    assert not cv_lint.ad_paraphrases("I find the few flaws that matter and explain them until executives and engineers both act on them every time.", jd)
    assert not cv_lint.ad_paraphrases(near, jd, skip={"diligence", "integration", "acquisitions", "posture", "readout"})


def test_comparable_without_a_baseline_warns():
    _, w = cv_lint.line_issues("P09", "Tooling: Built a workflow, cutting a comparable assessment from three weeks to one.")
    assert any("comparable" in x for x in w)
    _, w2 = cv_lint.line_issues("P09", "Tooling: Built a workflow, cutting an assessment's usual delivery from three weeks to one.")
    assert not any("comparable" in x for x in w2)


def test_static_profile_demands_the_master_lines_unchanged(monkeypatch):
    summary = [s for s, it in test_tailor.CAREER.items.items() if it.section == "Summary" and s != "P00"]
    d = copy.deepcopy(test_tailor.GOOD)
    d["sections"] = [s for s in d["sections"] if s["heading"] != "Summary"]
    exact = [{"source_id": s, "text": test_tailor.CAREER.items[s].text} for s in summary]
    d["sections"].insert(0, {"heading": "Summary", "bullets": exact})
    monkeypatch.setattr(cv_lint, "static_profile", lambda: True)
    assert not any("static Profile" in x or "Profile is static" in x for x in cv_lint.tailored_issues(d, test_tailor.CAREER)[0])
    exact[0]["text"] += " Reworded for the ad."
    assert any("static Profile line" in x for x in cv_lint.tailored_issues(d, test_tailor.CAREER)[0])
    d["sections"][0]["bullets"] = exact[1:]
    assert any("Profile is static" in x for x in cv_lint.tailored_issues(d, test_tailor.CAREER)[0])


def test_static_profile_is_off_without_the_setting():
    assert cv_lint.static_profile() is False   # tests run against examples/, which does not set it


def test_long_sentence_is_found_for_master_cover_blocks():
    long = "I " + "tested " * 40 + "it."
    assert cv_lint.long_sentences("Short one. " + long) == [long]
    assert not cv_lint.long_sentences("word " * 40)
