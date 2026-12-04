"""Build the general (untargeted) CV straight from the master CV. No LLM here.

    python tools/general_resume.py build              # master lines word for word -> tailored.json -> resume.pdf
    python tools/general_resume.py shorten <ID> "…"   # use this shorter wording for one line (only text the user approved)
    python tools/general_resume.py init               # first time: settings.json from an existing tailored.json

profile/general-resume/settings.json says which line IDs appear, in what order, and holds the approved shortenings. Each
shortening remembers the master line it was cut from: when that line changes, the shortening is dropped, the new master
text is used and the build says so. The headline is the first values of master P00 that fit 120 characters. The masters must be cleared (master_drift.py).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from jobradar.career import load_career  # noqa: E402

GENERAL = ROOT / "profile" / "general-resume"
MAX_PAGES = 2


def fingerprint(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode("utf-8")).hexdigest()[:16]


def general_headline(p00: str, limit: int = 120) -> str:
    """The first values of master P00 (joined with ' · ') that fit the headline limit."""
    out = ""
    for v in [v.strip() for v in p00.split("·") if v.strip()]:
        nxt = f"{out} · {v}" if out else v
        if len(nxt) > limit:
            break
        out = nxt
    return out or p00[:limit]


def compose(settings: dict, career) -> tuple[dict, dict, list[str]]:
    """(tailored.json data, settings with stale shortenings removed, notes). Raises KeyError for an ID the master lost."""
    wanted = [i for _, ids in settings["sections"] for i in ids]
    if missing := [i for i in ["P00", *wanted] if not career.has(i)]:
        raise KeyError(", ".join(missing))
    notes: list[str] = []
    shorten = {}
    for sid, cut in settings.get("shorten", {}).items():
        if career.has(sid) and fingerprint(career.items[sid].text) == cut["from"]:
            shorten[sid] = cut
        else:
            notes.append(f"{sid}: the master line changed, so its shortening was dropped and the master text is used")
    sections = [{"heading": h, "bullets": [{"source_id": i, "text": shorten[i]["text"] if i in shorten else career.items[i].text}
                                           for i in ids]} for h, ids in settings["sections"] if ids]
    achieved = [b["text"] for s in sections for b in s["bullets"] if career.items[b["source_id"]].section == "Key achievements"]
    data = {"key": "0" * 16, "headline": general_headline(career.items["P00"].text), "sections": sections,
            "skills": settings.get("skills", []), "cover_letter": [],
            "highlight": [p for p in settings.get("highlight", []) if any(p in t for t in achieved)]}
    notes += [f"{sid}: shortened (approved wording)" for sid in shorten if sid in wanted]
    return data, {**settings, "shorten": shorten}, notes


def settings_from(data: dict) -> dict:
    return {"sections": [[s["heading"], [b["source_id"] for b in s["bullets"]]] for s in data["sections"]],
            "skills": data.get("skills", []), "highlight": data.get("highlight", []), "shorten": {}}


def page_count(pdf: Path) -> int:
    return len(re.findall(rb"/Type\s*/Page(?![A-Za-z])", pdf.read_bytes()))


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")


def build(folder: Path = GENERAL) -> int:
    import jd_check
    import render_resume
    career = load_career()
    try:
        data, settings, notes = compose(_read(folder / "settings.json"), career)
    except KeyError as e:
        print(f"settings.json names lines the master no longer has: {e.args[0]}. Remove or replace them, then build again.")
        return 1
    src = folder / "tailored.json"
    old = {b["source_id"]: b["text"] for s in _read(src)["sections"] for b in s["bullets"]} if src.exists() else {}
    new = {b["source_id"]: b["text"] for s in data["sections"] for b in s["bullets"]}
    _write(src, data)
    if jd_check.main(["tailor", str(folder.resolve())]) or render_resume.main([str(folder.resolve())]):
        return 1
    _write(folder / "settings.json", settings)
    print("\n--- compared with the previous build ---")
    for sid in [i for i in old if i not in new]:
        print(f"REMOVED [{sid}] {old[sid]}")
    for sid, text in new.items():
        if sid not in old:
            print(f"ADDED   [{sid}] {text}")
        elif old[sid] != text:
            print(f"CHANGED [{sid}]\n    was: {old[sid]}\n    now: {text}")
    for n in notes:
        print(f"note: {n}")
    pdf = folder / "resume.pdf"
    pages = page_count(pdf) if pdf.exists() else 0
    print(f"pages: {pages}")
    if pages != MAX_PAGES:
        print(f"NOT {MAX_PAGES} PAGES: agree trims with the user (general_resume.py shorten), never drop lines for fit.")
        return 1
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", choices=["build", "shorten", "init"])
    ap.add_argument("id", nargs="?")
    ap.add_argument("text", nargs="?")
    args = ap.parse_args(argv)
    path = GENERAL / "settings.json"
    if args.action == "build":
        return build()
    if args.action == "init":
        if path.exists():
            print(f"{path} already exists")
            return 1
        _write(path, settings_from(_read(GENERAL / "tailored.json")))
        print("wrote settings.json")
        return 0
    career = load_career()
    if not args.id or not args.text or not career.has(args.id):
        print('usage: general_resume.py shorten <master line ID> "shorter wording"')
        return 2
    settings = _read(path)
    settings.setdefault("shorten", {})[args.id] = {"text": args.text, "from": fingerprint(career.items[args.id].text)}
    _write(path, settings)
    print(f"{args.id} shortened; run build")
    return 0


if __name__ == "__main__":
    sys.exit(main())
