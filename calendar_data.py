"""
calendar_data.py: the 2026-27 academic calendar as data.

One list feeds both the "academic calendar" chat answer and the "Coming up" list on the
home page, so they can never disagree. Update EVENTS each year from the published calendar.
"""
from __future__ import annotations

from datetime import date

# (start, end or None for a single day, label). Term I runs May to Nov, Term II Nov to Jun.
TERM_1 = [
    (date(2026, 5, 1),  date(2026, 5, 26),  "ATKT Form Filling (UG & PG)"),
    (date(2026, 5, 26), date(2026, 6, 15),  "First Year Admission"),
    (date(2026, 6, 3),  None,               "Academic Term Starts"),
    (date(2026, 6, 5),  date(2026, 6, 22),  "Supplementary / ATKT Exam"),
    (date(2026, 6, 10), None,               "Certificate Course Lectures Begin"),
    (date(2026, 6, 15), None,               "PG and First Year Lectures Begin"),
    (date(2026, 6, 15), date(2026, 6, 30),  "Certificate Course Registration (Term I)"),
    (date(2026, 8, 18), date(2026, 8, 21),  "Unit Test (Term I)"),
    (date(2026, 9, 14), date(2026, 9, 18),  "Ganapati Vacation"),
    (date(2026, 9, 28), date(2026, 9, 30),  "Antarang"),
    (date(2026, 9, 30), None,               "Lectures End"),
    (date(2026, 10, 15), date(2026, 10, 24), "Semester Exam (Term I)"),
    (date(2026, 11, 2), date(2026, 11, 14), "Diwali Vacation"),
]
TERM_2 = [
    (date(2026, 11, 16), None,               "Lectures Begin (Term II)"),
    (date(2026, 11, 25), None,               "Result Declaration (Term I)"),
    (date(2026, 12, 2),  date(2026, 12, 10), "Certificate Course Registration (Term II)"),
    (date(2026, 12, 10), date(2027, 1, 20),  "ATKT Form Filling"),
    (date(2026, 12, 18), date(2026, 12, 20), "Chakravyuha"),
    (date(2026, 12, 26), date(2027, 1, 1),   "Winter Vacation"),
    (date(2027, 1, 28),  date(2027, 1, 31),  "Unit Test (Term II)"),
    (date(2027, 2, 6),   None,               "Annual Day"),
    (date(2027, 2, 24),  date(2027, 3, 12),  "ATKT Exam (UG & PG)"),
    (date(2027, 3, 7),   None,               "Lectures End (Term II)"),
    (date(2027, 3, 21),  date(2027, 4, 4),   "Semester Exam (Term II)"),
    (date(2027, 4, 20),  None,               "Result Declaration (Term II)"),
    (date(2027, 5, 2),   date(2027, 6, 7),   "Summer Vacation"),
]
EVENTS = sorted(TERM_1 + TERM_2, key=lambda e: (e[0], e[1] or e[0]))


def _fmt(d: date, pad: bool) -> str:
    return f"{d.day:02d} {d:%b}" if pad else f"{d.day} {d:%b}"


def when(start: date, end: date | None, *, pad: bool = True) -> str:
    """'03 Jun', '01–26 May', '26 May – 15 Jun' (pad=True) or '3 Jun', '18–20 Dec', '26 Dec to 1 Jan'."""
    if end is None or end == start:
        return _fmt(start, pad)
    if (start.month, start.year) == (end.month, end.year):
        return f"{start.day:02d}–{end.day:02d} {end:%b}" if pad else f"{start.day}–{end.day} {end:%b}"
    return f"{_fmt(start, pad)} – {_fmt(end, pad)}" if pad else f"{_fmt(start, pad)} to {_fmt(end, pad)}"


def calendar_answer() -> str:
    """The full calendar as a chat answer."""
    def block(heading, events):
        return [heading] + [f"• {when(s, e):<16}: {label}" for s, e, label in events]
    lines = ["Academic Calendar 2026-27", ""]
    lines += block("TERM I (May – Nov 2026):", TERM_1) + [""]
    lines += block("TERM II (Nov 2026 – Jun 2027):", TERM_2)
    return "\n".join(lines)


def upcoming(today: date, limit: int = 4) -> list[dict]:
    """Events happening now or next, soonest first. Empty once the year is over."""
    out = []
    for start, end, label in EVENTS:
        last = end or start
        if last < today:
            continue
        ongoing = start <= today <= last and end is not None
        out.append({"label": label, "now": ongoing,
                    "when": f"Until {_fmt(last, False)}" if ongoing else when(start, end, pad=False)})
        if len(out) == limit:
            break
    return out
