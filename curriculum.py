"""
curriculum.py: builds knowledge-base entries from curriculum_data.PROGRAMMES.

For every programme this creates:
  • one entry per semester         e.g. "bms_sem3"       ("BMS Sem 3 subjects")
  • one semester-wise overview     e.g. "bms_sem_subjects" ("BMS syllabus")

To update the syllabus, edit curriculum_data.py only; nothing in app.py needs to change.
"""
from curriculum_data import PROGRAMMES

YEAR_LABEL = "2026-27"

ROMAN = {1: "I", 2: "II", 3: "III", 4: "IV", 5: "V", 6: "VI", 7: "VII", 8: "VIII"}
ORDINAL = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th", 5: "5th", 6: "6th", 7: "7th", 8: "8th"}

# Programmes whose published curriculum shows a blank row for the Semester I Minor. The university's
# first-year structure (checked for B.Com Management Studies) has no Minor in Semester I:
# Minors start in Semester II, so the blank row means "none", not "missing".
SEM1_NO_MINOR = {"ds", "ai", "bms", "bba", "baf", "bfm", "bcom", "bmm"}

# Other placeholders on the college site, noted rather than guessed.
SEM_NOTES = {
    ("bbi", 7): "Note: the university's own 2026-27 Honours syllabus for B.Com (Banking and Insurance) lists different subjects for this semester, including Financial Services and Debt Market. Check with the department which list applies to your batch.",
    ("bbi", 8): "Note: the university's own 2026-27 Honours syllabus for B.Com (Banking and Insurance) lists different subjects for this semester: Financial Literacy, Financial Markets, Principles of Insurance, International Finance and Marketing of Financial Products (elective). Check with the department which list applies to your batch.",
    ("baf", 6): "A second Minor for this semester is not listed on the college website yet.",
    ("bfm", 5): "A third core subject for this semester is not listed on the college website yet.",
}

# Plain "sem 5 subjects" (no programme named) has always meant B.Sc. IT.
GENERIC_SEMS = {5, 6}

EXIT_LABEL = "Exit option"


def _sem_phrases(aliases, n):
    """
    Ways of asking for one semester. Returns (canonical, exact_only):
    canonical phrases also match with typos; the many other wordings only match exactly.
    """
    r, o = ROMAN[n].lower(), ORDINAL[n]
    canonical, exact = [], []
    for a in aliases:
        canonical += [f"{a} sem {n}", f"{a} semester {n}", f"{a} sem {n} subjects", f"sem {n} {a}"]
        for form in ("sem", "semester"):
            for num in (str(n), r):
                exact += [
                    f"{a} {form} {num}", f"{a} {form} {num} subjects", f"{a} {form} {num} syllabus",
                    f"{form} {num} {a}", f"{form} {num} {a} subjects",
                    f"{form} {num} subjects of {a}", f"{form} {num} syllabus of {a}", f"{form} {num} of {a}",
                ]
            exact += [f"{o} {form} {a}", f"{o} {form} {a} subjects", f"{o} {form} subjects of {a}",
                      f"{a} {o} {form}", f"{a} {o} {form} subjects"]
        exact.append(f"{a} sem{n}")
    return canonical, exact


def _overview_phrases(aliases):
    canonical, exact = [], []
    for a in aliases:
        canonical += [f"{a} syllabus", f"{a} curriculum", f"{a} semester wise subjects"]
        exact += [f"{a} semester subjects", f"{a} all semesters", f"{a} semester wise syllabus",
                  f"{a} semester wise", f"{a} sem wise subjects"]
    return canonical, exact


def _generic_bscit_phrases(n):
    r = ROMAN[n].lower()
    return [
        f"sem {n} subjects", f"semester {n} subjects", f"sem {r} subjects", f"{ORDINAL[n]} sem subjects",
        f"sem {n} syllabus", f"subjects in sem {n}", f"sem{n}",
    ]


def _lines_for_sem(sections):
    """Render [(heading, [items])] as heading + bullet lines."""
    lines = []
    for heading, items in sections:
        lines.append(f"{heading}:")
        lines += [f"• {item}" for item in items]
        lines.append("")
    return lines


def _sem_entry(key, p, n):
    short = p["short"]
    title = f"{short}: Semester {ROMAN[n]} subjects ({YEAR_LABEL})"

    if n in p["unpublished"]:
        body = [
            title, "",
            f"The college website has not published the Semester {ROMAN[n]} subjects for this programme yet, "
            "and no university syllabus for it was found either.",
            f"The programme runs for {p['duration']}. Ask the department for the latest Semester {ROMAN[n]} syllabus.", "",
        ]
        return "\n".join(body).rstrip()

    lines = [title, ""]
    if key == "mcom":
        tracks = p["tracks"]
        per_track = [t["sems"][n] for t in tracks.values()]
        if all(s == per_track[0] for s in per_track):
            lines += ["Same for both Advanced Accounting and Business Management.", ""]
            lines += _lines_for_sem(per_track[0])
        else:
            for name, t in tracks.items():
                lines += _lines_for_sem([(f"{h}, {name}", items) for h, items in t["sems"][n]])
        return "\n".join(lines).rstrip()

    lines += _lines_for_sem(p["sems"][n])
    if n in p["exits"]:
        lines += [f"{EXIT_LABEL}:", f"• {p['exits'][n]}", ""]
    if n == 1 and key in SEM1_NO_MINOR:
        lines += ["There is no Minor in Semester I. Minor subjects start in Semester II (NEP credit structure).", ""]
    if (key, n) in SEM_NOTES:
        lines += [SEM_NOTES[(key, n)], ""]
    if key == "bcom" and n in (7, 8) and p["extras"]:
        lines += [p["extras"][0], ""]
    return "\n".join(lines).rstrip()


def _major_names(sections):
    for heading, items in sections:
        if heading.startswith(("Major", "Compulsory", "Core")):
            return items
    return sections[0][1]


def _overview_entry(key, p):
    short = p["short"]
    lines = [f"{short}: semester-wise subjects ({YEAR_LABEL})", ""]
    lines.append(f"Duration   : {p['duration']}")
    if p.get("eligibility"):
        lines.append(f"Eligibility: {p['eligibility']}")
    lines.append("")

    label = "MAJOR SUBJECTS BY SEMESTER:" if key != "mcom" else "MAJOR SUBJECTS BY SEMESTER:"
    lines.append(label)
    if key == "mcom":
        tracks = p["tracks"]
        for n in range(1, 5):
            per_track = {name: _major_names(t["sems"][n]) for name, t in tracks.items()}
            vals = list(per_track.values())
            if all(v == vals[0] for v in vals):
                lines.append(f"• Sem {ROMAN[n]} : {', '.join(vals[0])}")
            else:
                lines.append(f"• Sem {ROMAN[n]} : " + " | ".join(f"{name}: {', '.join(v)}" for name, v in per_track.items()))
    else:
        for n, sections in p["sems"].items():
            lines.append(f"• Sem {ROMAN[n]} : {', '.join(_major_names(sections))}")
        if p["unpublished"]:
            lo, hi = min(p["unpublished"]), max(p["unpublished"])
            lines.append(f"Semesters {ROMAN[lo]} and {ROMAN[hi]} are not published on the college website yet, and no university syllabus was found for them.")
    lines.append("")
    for extra in p["extras"]:
        if key != "bcom":            # B.Com's research-track note lives in its Sem VII / VIII entries
            lines += [extra, ""]
    example = f"{short} Sem 3 subjects"
    lines.append(f"Ask for one semester to see every subject, for example '{example}'.")
    return "\n".join(lines)


def build_curriculum_entries():
    """Return {entry_key: {"phrases": [...], "keywords": [], "response": str}} for every programme."""
    entries = {}
    for key, p in PROGRAMMES.items():
        sem_numbers = range(1, 5) if key == "mcom" else range(1, 9)
        for n in sem_numbers:
            if key != "mcom" and n not in p["sems"] and n not in p["unpublished"]:
                continue
            canonical, exact = _sem_phrases(p["aliases"], n)
            if key == "bscit" and n in GENERIC_SEMS:
                canonical += _generic_bscit_phrases(n)[:1]
                exact += _generic_bscit_phrases(n)
                if n == 5:
                    canonical.append("indian knowledge systems for computing")
            entries[f"{key}_sem{n}"] = {"phrases": canonical, "exact_phrases": exact, "keywords": [], "response": _sem_entry(key, p, n)}
        canonical, exact = _overview_phrases(p["aliases"])
        entries[p["overview_key"]] = {
            "phrases": canonical, "exact_phrases": exact, "keywords": [], "response": _overview_entry(key, p),
        }
    return entries


def install_curriculum(knowledge_base):
    """
    Add the generated entries to the knowledge base. Phrases the generated entries cover
    (e.g. "bca syllabus") are removed from older entries so the semester-wise answer wins ties.
    """
    generated = build_curriculum_entries()
    claimed = {phrase for entry in generated.values() for phrase in entry["phrases"] + entry["exact_phrases"]}
    for entry in knowledge_base.values():
        entry["phrases"] = [ph for ph in entry.get("phrases", []) if ph not in claimed]
        if "exact_phrases" in entry:
            entry["exact_phrases"] = [ph for ph in entry["exact_phrases"] if ph not in claimed]
    knowledge_base.update(generated)


# ── Programme directory shown on the home page ───────────────────────────────────
# (code, full name, duration, eligibility for the open category, question the "Details" link asks)
_HSC_MS = "HSC with Mathematics and Statistics, min 45%"
PROGRAMME_GROUPS = [
    ("Science and IT", [
        ("B.Sc. IT", "Information Technology", "4 years", _HSC_MS, "Tell me about BSc IT course"),
        ("B.Sc.", "Data Science", "3 or 4 years", _HSC_MS, "Tell me about Data Science course"),
        ("B.Sc.", "Artificial Intelligence", "4 years", _HSC_MS, "Tell me about AI course"),
    ]),
    ("Computer applications", [
        ("BCA", "Bachelor of Computer Applications", "4 years", "HSC with Mathematics and Statistics, min 50%; MAH CET", "Tell me about BCA course"),
    ]),
    ("Commerce", [
        ("B.Com", "Bachelor of Commerce", "3 or 4 years", "HSC (Std. XII) or equivalent", "Tell me about B.Com course"),
        ("BAF", "Bachelor of Accounting & Finance", "3 or 4 years", "HSC, min 45%", "Tell me about BAF course"),
        ("BBI", "Bachelor of Banking & Insurance", "3 or 4 years", "HSC, min 45%", "Tell me about BBI course"),
        ("BFM", "Bachelor of Financial Markets", "3 or 4 years", "HSC, min 45%", "Tell me about BFM course"),
    ]),
    ("Management", [
        ("BMS", "Bachelor of Management Studies", "4 years", "HSC, min 50%; MAH CET", "Tell me about BMS course"),
        ("BBA", "Bachelor of Business Administration", "4 years", "HSC, min 50%; MAH CET", "Tell me about BBA course"),
    ]),
    ("Arts and media", [
        ("BMM", "BA Multimedia and Mass Communication", "4 years", "HSC with English", "Tell me about BMM course"),
        ("BATM", "Bachelor of Arts in Tourism Management", "3 years", "HSC pass", "Tell me about BATM course"),
    ]),
    ("Postgraduate", [
        ("M.Com", "Master of Commerce", "2 years", "Bachelor's degree, min 45%", "What is M.Com?"),
    ]),
]


def programme_groups():
    """Home-page programme directory as [{"name": ..., "rows": [{...}]}]."""
    keys = ("code", "name", "duration", "eligibility", "ask")
    return [{"name": g, "rows": [dict(zip(keys, row)) for row in rows]} for g, rows in PROGRAMME_GROUPS]
