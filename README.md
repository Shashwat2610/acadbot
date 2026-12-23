# AcadBot

Question-and-answer assistant for college students and applicants. Flask backend with a rule-based
knowledge base (no external AI service); plain HTML, CSS and JavaScript modules on the front end.

## Tests
    python -m unittest

## Run locally
    pip install -r requirements.txt
    python app.py            # http://localhost:5000

Environment variables:

- `SECRET_KEY` (required unless `FLASK_DEBUG=1`). Generate one: `python -c "import secrets; print(secrets.token_hex(32))"`
- `/analytics` is public and shows numbers only, never the questions typed.
- `TRUST_PROXY=1` if your host sits behind a proxy, so the rate limit sees real addresses.
- `DATABASE_URL` (optional). A Postgres connection string; data then survives redeploys. Without it, SQLite is used.
- `DATABASE_PATH` (optional). SQLite file, default `data/acadbot.db`. On a host, put it on a persistent disk.

## Structure
    app.py                  Flask routes, knowledge base, matching engine
    curriculum_data.py      Syllabus for every programme (edit this each year)
    clock.py                India Standard Time
    storage.py              SQLite storage
    fees.py                 Fee amounts; answers by programme and year
    calendar_data.py        Academic calendar as data (edit this each year). Feeds the calendar answer
                            and the "Coming up" list on the home page
    curriculum.py           Builds the semester-wise knowledge-base entries from curriculum_data.py;
                            also holds the programme directory shown on the home page (PROGRAMME_GROUPS)
    templates/
      base.html             Layout: head, header, footer, theme bootstrap
      index.html            Home page (hero, topics, programmes, how it works)
      analytics.html        Usage and match-rate report
      _chat.html            Assistant drawer markup
      _footer.html
      error.html            404 / 405 / 500 page
    static/css/
      base.css              Design tokens (colour, type, spacing), reset, buttons, header, footer
      index.css             Home page
      chat.css              Assistant drawer
      analytics.css         Analytics page
    static/js/
      site.js, theme.js     Theme toggle, mobile menu (also loaded on error pages via error.js)
      chat.js, format.js    Drawer logic; turns plain-text answers into structured markup
      analytics.js          Report rendering

## Adding content
Add an entry to `KNOWLEDGE_BASE` in `app.py` (phrases, keywords, response). Answers are plain text:
first line is the title, `HEADING:` lines become section headings, `• Label : value` lines become
label/value rows. Any element with `data-ask="question"` sends that question to the assistant.

## Keeping content current
- The home page's programme table comes from `PROGRAMME_GROUPS` in `curriculum.py` (duration, eligibility, link).
- The academic calendar lives in `calendar_data.py`; the calendar answer and the home page's "Coming up" list are built from it.
- Other dates live in these `KNOWLEDGE_BASE` entries: `admission`, `atkt`, `internal_marks`, `exam_schedule`,
  `results_grading`, `holidays`. Update them each year from the published academic calendar.
- Fee amounts and fee answers live in `fees.py`. `bscit_overview` and the programme overviews (`bca`, `bms`, ...) hold duration and
  eligibility. Re-check these each year.
- Syllabus: edit `curriculum_data.py` only. It holds every programme's semester-wise subjects; `curriculum.py` generates a
  "BMS Sem 3 subjects" answer for each semester and a "BMS syllabus" overview. Placeholder rows in the published pages are
  left out, not guessed.
- Semesters VII and VIII are blank for BCA, BMS, BBA, BAF, BFM and BMM because they had not been published when this was
  checked. Syllabi from other universities do not apply, so they were not used.
- Unit-by-unit detail inside the individual B.Sc. IT subject entries (units, practicals) comes from an earlier syllabus
  and has not been re-verified. The "core subjects" and career lists in the programme overviews were not re-checked.

## Performance and safety (in app.py)
- Static files use versioned URLs (`asset('css/base.css')` adds `?v=<content hash>`) and are cached for a year; pages revalidate; API
  responses are `no-store`.
- HTML, CSS, JS, JSON and SVG are gzip-compressed. Security headers are set on every response.
- `/favicon.ico`, `/apple-touch-icon.png` and `/robots.txt` are served. `/analytics` and the API are disallowed for crawlers.
- Errors: people get a styled page; API paths get JSON.
