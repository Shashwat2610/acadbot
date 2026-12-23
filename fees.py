"""Fee amounts and the fee answers. Update the figures here each year."""
import re

YEAR = "2026-27"

# code: (name, standard [FY, SY, TY], listed lower category fee or None)
UG = {
    "bscit": ("B.Sc. IT", ["53,510", "49,390", "51,495"], ["33,280", "31,090", "30,295"]),
    "ds": ("B.Sc. Data Science", ["75,510", "73,990", "72,870"], None),
    "ai": ("B.Sc. AI", ["85,510", "84,580", "85,000"], None),
    "bca": ("BCA", ["60,130", "60,130", "60,130"], None),
    "bcom_tax": ("B.Com (Tax)", ["19,140", "18,520", "16,070"], ["17,140", "16,520", "15,770"]),
    "bcom_comp": ("B.Com (Comp)", ["19,140", "18,520", "18,070"], ["17,140", "16,520", "13,770"]),
    "baf": ("BAF", ["48,710", "46,630", "43,720"], ["27,110", "26,820", "21,530"]),
    "bbi": ("BBI", ["47,010", "46,310", "43,690"], ["24,380", "25,020", "22,030"]),
    "bfm": ("BFM", ["48,610", "46,320", "42,665"], ["26,460", "25,745", "22,545"]),
    "bms": ("BMS", ["49,130", "49,130", "49,130"], None),
    "bba": ("BBA", ["75,170", "75,170", "75,170"], None),
    "bmm": ("BMM", ["48,510", "44,315", "42,710"], ["25,680", "25,845", "22,250"]),
}
# code: (name, [PG-I, PG-II], lower)
PG = {
    "mcom_acc": ("M.Com (Accounting)", ["27,600", "26,660"], ["14,480", "13,660"]),
    "mcom_bm": ("M.Com (Business Mgmt)", ["27,055", "26,160"], ["14,580", "13,660"]),
}

# Matched against the question after punctuation is removed ("B.Sc. IT" -> "b sc it")
PROGRAMMES = {
    r"bsc ?it|b sc it|information technology": ["bscit"],
    r"data science": ["ds"],
    r"ai|artificial intelligence": ["ai"],
    r"bca": ["bca"],
    r"b ?com": ["bcom_tax", "bcom_comp"],
    r"baf": ["baf"], r"bbi": ["bbi"], r"bfm": ["bfm"], r"bms": ["bms"], r"bba": ["bba"], r"bmm": ["bmm"],
    r"m ?com": ["mcom_acc", "mcom_bm"],
}
YEARS = {
    0: r"fy(it|bsc|bcom|bms|bca)?|first year|1st year|year 1|sem(ester)? [12]",
    1: r"sy(it|bsc|bcom|bms|bca)?|second year|2nd year|year 2|sem(ester)? [34]",
    2: r"ty(it|bsc|bcom|bms|bca)?|third year|3rd year|year 3|sem(ester)? [56]",
}
YEAR_NAMES = ["First year", "Second year", "Third year"]
PG_NAMES = ["PG-I", "PG-II"]

FOOTER = "Fees can change. Confirm with the accounts office before paying."
PAYMENT = ("How to pay:\n• Portal : College website → Student Login → Fee Portal\n"
           "• Mode : Online (preferred) or challan at accounts office\n"
           "• Late fee : Rs 50 per day after due date")
CATEGORY_NOTE = "Ask the accounts office who qualifies for the lower category fee."


def _clean(question):
    text = re.sub(r"[^\w\s]", " ", question.lower())
    text = re.sub(r"\b(fy|sy|ty)(?=bsc|bcom|bms|bca|bba|baf|bbi|bfm|bmm)", r"\1 ", text)  # "tybms" -> "ty bms"
    return re.sub(r"\s+", " ", text).strip()


def _has(pattern, text):
    return re.search(rf"\b(?:{pattern})\b", text) is not None


def programmes_in(question):
    text = _clean(question)
    return [code for pattern, codes in PROGRAMMES.items() if _has(pattern, text) for code in codes]


def years_in(question):
    text = _clean(question)
    return [i for i, pattern in YEARS.items() if _has(pattern, text)]


def _table(head, rows):
    return "\n".join("| " + " | ".join(r) + " |" for r in [head, *rows])


def all_fees():
    ug_head, pg_head = ["Programme", "FY", "SY", "TY"], ["Programme", "PG-I", "PG-II"]
    return "\n\n".join([
        f"Fees {YEAR}",
        "Undergraduate, per year (Rs):\n" + _table(ug_head, [[n, *a] for n, a, _ in UG.values()]),
        "Postgraduate, per year (Rs):\n" + _table(pg_head, [[n, *a] for n, a, _ in PG.values()]),
        "Lower category fees (Rs):\n" + _table(ug_head, [[n, *low] for n, _, low in UG.values() if low])
        + "\n" + "\n".join(f"• {n} : PG-I {low[0]}, PG-II {low[1]}" for n, _, low in PG.values()),
        CATEGORY_NOTE, PAYMENT, FOOTER,
    ])


def fees_answer(question):
    """Fees for the programme (and year) asked about; the full tables otherwise."""
    more = "» See all fees | What is the fee structure?"
    text = _clean(question)
    if _has("exam|atkt|revaluation", text):
        return "\n\n".join(["Exam fees", "Exam, ATKT and revaluation fees are not listed here. "
                             "Ask the college office for the current amount.", more])
    if _has("batm", text):
        return "\n\n".join(["BATM fees", "The fee for BATM is not listed here. Ask the accounts office.", more])
    codes = programmes_in(question)
    if not codes:
        return all_fees()
    years = years_in(question)
    blocks = [f"Fees {YEAR}"]
    has_lower = False
    for code in codes:
        is_pg = code in PG
        name, amounts, lower = (PG if is_pg else UG)[code]
        labels = PG_NAMES if is_pg else YEAR_NAMES
        wanted = [i for i in years if i < len(amounts)] or range(len(amounts))
        head = ["Year", "Fee (Rs)"] + (["Lower category"] if lower else [])
        rows = [[labels[i], amounts[i]] + ([lower[i]] if lower else []) for i in wanted]
        has_lower = has_lower or bool(lower)
        block = f"{name}, per year:\n" + _table(head, rows)
        blocks.append(block)
    if has_lower:
        blocks.append(CATEGORY_NOTE)
    blocks += [FOOTER, more]
    return "\n\n".join(blocks)
