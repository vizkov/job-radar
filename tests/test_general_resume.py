"""The general CV is composed from master lines; an approved shortening lives only as long as the line it was cut from."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import general_resume as gr  # noqa: E402
from jobradar.career import Career, Item  # noqa: E402


def career() -> Career:
    c = Career()
    for i, t, s in [("P00", "Security Engineer", "Summary"), ("P05", "Impact: found four flaws.", "Key achievements"),
                    ("B02", "Led threat modelling for a client, across many systems.", "Experience")]:
        c.items[i] = Item(i, t, s)
    return c


def settings(cut_from: str) -> dict:
    return {"sections": [["Key achievements", ["P05"]], ["Experience", ["B02"]]], "highlight": ["four flaws", "gone"],
            "shorten": {"B02": {"text": "Led threat modelling.", "from": cut_from}}}


def test_lines_come_from_the_master_and_a_current_shortening_applies():
    c = career()
    data, kept, notes = gr.compose(settings(gr.fingerprint(c.items["B02"].text)), c)
    assert data["headline"] == "Security Engineer"
    assert gr.general_headline("A · B · " + "C" * 120) == "A · B"
    assert [b["text"] for s in data["sections"] for b in s["bullets"]] == ["Impact: found four flaws.", "Led threat modelling."]
    assert data["highlight"] == ["four flaws"] and "B02" in kept["shorten"] and any("B02" in n for n in notes)


def test_a_shortening_is_dropped_when_its_master_line_changes():
    c = career()
    data, kept, notes = gr.compose(settings("0" * 16), c)
    assert data["sections"][1]["bullets"][0]["text"] == c.items["B02"].text
    assert kept["shorten"] == {} and any("dropped" in n for n in notes)


def test_a_line_the_master_lost_stops_the_build():
    c = career()
    del c.items["B02"]
    with pytest.raises(KeyError):
        gr.compose(settings("0" * 16), c)
