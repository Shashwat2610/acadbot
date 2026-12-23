# =============================================================================
#  ACADBOT  —  Academic Chatbot for college students
#  Rule-based question matching over a fixed knowledge base
#  Clean, modular structure — easy to read and extend
# =============================================================================

from __future__ import annotations

from flask import Flask, Response, render_template, request, jsonify, send_from_directory, session, url_for
from fees import all_fees, fees_answer, programmes_in, years_in
import re, uuid, os
import storage
import clock
from datetime import timedelta
from collections import Counter, defaultdict, deque
from functools import lru_cache
from time import monotonic
from werkzeug.middleware.proxy_fix import ProxyFix
import gzip
import hashlib
from werkzeug.exceptions import HTTPException
from calendar_data import calendar_answer, upcoming
from curriculum import install_curriculum, programme_groups

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY")
if not app.secret_key:
    if os.environ.get("FLASK_DEBUG") != "1":
        raise RuntimeError("Set the SECRET_KEY environment variable (or FLASK_DEBUG=1 for local development).")
    app.secret_key = "local-development-only"
app.config.update(SESSION_COOKIE_SAMESITE="Lax", MAX_CONTENT_LENGTH=16 * 1024)
if os.environ.get("TRUST_PROXY") == "1":  # set on hosts that sit behind a proxy
    app.wsgi_app = ProxyFix(app.wsgi_app)

RATE_LIMIT = 120                 # writes per minute from one address (a campus may share one)
_hits = defaultdict(deque)


@app.before_request
def limit_writes():
    if request.method != "POST":
        return None
    now, hits = monotonic(), _hits[request.remote_addr]
    while hits and now - hits[0] > 60:
        hits.popleft()
    if len(hits) >= RATE_LIMIT:
        return jsonify({"error": "Too many messages. Please wait a minute."}), 429
    hits.append(now)

# ─────────────────────────────────────────────────────────────────────────────
#  FILE PATHS  —  all persistent data lives in the /data folder
# ─────────────────────────────────────────────────────────────────────────────
storage.init()


# =============================================================================
#  SECTION 1 — KNOWLEDGE BASE
#
#  Structure of each intent:
#    "intent_name": {
#        "phrases"  : list of multi-word strings (matched with high priority)
#        "keywords" : list of single words     (matched as fallback)
#        "response" : the reply string
#    }
#
#  To ADD a new topic:
#    1. Add a new key to KNOWLEDGE_BASE below
#    2. Fill in phrases, keywords, and response
#    That's it — the NLP engine picks it up automatically.
# =============================================================================

KNOWLEDGE_BASE = {

    # ─── COLLEGE OVERVIEW ────────────────────────────────────────────────────

    "college_overview": {
        "phrases": [
            "about the college",
            "college information", "college details", "tell me about this college",
            "history of college", "college established",
            "naac grade", "iso certified", "autonomous college", "affiliated university",
        ],
        "keywords": ["naac", "autonomous", "affiliated", "accreditation", "iso"],
        "response": (
            "College Overview\n\n"
            "Founded : 1989\n"
            "Status  : NAAC 'A' Grade | ISO 9001:2015 Certified | Autonomous College\n\n"
            "Ask me about programmes, admission, exams, fees or campus facilities."
        )
    },

    "courses_offered": {
        "phrases": [
            "all courses", "courses offered", "list of courses",
            "what courses does the college offer", "programs available",
            "which degree can i take", "all programs", "departments",
        ],
        "keywords": ["courses", "programs", "departments", "degree", "stream"],
        "response": (
            "All Courses Offered\n\n"
            "SCIENCE & IT:\n"
            "• B.Sc. IT  (Information Technology)\n"
            "• B.Sc.     (Data Science)\n"
            "• B.Sc.     (Artificial Intelligence)\n\n"
            "COMPUTER APPLICATIONS:\n"
            "• BCA       (Bachelor of Computer Applications)\n\n"
            "COMMERCE:\n"
            "• B.Com     (General Commerce)\n"
            "• BAF       (Accounting & Finance)\n"
            "• BBI       (Banking & Insurance)\n"
            "• BFM       (Financial Markets)\n"
            "• B.Com     (International Accounting)\n"
            "• B.Com     (Fintech)\n\n"
            "MANAGEMENT:\n"
            "• BMS       (Management Studies)\n"
            "• BBA       (Business Administration)\n\n"
            "ARTS & MEDIA:\n"
            "• BMM       (Mass Media)\n"
            "• BATM      (Arts in Tourism Management)\n"
            "• B.A.      (Economics & other streams)\n\n"
            "POSTGRADUATE:\n"
            "• M.Com     (Accountancy)\n"
            "• M.Com     (Management)\n"
            "• M.A.      (Economics)\n\n"
            "Duration: UG = 3 years (degree) or 4 years (Honours), depending on the programme | PG = 2 years (4 semesters)\n"
            "Ask about a specific course for details."
        )
    },

    # ─── ADMISSIONS ──────────────────────────────────────────────────────────

    "admission": {
        "phrases": [
            "admission process", "how to get admission", "how to apply",
            "admission form", "first year admission", "fy admission",
            "admission for bsc it", "admission for bcom", "admission for bms",
            "admission eligibility", "when does admission start",
            "admission 2025", "admission 2026", "new admission", "apply for admission",
        ],
        "keywords": ["admission", "apply", "enroll", "registration", "eligibility"],
        "response": (
            "Admission Process\n\n"
            "HOW TO APPLY:\n"
            "• Apply through the college's online admission portal (ask the college office for the link)\n\n"
            "TIMELINE 2026-27:\n"
            "• FY Admission window : 26 May – 15 Jun 2026\n"
            "• Academic term starts : 03 Jun 2026\n"
            "• FY lectures begin    : 15 Jun 2026\n"
            "Dates for the next intake are not published yet. Check the college's admission notice for updates.\n\n"
            "ELIGIBILITY (HSC unless stated):\n"
            "• B.Sc. IT, DS, AI : Mathematics and Statistics; min 45% (open) or 40% (reserved)\n"
            "• BCA              : Mathematics and Statistics; min 50% (open) or 45% (reserved); MAH CET\n"
            "• BMS, BBA         : min 50% (general) or 45% (reserved); MAH CET\n"
            "• BAF, BBI, BFM    : min 45% (open) or 40% (reserved)\n"
            "• B.Com            : Maharashtra State Board or equivalent\n"
            "• BMM              : English and a language or Information Technology\n"
            "• BATM, B.A.       : HSC pass\n"
            "• M.Com            : Any bachelor's degree with min 45%\n\n"
            "DOCUMENTS NEEDED:\n"
            "• HSC / Degree marksheet\n"
            "• Aadhar card\n"
            "• School leaving certificate\n"
            "• Caste certificate (if applicable)\n"
            "• Passport-size photographs\n"
            "• Bank account details\n\n"
            "Admission is merit-based. BCA, BMS and BBA also need a MAH CET score."
        )
    },

    # ─── B.Sc. IT ─────────────────────────────────────────────────────────────

    "bscit_overview": {
        "phrases": [
            "bsc it course", "b.sc it details", "about bsc it",
            "bsc information technology", "bsc it eligibility",
            "bsc it duration", "bsc it program",
        ],
        "keywords": ["bscit", "b.sc it"],
        "response": (
            "B.Sc. IT: Bachelor of Science in Information Technology\n\n"
            "Duration   : 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC with Mathematics and Statistics; min 45% (open) or 40% (reserved)\n"
            "\n"
            "FOCUS AREAS:\n"
            "• Programming and software development\n"
            "• Database management\n"
            "• Web technologies\n"
            "• Networking and cyber security\n"
            "• Software engineering\n"
            "• Cloud fundamentals\n\n"
            "CAREER OPTIONS:\n"
            "• Software Developer / Web Developer\n"
            "• System Analyst / Business Analyst\n"
            "• Database Administrator\n"
            "• Network Administrator / Cybersecurity Analyst\n"
            "• IT Support / Cloud Support Engineer\n"
            "• IT Consultant\n\n"
            "Ask for a specific semester, for example 'B.Sc. IT Sem 3 subjects'."
        )
    },



    # ─── INDIVIDUAL B.Sc. IT SUBJECTS ────────────────────────────────────────

    "flutter": {
        "phrases": ["flutter", "flutter subject", "tell me about flutter", "flutter app development"],
        "keywords": ["flutter"],
        "response": (
            "Flutter\n\n"
            "Type: Major | Semester VI\n\n"
            "Listed as a Major subject in B.Sc. IT Semester VI. Detailed units are in the IT department's syllabus booklet."
        )
    },

    "network_security": {
        "phrases": [
            "network security", "25ubit501", "ubit501",
            "tell me about network security", "network security subject",
        ],
        "keywords": ["netsec"],
        "response": (
            "Network Security\n\n"
            "Type: Minor | Semester V\n\n"
            "UNITS:\n"
            "1. Intro & Threats: CIA Triad, malware, DoS/DDoS\n"
            "2. Cryptography: AES, RSA, TLS/SSL, digital signatures\n"
            "3. Security Technologies: Firewalls, VPNs, IDS/IPS\n"
            "4. Wireless & Web Sec: WPA3, OWASP Top 10\n"
            "5. Monitoring & Law: Wireshark, Nmap, IT Act\n\n"
            "PRACTICALS: Wireshark analysis, AES in Python, Nmap scanning, OWASP ZAP"
        )
    },

    "mern_stack": {
        "phrases": [
            "mern stack", "full stack web development", "25ubit601",
            "tell me about mern", "fullstack subject",
        ],
        "keywords": ["mern", "fullstack"],
        "response": (
            "Full-Stack Web Development: MERN Stack\n\n"
            "Type: Major | Semester VI\n\n"
            "MERN STACK:\n"
            "• M: MongoDB   (NoSQL database)\n"
            "• E: Express.js (backend framework)\n"
            "• R: React.js   (frontend library)\n"
            "• N: Node.js    (JavaScript runtime)\n\n"
            "Topics: REST APIs, JWT auth, state management, deployment, CI/CD"
        )
    },

    "iot": {
        "phrases": [
            "internet of things", "iot subject", "25ubit603",
            "tell me about iot", "iot details",
        ],
        "keywords": [],
        "response": (
            "Internet of Things: IoT\n\n"
            "Type: Minor | Semester VI\n\n"
            "UNITS:\n"
            "1. IoT Architecture: layers, devices, gateways, cloud\n"
            "2. Sensors: types, interfacing, data collection\n"
            "3. Microcontrollers: Arduino & Raspberry Pi\n"
            "4. Protocols: MQTT, HTTP, CoAP, Zigbee\n"
            "5. Cloud & Security: AWS IoT, Azure IoT, IoT security\n\n"
            "PRACTICALS: Arduino wiring, Raspberry Pi GPIO, MQTT pub/sub"
        )
    },

    "blockchain": {
        "phrases": [
            "blockchain", "25ubit602", "tell me about blockchain",
            "smart contract subject", "blockchain subject",
        ],
        "keywords": ["web3"],
        "response": (
            "Blockchain\n\n"
            "Blockchain is no longer listed in the B.Sc. IT Semester VI curriculum on the college website.\n"
            "Semester VI Major subjects are now Full-Stack Web Development (MERN), Flutter and Software Testing.\n\n"
            "Blockchain Technology is still offered as a value-added certificate course by the IT department.\n\n"
            "Ask me about Sem 6 subjects for the full list."
        )
    },

    "software_testing": {
        "phrases": [
            "software testing", "25ubit604", "tell me about software testing",
            "testing subject",
        ],
        "keywords": ["selenium", "junit"],
        "response": (
            "Software Testing\n\n"
            "Type: Major | Semester VI\n\n"
            "Topics:\n"
            "• Black-box & white-box testing\n"
            "• Unit, integration, system, acceptance testing\n"
            "• Test-driven development (TDD)\n"
            "• Automation with Selenium & JUnit\n"
            "• Test case design & quality assurance"
        )
    },

    "advanced_java": {
        "phrases": [
            "advanced java", "25ubit504", "tell me about advanced java",
            "java subject",
        ],
        "keywords": [],
        "response": (
            "Advanced Java\n\n"
            "Type: Major | Semester V\n\n"
            "Topics: JDBC, Servlets, JSP, Hibernate ORM,\n"
            "Spring framework, multithreading, enterprise Java.\n\n"
            "Practicals: CRUD with JDBC, Servlet login, Spring MVC mini app."
        )
    },

    "software_engineering": {
        "phrases": [
            "software engineering", "25ubit503", "agile methodologies",
            "tell me about software engineering", "se subject",
        ],
        "keywords": ["sdlc", "scrum", "agile", "devops"],
        "response": (
            "Software Engineering & Agile Methodologies\n\n"
            "Type: Major | Semester V\n\n"
            "UNITS:\n"
            "1. SDLC Models: Waterfall, Spiral, V-Model, Agile\n"
            "2. Requirements: SRS, UML diagrams\n"
            "3. Design: MVC, Microservices, Design Patterns\n"
            "4. Agile & DevOps: Scrum, Kanban, JIRA, Docker, CI/CD\n"
            "5. Testing: TDD, Selenium, JUnit, versioning"
        )
    },

    "mobile_app": {
        "phrases": [
            "mobile app development", "25ubit505", "android subject",
            "tell me about mobile app",
        ],
        "keywords": ["android", "flutter", "kotlin"],
        "response": (
            "Mobile App Development\n\n"
            "Type: Elective | Semester V\n\n"
            "Topics: Android/cross-platform development,\n"
            "activity lifecycle, REST API integration, Firebase,\n"
            "UI components, app publishing on Play Store."
        )
    },

    "spring_boot": {
        "phrases": [
            "spring boot", "25ubit605", "tell me about spring boot",
            "spring boot subject",
        ],
        "keywords": ["spring"],
        "response": (
            "Spring Boot\n\n"
            "Type: Elective | Semester VI\n\n"
            "Topics: Spring MVC, Spring Data JPA, Spring Security,\n"
            "Hibernate integration, microservices with Spring Cloud,\n"
            "building and securing REST APIs."
        )
    },

    "game_programming": {
        "phrases": [
            "game programming", "game programming with python", "25ubit606",
            "tell me about game programming", "pygame subject",
        ],
        "keywords": ["pygame", "gaming"],
        "response": (
            "Game Programming with Python\n\n"
            "Type: Elective | Semester VI\n\n"
            "Topics: Pygame library, game loop, sprites, collision detection,\n"
            "physics simulation, scoring systems, AI opponents (Minimax algorithm),\n"
            "level design."
        )
    },

    "ai_driven_software": {
        "phrases": [
            "ai driven software", "25ubit607", "tell me about ai driven software",
            "ai software subject", "machine learning subject",
        ],
        "keywords": [],
        "response": (
            "AI-Driven Software Development\n\n"
            "Type: Elective | Semester VI\n\n"
            "Topics: Integrating AI/ML into applications,\n"
            "NLP pipelines, computer vision APIs, AI-assisted coding,\n"
            "ML model deployment with Flask/FastAPI."
        )
    },

    "web_dev_framework": {
        "phrases": [
            "web development framework", "25ubit502", "web framework subject",
            "tell me about web development framework",
        ],
        "keywords": [],
        "response": (
            "Web Development Framework\n\n"
            "This subject is no longer listed in the B.Sc. IT Semester V curriculum on the college website.\n"
            "Semester V Major subjects are now Advanced Java, Indian Knowledge Systems for Computing, Intelligence and Data Traditions, and Software Engineering & Agile Methodologies.\n\n"
            "Ask me about Sem 5 subjects for the full list."
        )
    },




    # ─── BCA ─────────────────────────────────────────────────────────────────


    # ─── B.COM ───────────────────────────────────────────────────────────────

    "bcom": {
        "phrases": [
            "bcom course", "b.com details", "about bcom",
            "bachelor of commerce", "bcom subjects", "bcom syllabus",
            "bcom eligibility", "bcom duration", "general commerce",
            "what is bcom",
        ],
        "keywords": ["bcom", "b.com", "commerce"],
        "response": (
            "B.Com: Bachelor of Commerce\n\n"
            "Duration   : 3 years (degree) or 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC (Std. XII) from the Maharashtra State Board or an equivalent examination\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Financial Accounting & Bookkeeping\n"
            "• Cost Accounting & Management Accounting\n"
            "• Business Economics & Statistics\n"
            "• Business Law & Company Law\n"
            "• Direct & Indirect Taxation\n"
            "• Auditing & Assurance\n"
            "• Commerce & Business Management\n"
            "• Foundation of IT\n\n"
                        "CAREER OPTIONS:\n"
            "• Accountant / Tax Consultant / Auditor\n"
            "• Banking & Finance sector\n"
            "• Government exams (CA, CMA, CS preparation)\n"
            "• MBA / M.Com higher studies"
        )
    },







    # ─── BAF ─────────────────────────────────────────────────────────────────

    "baf": {
        "phrases": [
            "baf course", "bachelor of accounting and finance",
            "about baf", "baf details", "baf eligibility",
            "baf subjects", "baf syllabus", "accounting and finance",
            "baf duration", "what is baf",
        ],
        "keywords": ["baf", "accountancy", "finance course"],
        "response": (
            "BAF: Bachelor of Accounting & Finance\n\n"
            "Duration   : 3 years (degree) or 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC with min 45% (open) or 40% (reserved)\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Financial Accounting (Advanced)\n"
            "• Cost Accounting & Management Accounting\n"
            "• Direct Tax & Indirect Tax (GST)\n"
            "• Auditing & Assurance\n"
            "• Corporate Finance & Financial Management\n"
            "• Company Law & Securities Regulation\n"
            "• Investment Analysis & Portfolio Management\n"
            "• Financial Services & Markets\n\n"
                        "CAREER OPTIONS:\n"
            "• Chartered Accountant (CA) preparation\n"
            "• Cost & Management Accountant (CMA)\n"
            "• Finance Manager / CFO track\n"
            "• Investment Analyst / Equity Researcher\n"
            "• Banking & Insurance sector\n\n"
            "BAF suits students planning to take the CA, CMA or CS exams."
        )
    },


    # ─── BBI ─────────────────────────────────────────────────────────────────

    "bbi": {
        "phrases": [
            "bbi course", "bachelor of banking and insurance",
            "about bbi", "bbi details", "bbi subjects",
            "bbi syllabus", "banking and insurance course",
            "what is bbi",
        ],
        "keywords": ["bbi", "banking insurance"],
        "response": (
            "BBI: Bachelor of Banking & Insurance\n\n"
            "Duration   : 3 years (degree) or 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC with min 45% (open) or 40% (reserved)\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Principles of Banking & Bank Management\n"
            "• Banking Law & Practice\n"
            "• Principles of Insurance (Life & Non-Life)\n"
            "• Risk Management & Underwriting\n"
            "• Financial Accounting & Taxation\n"
            "• Business Economics & Statistics\n"
            "• Information Technology in Banking\n"
            "• Claims & Settlements\n\n"
            "CAREER OPTIONS:\n"
            "• Bank PO / Bank Clerk (IBPS exams)\n"
            "• Insurance Officer / Underwriter\n"
            "• Risk Manager\n"
            "• Financial Advisor\n"
            "• IRDA / RBI regulated roles"
        )
    },

    # ─── BFM ─────────────────────────────────────────────────────────────────

    # ─── BMS ─────────────────────────────────────────────────────────────────

    "bms": {
        "phrases": [
            "bms course", "bachelor of management studies",
            "about bms", "bms details", "bms eligibility",
            "bms subjects", "bms syllabus", "bms duration",
            "management studies course", "what is bms",
        ],
        "keywords": ["bms", "management studies"],
        "response": (
            "BMS: Bachelor of Management Studies\n\n"
            "Duration   : 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC with min 50% (general) or 45% (reserved); admission through the MAH CET\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Principles of Management\n"
            "• Business Communication & Soft Skills\n"
            "• Business Economics (Micro & Macro)\n"
            "• Financial Management & Accounting\n"
            "• Human Resource Management (HRM)\n"
            "• Marketing Management\n"
            "• Operations Management\n"
            "• Strategic Management\n"
            "• International Business\n"
            "• Entrepreneurship Development\n"
            "• Research Methodology & Project\n\n"
                        "CAREER OPTIONS:\n"
            "• Business Manager / Management Trainee\n"
            "• HR Manager / Recruiter\n"
            "• Marketing Executive / Brand Manager\n"
            "• Operations Manager\n"
            "• Entrepreneur\n"
            "• MBA / PGDM (higher studies)"
        )
    },


    # ─── BBA ─────────────────────────────────────────────────────────────────

    "bba": {
        "phrases": [
            "bba course", "bachelor of business administration",
            "about bba", "bba details", "bba eligibility",
            "bba subjects", "bba syllabus", "business administration",
            "what is bba",
        ],
        "keywords": ["bba", "business administration"],
        "response": (
            "BBA: Bachelor of Business Administration\n\n"
            "Duration   : 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC with min 50% (general) or 45% (reserved); admission through the MAH CET\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Business Management & Leadership\n"
            "• Business Communication\n"
            "• Financial Accounting & Corporate Finance\n"
            "• Marketing & Digital Marketing\n"
            "• Human Resource Management\n"
            "• Operations & Supply Chain Management\n"
            "• Business Analytics & IT\n"
            "• Business Ethics & Corporate Governance\n"
            "• Entrepreneurship & Innovation\n"
            "• International Business\n\n"
            "CAREER OPTIONS:\n"
            "• Business Development Executive\n"
            "• Marketing Manager\n"
            "• HR Executive\n"
            "• Operations Analyst\n"
            "• Entrepreneur\n"
            "• MBA (higher studies)"
        )
    },

    # ─── BMM ─────────────────────────────────────────────────────────────────

    "bmm": {
        "phrases": [
            "bmm course", "bachelor of mass media",
            "about bmm", "bmm details", "bmm eligibility",
            "bmm subjects", "bmm syllabus", "mass media course",
            "what is bmm", "journalism course",
        ],
        "keywords": ["bmm", "mass media", "journalism", "advertising"],
        "response": (
            "BMM: BA in Multimedia and Mass Communication (BAMMC)\n\n"
            "Duration   : 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC (Std. XII) with English and a language or Information Technology\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Print Journalism & Feature Writing\n"
            "• Broadcast Media (TV & Radio)\n"
            "• Digital Journalism & Social Media\n"
            "• Advertising & Brand Communication\n"
            "• Public Relations & Corporate Communication\n"
            "• Photography & Videography\n"
            "• Film Studies & Scriptwriting\n"
            "• Media Laws & Ethics\n"
            "• Research Methods in Media\n\n"
            "SPECIALISATION GROUPS (from Sem II):\n"
            "• Group 1: Advertising\n"
            "• Group 2: Journalism\n\n"
            "CAREER OPTIONS:\n"
            "• Journalist / Reporter / Editor\n"
            "• Copywriter / Content Writer\n"
            "• PR Executive / Brand Manager\n"
            "• Film & Television Production\n"
            "• Social Media Manager\n"
            "• Digital Marketing Specialist"
        )
    },

    # ─── M.COM ───────────────────────────────────────────────────────────────

    "mcom": {
        "phrases": [
            "mcom course", "master of commerce", "m.com details",
            "about mcom", "mcom eligibility", "mcom subjects",
            "mcom syllabus", "mcom duration", "postgraduate commerce",
            "what is mcom", "pg course",
        ],
        "keywords": ["mcom", "m.com", "postgraduate", "pg commerce"],
        "response": (
            "M.Com: Master of Commerce\n\n"
            "Duration       : 2 years (4 semesters)\n"
            "Eligibility    : Any bachelor's degree with min 45%\n"
            "Specializations: Advanced Accounting | Business Management\n"
            "\n"
            "Ask me about M.Com Sem 1, 2, 3 or 4 subjects for the full list for each track.\n\n"
            "CAREER OPTIONS:\n"
            "• Lecturer / Professor (after NET/SET)\n"
            "• Senior Accountant / CFO track\n"
            "• CA / CMA / CS (professional exams)\n"
            "• PhD / Research"
        )
    },

    # ─── B.Sc. DATA SCIENCE & AI ─────────────────────────────────────────────

    "data_science": {
        "phrases": [
            "data science course", "bsc data science",
            "about data science", "data science details",
            "data science eligibility", "data science subjects",
        ],
        "keywords": ["data science"],
        "response": (
            "B.Sc. Data Science\n\n"
            "Duration   : 3 years (degree) or 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC with Mathematics and Statistics; min 45% (open) or 40% (reserved)\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Python Programming & Statistics\n"
            "• Data Wrangling & Visualization\n"
            "• Machine Learning Algorithms\n"
            "• Deep Learning & Neural Networks\n"
            "• Big Data Analytics (Hadoop, Spark)\n"
            "• Database Systems (SQL & NoSQL)\n"
            "• Natural Language Processing (NLP)\n"
            "• Data Mining & Warehousing\n\n"
            "CAREER OPTIONS:\n"
            "• Data Analyst / Data Scientist\n"
            "• ML Engineer / AI Researcher\n"
            "• Business Intelligence Analyst\n"
            "• Data Engineer"
        )
    },

    "ai_course": {
        "phrases": [
            "artificial intelligence course", "bsc artificial intelligence",
            "about ai course", "ai course details", "ai course eligibility",
            "bsc ai subjects",
        ],
        "keywords": [],
        "response": (
            "B.Sc. Artificial Intelligence\n\n"
            "Duration   : 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC with Mathematics and Statistics; min 45% (open) or 40% (reserved)\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Python & Programming Fundamentals\n"
            "• Mathematics for AI (Calculus, Linear Algebra)\n"
            "• Machine Learning & Deep Learning\n"
            "• Computer Vision & Image Processing\n"
            "• Natural Language Processing\n"
            "• Robotics & Automation basics\n"
            "• AI Ethics & Governance\n"
            "• Capstone Project\n\n"
            "CAREER OPTIONS:\n"
            "• AI Engineer / ML Engineer\n"
            "• Computer Vision Engineer\n"
            "• NLP Engineer\n"
            "• AI Researcher"
        )
    },

    # ─── BCA SEMESTER SUBJECTS ────────────────────────────────────────────────


    # ─── BFM ─────────────────────────────────────────────────────────────────

    "bfm": {
        "phrases": [
            "bfm course", "bachelor of financial markets",
            "about bfm", "bfm details", "bfm eligibility",
            "bfm subjects", "bfm syllabus", "financial markets course",
            "what is bfm", "stock market course",
        ],
        "keywords": ["bfm", "financial markets", "stock market course"],
        "response": (
            "BFM: Bachelor of Financial Markets\n\n"
            "Duration   : 3 years (degree) or 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC with min 45% (open) or 40% (reserved)\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Financial Markets & Capital Markets\n"
            "• Equity, Debt & Derivative Markets\n"
            "• Mutual Funds & Portfolio Management\n"
            "• Securities Analysis & Valuation\n"
            "• Financial Planning & Wealth Management\n"
            "• Corporate Finance & Investment Banking\n"
            "• Financial Risk Management\n"
            "• Commodity Markets & Foreign Exchange\n"
            "• NISM / NCFM Certification preparation\n\n"
            "CAREER OPTIONS:\n"
            "• Stock Broker / Equity Analyst\n"
            "• Mutual Fund Advisor / Wealth Manager\n"
            "• Investment Banker\n"
            "• Risk Analyst / Compliance Officer\n"
            "• Financial Planner (CFP)\n\n"
            "BFM suits students interested in stock markets and investments."
        )
    },


    # ─── BBI SEMESTER SUBJECTS ────────────────────────────────────────────────


    # ─── BBA SEMESTER SUBJECTS ────────────────────────────────────────────────


    # ─── BMM SEMESTER SUBJECTS ────────────────────────────────────────────────


    # ─── BATM ─────────────────────────────────────────────────────────────────

    "batm": {
        "phrases": [
            "batm course", "bachelor of arts tourism management",
            "about batm", "batm details", "batm eligibility",
            "batm subjects", "tourism management course",
            "what is batm", "tourism course",
        ],
        "keywords": ["batm", "tourism", "travel management"],
        "response": (
            "BATM: Bachelor of Arts in Tourism Management\n\n"
            "Duration   : 3 years (6 semesters)\n"
            "Eligibility: HSC pass (any stream)\n"
            "\n"
            "CORE SUBJECTS:\n"
            "• Introduction to Tourism & Travel Industry\n"
            "• Geography of Tourism\n"
            "• Hotel & Hospitality Management\n"
            "• Tour Operations & Travel Agency Management\n"
            "• Airline & Transport Management\n"
            "• Event Management\n"
            "• Cultural Tourism & Heritage Studies\n"
            "• Tourism Marketing & Digital Promotion\n"
            "• Foreign Language (basic)\n\n"
            "CAREER OPTIONS:\n"
            "• Travel Agent / Tour Operator\n"
            "• Hotel & Hospitality Manager\n"
            "• Airline Staff / Airport Ground Services\n"
            "• Event Coordinator\n"
            "• Tourism Marketing Executive\n"
            "• Government Tourism Department"
        )
    },

    # ─── M.COM SEMESTER SUBJECTS ─────────────────────────────────────────────


    # ─── SCHOLARSHIP ─────────────────────────────────────────────────────────

    "scholarship": {
        "phrases": [
            "scholarship", "scholarship eligibility", "how to get scholarship",
            "freeship", "merit scholarship", "government scholarship",
            "ebc scholarship", "obc scholarship", "sc st scholarship",
            "scholarship amount", "scholarship documents", "minority scholarship",
        ],
        "keywords": ["scholarship", "freeship", "concession"],
        "response": (
            "Scholarships & Freeship\n\n"
            "GOVERNMENT SCHOLARSHIPS:\n"
            "• EBC Freeship : For families with income < Rs 1 lakh/year\n"
            "• OBC / SBC Scholarship : For eligible caste categories\n"
            "• SC / ST / NT / DT Scholarship : Post-matric scholarship\n"
            "• Minority Scholarship : For notified minority communities\n"
            "• Central Sector Scholarship : 80th percentile HSC students\n\n"
            "COLLEGE-LEVEL:\n"
            "• Merit scholarships for first-class distinction students\n"
            "• Sports & Cultural achievement-based fee concessions\n\n"
            "HOW TO APPLY:\n"
            "• Apply online at mahadbt.maharashtra.gov.in (state schemes)\n"
            "• Apply during admission: first month of academic year\n"
            "• Submit income certificate, caste certificate, marksheet\n\n"
            "CONTACT:\n"
            "• Visit the college office or scholarship helpdesk"
        )
    },

    # ─── NAAC & RECOGNITION ──────────────────────────────────────────────────

    "naac": {
        "phrases": [
            "naac accreditation", "naac grade", "college naac",
            "iqac", "quality certification", "iso certification",
            "autonomous college meaning", "university affiliation",
            "about naac", "college recognition", "college grade",
        ],
        "keywords": ["naac", "iqac", "autonomous", "accreditation"],
        "response": (
            "NAAC & Accreditation\n\n"
            "• NAAC Grade    : 'A' Grade (Accredited by NAAC)\n"
            "• ISO Status    : ISO 9001:2015 Quality Certified\n"
            "• College Type  : Autonomous College\n"
            "\n"
            "WHAT AUTONOMOUS MEANS FOR STUDENTS:\n"
            "• College sets its own exam papers (not the university)\n"
            "• College issues its own exam and marksheets under the university\n\n"
            "IQAC (Internal Quality Assurance Cell):\n"
            "• Monitors teaching quality and student outcomes\n"
            "• Organizes workshops, seminars, faculty development\n"
            "• Maintains quality benchmarks for accreditation renewal\n\n"
            "NAAC grades colleges on teaching, infrastructure and student outcomes."
        )
    },

    # ─── COLLEGE RULES & DISCIPLINE ──────────────────────────────────────────

    "college_rules": {
        "phrases": [
            "college rules", "college regulations", "discipline rules",
            "code of conduct", "dress code", "mobile phone rules",
            "ragging", "anti ragging", "college discipline",
            "student rules", "campus rules",
        ],
        "keywords": ["rules", "regulations", "conduct", "discipline"],
        "response": (
            "College Rules & Code of Conduct\n\n"
            "GENERAL RULES:\n"
            "• College ID card must be worn on campus at all times\n"
            "• Maintain silence in library, corridors, and examination halls\n"
            "• Mobile phones must be on silent mode inside classrooms\n"
            "• No use of mobile phones during lectures\n\n"
            "DRESS CODE:\n"
            "• Formal/semi-formal attire expected on campus\n"
            "• Formal dress compulsory on exam days and viva days\n\n"
            "ANTI-RAGGING:\n"
            "• Ragging is not tolerated\n"
            "• Anti-ragging committee and helpline active\n"
            "• Any form of ragging leads to suspension/expulsion\n\n"
            "LIBRARY:\n"
            "• No talking or food inside the library\n"
            "• Return books on time to avoid fines\n\n"
            "EXAMINATIONS:\n"
            "• Hall ticket mandatory for appearing in exams\n"
            "• No copying or malpractice: leads to cancellation of paper\n\n"
            "For the full rulebook, visit the college office."
        )
    },

    # ─── ATKT / BACKLOG ──────────────────────────────────────────────────────

    "atkt": {
        "phrases": [
            "atkt", "atkt rules", "backlog exam", "how to clear atkt",
            "failed subject", "failed in exam", "atkt form filling",
            "atkt exam date", "allowed to keep terms", "kt exam",
        ],
        "keywords": ["atkt", "backlog", "failed", "kt"],
        "response": (
            "ATKT: Allowed To Keep Terms\n\n"
            "ATKT RULES:\n"
            "• You can appear for higher semester exams even if you failed\n"
            "  in the previous semester, subject to conditions\n"
            "• Maximum 2 subjects in ATKT allowed to proceed to next semester\n"
            "• Students with ATKT must clear it within the allowed attempts\n\n"
            "ATKT EXAM SCHEDULE (2026-27):\n"
            "• Form filling         : 10 Dec 2026 – 20 Jan 2027\n"
            "• ATKT Exam (UG & PG)  : 24 Feb – 12 Mar 2027\n\n"
            "EARLIER ROUND (HELD IN 2026):\n"
            "• Form filling         : 01–26 May 2026\n"
            "• Supplementary exam   : 05–22 Jun 2026\n\n"
            "• Forms available at college exam office\n\n"
            "IMPORTANT:\n"
            "• Passing marks: 40% per subject\n"
            "• For exact ATKT rules per course, check with the exam office"
        )
    },

    # ─── REVALUATION ─────────────────────────────────────────────────────────

    "revaluation": {
        "phrases": [
            "revaluation", "rechecking marks", "how to apply revaluation",
            "revaluation process", "photocopy of answer sheet",
            "result wrong", "marks wrong", "apply for rechecking",
        ],
        "keywords": ["revaluation", "rechecking", "photocopy answer"],
        "response": (
            "Revaluation / Rechecking\n\n"
            "PROCESS:\n"
            "• Apply for revaluation within 15 days of result declaration\n"
            "• Fill the revaluation form at the examination office\n"
            "• Pay the prescribed revaluation fee per subject\n\n"
            "TYPES AVAILABLE:\n"
            "• Revaluation : Full re-checking of the answer paper\n"
            "• Photocopy   : You can request a photocopy of your answer sheet\n"
            "  first to check before applying for full revaluation\n\n"
            "RESULT:\n"
            "• Revaluation result declared within 30–45 days\n"
            "• If marks increase, original fee is refunded\n\n"
            "CONTACT:\n"
            "• Visit the Examination Office during office hours\n"
            "• 9 AM – 5 PM, Monday to Saturday"
        )
    },

    # ─── CAREER GUIDANCE ─────────────────────────────────────────────────────

    "career_guidance": {
        "phrases": [
            "career after bcom", "career after bms", "career after baf",
            "career after bscit", "career after bca", "career after bmm",
            "career after bbi", "career after bfm", "career after batm",
            "career after mcom", "career options", "what to do after",
            "job opportunities", "scope after degree", "further studies",
            "higher studies after bcom", "which course has better scope",
        ],
        "keywords": ["career", "job", "scope", "future", "higher studies"],
        "response": (
            "Career Guide: After Your Degree\n\n"
            "B.Sc. IT / BCA:\n"
            "• Software Developer, Web Developer, AI/ML Engineer\n"
            "• Higher studies: MCA, M.Sc. IT, MBA Tech\n\n"
            "B.Com / BAF / BBI / BFM:\n"
            "• Accountant, Tax Consultant, Banker, Investment Analyst\n"
            "• Professional exams: CA, CMA, CS, CFA, FRM\n"
            "• Higher studies: M.Com, MBA Finance\n\n"
            "BMS / BBA:\n"
            "• Business Manager, HR Manager, Marketing Executive\n"
            "• Higher studies: MBA / PGDM (top B-Schools)\n\n"
            "BMM:\n"
            "• Journalist, Content Writer, PR Executive, Digital Marketer\n"
            "• Higher studies: MA in Mass Communication, PG Diploma\n\n"
            "BATM:\n"
            "• Travel Agent, Hotel Manager, Airline Staff, Event Coordinator\n"
            "• Higher studies: PG Diploma in Hospitality / MBA Tourism\n\n"
            "M.Com:\n"
            "• Professor / Lecturer (after NET/SET), CFO track, Research / PhD\n\n"
            "Ask about a specific course for more detail."
        )
    },

    # ─── COURSE COMPARISON ───────────────────────────────────────────────────

    "course_comparison": {
        "phrases": [
            "difference between bcom and baf", "bcom vs baf",
            "difference between bms and bba", "bms vs bba",
            "difference between bscit and bca", "bscit vs bca",
            "difference between bbi and bfm", "bbi vs bfm",
            "which is better bcom or baf", "which course should i choose",
            "bcom or bms which is better", "baf or bbi",
        ],
        "keywords": ["difference between", "vs", "which is better", "compare courses"],
        "response": (
            "Course Comparison\n\n"
            "B.COM vs BAF:\n"
            "• B.Com: General commerce, broader and useful for most roles\n"
            "• BAF  : Accounting & Finance focus; a common route to CA and CMA\n\n"
            "BMS vs BBA:\n"
            "• BMS: Management Studies, with more theory and research\n"
            "• BBA: Business Administration, with a more practical focus\n"
            "• Both lead to MBA.\n\n"
            "B.Sc. IT vs BCA:\n"
            "• B.Sc. IT: More technical, covering networks, security and AI\n"
            "• BCA     : Broader computer applications, focused on development\n"
            "• Both lead to software careers. B.Sc. IT is slightly more technical.\n\n"
            "BBI vs BFM:\n"
            "• BBI: Banking & Insurance operations\n"
            "• BFM: Stock markets, investments, and financial planning\n\n"
            "Still unsure? Speak to the college counsellor."
        )
    },

    # ─── SPORTS & EXTRA-CURRICULAR ────────────────────────────────────────────

    "sports_activities": {
        "phrases": [
            "sports facilities", "sports at the college", "college sports",
            "extra curricular activities", "clubs at college", "cultural fest",
            "nss", "ncc", "student council", "college events",
            "co curricular", "annual day", "college festival",
        ],
        "keywords": ["sports", "club", "nss", "ncc", "cultural", "fest", "event"],
        "response": (
            "Sports & Extra-Curricular Activities\n\n"
            "SPORTS:\n"
            "• Cricket, Football, Basketball, Volleyball courts\n"
            "• Table Tennis, Carrom, Chess available\n"
            "• Inter-college and university-level tournaments\n"
            "• Sports scholarship for outstanding athletes\n\n"
            "SOCIAL ACTIVITIES:\n"
            "• NSS (National Service Scheme): community service\n"
            "• NCC (National Cadet Corps): defence oriented\n\n"
            "CLUBS & COMMITTEES:\n"
            "• Student Council (elected representatives)\n"
            "• Drama & Theatre Club\n"
            "• Music & Dance Club\n"
            "• Literary Club & Debating Society\n"
            "• IT & Coding Club\n"
            "• Finance & Investment Club\n"
            "• Entrepreneurship Cell\n\n"
            "ANNUAL EVENTS:\n"
            "• Annual Cultural Fest (semester 2)\n"
            "• Annual Prize Distribution Day\n"
            "• Sports Day\n"
            "• Intercollegiate competitions throughout the year"
        )
    },

    # ─── CANTEEN & FOOD ───────────────────────────────────────────────────────

    "canteen": {
        "phrases": [
            "canteen", "college canteen", "food at college",
            "cafeteria", "mess", "tiffin", "food facility",
            "eating at college", "canteen timing",
        ],
        "keywords": ["canteen", "cafeteria", "food", "mess"],
        "response": (
            "Canteen\n\n"
            "• Canteen is located on the ground floor of the college building\n"
            "• Timings: 8:30 AM – 5:30 PM (Monday to Saturday)\n"
            "• Serves snacks, meals, beverages, and daily specials\n"
            "• Seating available inside and outside the canteen area\n\n"
            "For specific menu or pricing queries, visit the canteen directly."
        )
    },

    # ─── TRANSPORT / HOSTEL ──────────────────────────────────────────────────

    "transport_hostel": {
        "phrases": [
            "hostel facility", "hostel available", "accommodation",
            "college hostel", "transport facility", "bus service",
            "how to reach college", "college transport",
            "train station near college", "nearest station",
        ],
        "keywords": ["hostel", "accommodation", "transport", "bus"],
        "response": (
            "Transport & Accommodation\n\n"
            "HOSTEL:\n"
            "• The college does not have an attached hostel facility\n"
            "• Students can explore private PG/hostel options near the college\n\n"
            "HOW TO REACH COLLEGE:\n"
            "• Ask the college office for directions and the nearest railway, bus and cab options"
        )
    },

    # ─── INTERNAL COMPLAINT / GRIEVANCE ──────────────────────────────────────

    "grievance": {
        "phrases": [
            "grievance cell", "complaint", "file complaint",
            "anti sexual harassment", "posh committee",
            "students grievance", "internal complaint committee",
            "how to raise complaint", "complaint against teacher",
        ],
        "keywords": ["grievance", "complaint", "harassment", "posh"],
        "response": (
            "Grievance & Complaint\n\n"
            "STUDENT GRIEVANCE CELL:\n"
            "• Handles academic and non-academic grievances\n"
            "• Submit written complaint to the Principal's office\n"
            "• Also available: suggestion/complaint box at college entrance\n\n"
            "ANTI-SEXUAL HARASSMENT (POSH):\n"
            "• Internal Complaints Committee (ICC) is active\n"
            "• Any form of sexual harassment must be reported to ICC\n"
            "• Complaints are treated with strict confidentiality\n\n"
            "ANTI-RAGGING:\n"
            "• Anti-ragging committee handles all ragging complaints\n"
            "• You can also report at: antiragging.in\n\n"
            "CONTACT:\n"
            "• Principal's Office: visit during office hours"
        )
    },

    # ─── EXAM HALL TICKET ─────────────────────────────────────────────────────

    "hall_ticket": {
        "phrases": [
            "hall ticket", "admit card", "exam admit card",
            "how to get hall ticket", "exam hall pass",
            "when will hall ticket come", "hall ticket download",
        ],
        "keywords": ["hall ticket", "admit card"],
        "response": (
            "Hall Ticket / Admit Card\n\n"
            "• Hall tickets are issued before semester exams\n"
            "• Distributed through the college examination office\n"
            "• Also available on the college website\n"
            "• Usually released 7–10 days before exam date\n\n"
            "CONDITIONS TO GET HALL TICKET:\n"
            "• Minimum 75% attendance is mandatory\n"
            "• All college fees must be paid up to date\n"
            "• Library books must be returned / no pending dues\n\n"
            "IMPORTANT:\n"
            "• Carry hall ticket + college ID on every exam day\n"
            "• Examinees without hall ticket will NOT be allowed to write exam\n\n"
            "For issues, contact the Examination Office."
        )
    },

    # ─── INTERNSHIP OPPORTUNITIES ─────────────────────────────────────────────

    "internship": {
        "phrases": [
            "internship", "summer internship", "internship opportunities",
            "how to find internship", "college internship support",
            "internship portal", "paid internship", "industrial training",
        ],
        "keywords": ["internship"],
        "response": (
            "Internships\n\n"
            "• Training & Placement Cell assists students in finding internships\n"
            "• Companies regularly visit campus for internship offers\n"
            "• Internship portals: Internshala, LinkedIn, Naukri, Indeed\n\n"
            "COURSE-SPECIFIC:\n"
            "• B.Sc. IT / BCA: Tech companies, IT firms, startups\n"
            "• BMS / BBA     : Management consultancy, FMCG, marketing firms\n"
            "• BAF / B.Com   : CA firms, banks, finance companies\n"
            "• BMM           : Media houses, advertising agencies, digital firms\n"
            "• BFM           : Broking firms, banks, wealth management\n\n"
            "OJT (On Job Training) in Sem VI:\n"
            "• Mandatory for B.Sc. IT students\n"
            "• 4 credits | Submit OJT report at end of semester\n\n"
            "Contact: the Placement Cell at your college."
        )
    },


    "attendance": {
        "phrases": [
            "minimum attendance", "how much attendance required",
            "short attendance", "attendance requirement",
            "what happens if attendance is low",
        ],
        "keywords": ["attendance", "absent", "bunk", "proxy"],
        "response": (
            "Attendance Policy: All Courses\n\n"
            "• Minimum required : 75% attendance in each subject\n"
            "• Below 75%        : Detained from semester exams\n"
            "• Medical leave    : Submit medical certificate within 3 days\n\n"
            "INTERNAL MARKS IMPACT:\n"
            "• Attendance contributes 5 marks to internal assessment\n"
            "• 85%+ attendance = full 5 marks\n\n"
            "Monthly defaulter lists are displayed on the notice board."
        )
    },

    "internal_marks": {
        "phrases": [
            "internal marks", "internal assessment", "cia marks",
            "internal marks breakdown", "how are internal marks calculated",
            "unit test marks", "marks distribution",
        ],
        "keywords": ["internal", "cia"],
        "response": (
            "Internal Assessment Breakdown: All Courses\n\n"
            "• Attendance              : 5 marks\n"
            "• Assignments / Tests     : 10 marks\n"
            "• Unit Test               : 10 marks\n"
            "Total Internal            : 25 marks per subject\n\n"
            "UNIT TEST SCHEDULE 2026-27:\n"
            "• Term I  : 18–21 Aug 2026\n"
            "• Term II : 28–31 Jan 2027"
        )
    },

    "exam_schedule": {
        "phrases": [
            "exam schedule", "exam dates", "examination dates",
            "when are exams", "semester exam dates", "exam timetable",
            "when is the exam", "exam 2025", "exam 2026",
        ],
        "keywords": ["exam", "examination", "timetable"],
        "response": (
            "Exam Schedule (2026-27)\n\n"
            "TERM I:\n"
            "• Unit Test           : 18–21 Aug 2026\n"
            "• Lectures End        : 30 Sep 2026\n"
            "• Semester Exam       : 15–24 Oct 2026\n"
            "• Result Declaration  : 25 Nov 2026\n\n"
            "TERM II:\n"
            "• Unit Test           : 28–31 Jan 2027\n"
            "• Lectures End        : 07 Mar 2027\n"
            "• Semester Exam       : 21 Mar – 04 Apr 2027\n"
            "• Result Declaration  : 20 Apr 2027\n\n"
            "ATKT:\n"
            "• ATKT Exam (UG & PG) : 24 Feb – 12 Mar 2027\n\n"
            "Hall ticket and college ID card are compulsory. Report to the examination room 30 minutes before the scheduled time.\n\n"
            "Always check the official college notice board for last-minute changes."
        )
    },

    "results_grading": {
        "phrases": [
            "result date", "result declaration", "when will result come",
            "how to check result", "marksheet", "revaluation",
            "passing marks", "atkt rule", "cgpa grading",
            "how results are declared",
        ],
        "keywords": ["result", "pass", "fail", "cgpa", "atkt", "marksheet"],
        "response": (
            "Results & Grading: All Courses\n\n"
            "• Result, Term I     : 25 Nov 2026\n"
            "• Result, Term II    : 20 Apr 2027\n"
            "• Passing Marks      : 40% per subject (internal + external)\n"
            "• ATKT               : Allowed if failing max 2 subjects\n"
            "• ATKT Form Filling  : 10 Dec 2026 – 20 Jan 2027\n"
            "• ATKT Exam          : 24 Feb – 12 Mar 2027\n\n"
            "HOW TO CHECK RESULTS:\n"
            "• University and college websites, and the college notice board\n\n"
            "REVALUATION:\n"
            "Apply within 15 days of result declaration.\n"
            "Fee as prescribed by the university."
        )
    },

    "academic_calendar": {
        "phrases": [
            "academic calendar", "college schedule", "important dates",
            "all dates", "full academic calendar", "college calendar 2025", "college calendar 2026",
        ],
        "keywords": [],
        "response": (
            "Academic Calendar 2026-27\n\n"
            "TERM I (May – Nov 2026):\n"
            "• 01–26 May       : ATKT Form Filling (UG & PG)\n"
            "• 26 May – 15 Jun : First Year Admission\n"
            "• 03 Jun          : Academic Term Starts\n"
            "• 05–22 Jun       : Supplementary / ATKT Exam\n"
            "• 10 Jun          : Certificate Course Lectures Begin\n"
            "• 15 Jun          : PG and First Year Lectures Begin\n"
            "• 15–30 Jun       : Certificate Course Registration (Term I)\n"
            "• 18–21 Aug       : Unit Test (Term I)\n"
            "• 14–18 Sep       : Ganapati Vacation\n"
            "• 28–30 Sep       : Antarang\n"
            "• 30 Sep          : Lectures End\n"
            "• 15–24 Oct       : Semester Exam (Term I)\n"
            "• 02–14 Nov       : Diwali Vacation\n\n"
            "TERM II (Nov 2026 – Jun 2027):\n"
            "• 16 Nov          : Lectures Begin (Term II)\n"
            "• 25 Nov          : Result Declaration (Term I)\n"
            "• 02–10 Dec       : Certificate Course Registration (Term II)\n"
            "• 10 Dec – 20 Jan : ATKT Form Filling\n"
            "• 18–20 Dec       : Chakravyuha\n"
            "• 26 Dec – 01 Jan : Winter Vacation\n"
            "• 28–31 Jan       : Unit Test (Term II)\n"
            "• 06 Feb          : Annual Day\n"
            "• 24 Feb – 12 Mar : ATKT Exam (UG & PG)\n"
            "• 07 Mar          : Lectures End (Term II)\n"
            "• 21 Mar – 04 Apr : Semester Exam (Term II)\n"
            "• 20 Apr          : Result Declaration (Term II)\n"
            "• 02 May – 07 Jun : Summer Vacation"
        )
    },

    "holidays": {
        "phrases": [
            "holiday list", "college holidays", "vacation dates",
            "diwali vacation", "ganapati vacation", "winter vacation",
            "summer vacation", "when is diwali break", "holiday dates",
        ],
        "keywords": ["holiday", "vacation", "break", "ganapati", "diwali"],
        "response": (
            "Official Holidays & Vacations (2026-27)\n\n"
            "• Ganapati Vacation : 14–18 Sep 2026  (5 days)\n"
            "• Diwali Vacation   : 02–14 Nov 2026  (13 days)\n"
            "• Winter Vacation   : 26 Dec 2026 – 01 Jan 2027  (7 days)\n"
            "• Summer Vacation   : 02 May – 07 Jun 2027  (37 days)\n\n"
            "Additional public holidays as per Government of Maharashtra.\n"
            "Check the college notice board for exact holiday declarations."
        )
    },

    # ─── FEES ─────────────────────────────────────────────────────────────────

    "fees": {
        "phrases": [
            "fee structure", "fees for bscit", "fees for bcom", "fees for bms",
            "fees for baf", "fees for bca", "college fees",
            "how much is the fee", "how to pay fees",
            "fee payment", "scholarship", "tuition fee", "bsc it fees", "bca fees", "fees for bba", "fees for bbi",
            "fees for bfm", "fees for bmm", "fees for data science", "fees for ai", "fees 2026",
        ],
        "keywords": ["fee", "fees", "tuition", "scholarship", "challan", "payment"],
        "response": all_fees(),
    },

    # ─── FACILITIES ──────────────────────────────────────────────────────────

    "facilities": {
        "phrases": [
            "college facilities", "labs in college", "library facilities",
            "canteen", "sports", "gym", "wifi campus",
            "computer lab", "auditorium", "seminar hall",
            "what facilities does the college have",
        ],
        "keywords": ["facilities", "lab", "canteen", "sports", "wifi", "hostel"],
        "response": (
            "Facilities\n\n"
            "ACADEMIC:\n"
            "• Computer labs (IT and BCA departments)\n"
            "• Central Library with e-resources & online journals\n"
            "• Seminar Halls & Auditorium\n"
            "• Language Lab\n\n"
            "CAMPUS LIFE:\n"
            "• Wi-Fi enabled campus\n"
            "• Student Canteen\n"
            "• Sports facilities (indoor & outdoor)\n"
            "• Student Activity Room\n\n"
            "SUPPORT SERVICES:\n"
            "• Training & Placement Cell\n"
            "• CCTV surveillance for safety\n"
            "• Grievance Redressal Cell\n"
            "• Anti-ragging Committee\n"
            "• Student Counselling Cell\n\n"
            "Note: Hostel facility is NOT available on campus."
        )
    },

    "library": {
        "phrases": [
            "library timings", "library hours", "library information",
            "borrow books", "library card", "library fine",
            "how to use library", "library resources",
        ],
        "keywords": ["library", "book", "borrow", "journals", "opac"],
        "response": (
            "Library\n\n"
            "• Timings         : 9:00 AM – 6:00 PM  (Monday to Saturday)\n"
            "• Books allowed   : 2 books at a time\n"
            "• Loan period     : 7 days per book\n"
            "• Late return fine: Rs 2 per day\n"
            "• Reference books : Available for reading inside library only\n"
            "• E-resources     : Online journals & e-books available\n"
            "• OPAC catalogue  : Search books online on college website\n\n"
            "Bring your college ID card to borrow books."
        )
    },

    # ─── PLACEMENT ───────────────────────────────────────────────────────────

    "placement": {
        "phrases": [
            "placement cell", "campus placement", "job placement",
            "companies visiting", "placement record", "internship",
            "job opportunities", "placement in the college",
            "how is placement at the college",
        ],
        "keywords": ["placement", "job", "recruit", "campus", "internship"],
        "response": (
            "Training & Placement\n\n"
            "• Training & Placement Cell on campus\n"
            "• Campus recruitment drives organized every year\n\n"
            "SECTORS THAT RECRUIT:\n"
            "• IT & Software companies  (for B.Sc. IT, BCA)\n"
            "• Banking & Finance firms  (for BAF, BBI, BFM, B.Com)\n"
            "• Management companies     (for BMS, BBA)\n"
            "• Media & Advertising      (for BMM)\n\n"
            "TRAINING PROVIDED:\n"
            "• Aptitude & reasoning workshops\n"
            "• Group discussion & interview preparation\n"
            "• Resume writing & LinkedIn profile building\n"
            "• Soft skills & communication training\n\n"
            "For placement queries contact the placement office directly."
        )
    },

    # ─── PROJECT & OJT ───────────────────────────────────────────────────────

    "project_ojt": {
        "phrases": [
            "project guidelines", "field project", "project submission",
            "project marks", "ojt", "on job training",
            "project details", "how to submit project",
            "project evaluation", "project for bscit",
        ],
        "keywords": ["project", "ojt"],
        "response": (
            "Project & OJT Guidelines: B.Sc. IT\n\n"
            "SEMESTER V: Field Project:\n"
            "• Type          : CEP / Field Project\n"
            "• Credits       : 2\n"
            "• Group size    : 2–3 students\n"
            "• Synopsis      : Submit by Week 4 of Sem V\n"
            "• Mid-review    : Week 10 of Sem V\n"
            "• Final viva    : End of Semester V\n"
            "• Marks         : 100  (50 internal + 50 external)\n\n"
            "SEMESTER VI: On Job Training (OJT):\n"
            "• Type          : Industry internship or live in-house project\n"
            "• Credits       : 4\n"
            "• Submission    : OJT report + presentation\n"
            "• Marks         : As per college evaluation rubrics\n\n"
            "Both projects require a faculty guide to be assigned."
        )
    },

    # ─── CONTACT ─────────────────────────────────────────────────────────────

    "contact": {
        "phrases": [
            "college contact", "college phone number", "college email",
            "college address", "how to contact the college",
            "principal contact", "office contact",
        ],
        "keywords": ["contact", "phone", "email", "address", "principal"],
        "response": (
            "Contact\n\n"
            "Contact details are not listed here. Please ask the college office directly.\n\n"
            "Office hours: Monday to Saturday, 9:00 AM – 5:00 PM"
        )
    },

    # ─── CONVERSATION ────────────────────────────────────────────────────────

    "greet": {
        "phrases": ["hello", "hi", "hey", "good morning", "good afternoon",
                    "good evening", "hii", "helo", "hai"],
        "keywords": [],
        "response": (
            "Hi, I'm AcadBot, an information assistant for your college.\n\n"
            "I can help you with information about:\n"
            "• All Courses  : B.Sc. IT, BCA, B.Com, BAF, BBI, BFM, BMS, BBA, BMM, M.Com\n"
            "• Admissions   : Process, eligibility, important dates\n"
            "• Academics    : Subjects, exams, attendance, results\n"
            "• Campus       : Library, facilities, placement, fees\n\n"
            "What would you like to know?"
        )
    },

    "thanks": {
        "phrases": ["thank you", "thanks", "thank u", "thx", "ty", "helpful", "great"],
        "keywords": ["thank", "helpful", "awesome"],
        "response": "You're welcome."
    },

    # ─── BCA OVERVIEW ────────────────────────────────────────────────────────

    "bca": {
        "phrases": [
            "bca course", "bachelor of computer applications",
            "about bca", "bca details", "bca eligibility",
            "bca subjects", "bca syllabus", "bca duration",
            "what is bca", "computer applications course",
        ],
        "keywords": ["bca"],
        "response": (
            "BCA: Bachelor of Computer Applications\n\n"
            "Duration   : 4 years (8 semesters, Honours)\n"
            "Eligibility: HSC with Mathematics and Statistics; min 50% (open) or 45% (reserved)\n"
            "\n"
            "FOCUS AREAS:\n"
            "• Programming (C, C++, Java, Python)\n"
            "• Data Structures & Algorithms\n"
            "• Database Management Systems (DBMS)\n"
            "• Computer Networks & Cyber Security\n"
            "• Web Development (HTML, CSS, PHP, JS)\n"
            "• Software Engineering\n"
            "• Mobile Application Development\n"
            "• Emerging Tech (AI, Cloud, Data Science)\n\n"
            "CAREER OPTIONS:\n"
            "• Software Developer / Web Developer\n"
            "• Database Administrator\n"
            "• Network / System Administrator\n"
            "• IT Support Specialist\n"
            "• Higher studies: MCA, M.Sc. IT, MBA Tech\n\n"
            "Ask for a specific semester, for example 'BCA Sem 3 subjects'."
        )
    },

    # ─── FIGMA & REMAINING BSCIT SUBJECTS ─────────────────────────────────────

    "figma": {
        "phrases": [
            "figma", "25ubit508", "tell me about figma",
            "ui ux subject", "design subject", "figma subject",
        ],
        "keywords": ["figma", "ui", "ux", "design"],
        "response": (
            "Figma\n\n"
            "Type: Vocational / Skill Enhancement | Semester V\n\n"
            "Topics:\n"
            "• UI/UX design fundamentals\n"
            "• Wireframing and prototyping\n"
            "• Component libraries and design systems\n"
            "• Auto-layout and responsive design\n"
            "• Team collaboration and handoff\n\n"
            "Practicals: Design a mobile app wireframe, build an interactive prototype"
        )
    },

    "functional_reactive": {
        "phrases": [
            "functional programming", "reactive programming", "25ubit506",
            "tell me about functional programming",
            "functional reactive programming",
        ],
        "keywords": ["rxjs", "functional"],
        "response": (
            "Functional & Reactive Programming\n\n"
            "Type: Elective | Semester V\n\n"
            "Units:\n"
            "1. Fundamentals of FP: pure functions, immutability, recursion\n"
            "2. FP in JavaScript/Kotlin: map, filter, reduce, closures\n"
            "3. Advanced FP: monads, functors, lazy evaluation, Redux\n"
            "4. Reactive Programming: RxJS/RxJava, Observables\n"
            "5. Reactive Systems: Spring WebFlux, real-time dashboards\n\n"
            "Practicals: RxJS Observables, real-time search, Spring WebFlux"
        )
    },

    "advanced_database": {
        "phrases": [
            "advanced database", "25ubit507", "tell me about advanced database",
            "database programming subject",
        ],
        "keywords": ["nosql"],
        "response": (
            "Advanced Database Programming\n\n"
            "Type: Elective | Semester V\n\n"
            "Topics:\n"
            "• Advanced SQL: stored procedures, triggers, indexing\n"
            "• NoSQL with MongoDB: CRUD, aggregation, indexing\n"
            "• Database transactions and concurrency\n"
            "• Query optimization techniques\n"
            "• Modern database design patterns\n\n"
            "Practicals: MySQL stored procedures, MongoDB operations, query tuning"
        )
    },

    "bye": {
        "phrases": ["bye", "goodbye", "see you", "cya", "later", "good bye"],
        "keywords": ["bye", "quit", "exit"],
        "response": "Goodbye."
    },

}  # ── END OF KNOWLEDGE_BASE ─────────────────────────────────────────────────

# Semester-wise syllabus for every programme is generated from curriculum_data.py
install_curriculum(KNOWLEDGE_BASE)
KNOWLEDGE_BASE["academic_calendar"]["response"] = calendar_answer()   # built from calendar_data.py


# =============================================================================
#  SECTION 2 — SYNONYM MAP
#  Maps informal / alternate words → canonical words used in phrases/keywords
#  To ADD synonyms: just add more key:value pairs below
# =============================================================================

SYNONYMS = {
    "ds": "data science",
    # ── General academic terms ────────────────────────────────────────────────
    "sem":              "semester",
    "course":           "subjects",
    "courses":          "subjects",
    "subject":          "subjects",
    "paper":            "subjects",
    "papers":           "subjects",
    "test":             "exam",
    "tests":            "exam",
    "exams":            "exam",
    "timetable":        "exam schedule",
    "marks":            "internal marks",
    "score":            "internal marks",
    "grades":           "internal marks",
    "grade":            "internal marks",
    "cia":              "internal marks",
    "holiday":          "holiday dates",
    "holidays":         "holiday dates",
    "break":            "vacation",
    "fee":              "fees",
    "tuition":          "fees",
    "payment":          "fees",
    "books":            "library",
    "borrow":           "library",
    "job":              "placement",
    "training":         "ojt",
    "result":           "result date",
    "results":          "result date",
    "marksheet":        "result date",
    "cgpa":             "result date",
    "gpa":              "result date",
    "backlog":          "atkt",
    "kt":               "atkt",
    "recheck":          "revaluation",
    "rechecking":       "revaluation",

    # ── Greeting variations ───────────────────────────────────────────────────
    "wassup":           "hello",
    "sup":              "hello",
    "yo":               "hello",
    "hiya":             "hello",

    # ── B.Sc. IT subject shortcuts ────────────────────────────────────────────
    "netsec":           "network security",
    "cyber":            "network security",
    "react":            "mern stack",
    "node":             "mern stack",
    "nodejs":           "mern stack",
    "iot":              "internet of things",
    "arduino":          "internet of things",
    "raspberry":        "internet of things",
    "blockchain":       "blockchain",
    "crypto":           "blockchain",
    "web3":             "blockchain",
    "java":             "advanced java",
    "android":          "mobile app development",
    "flutter":          "mobile app development",
    "agile":            "software engineering",
    "scrum":            "software engineering",
    "devops":           "software engineering",
    "sdlc":             "software engineering",
    "selenium":         "software testing",
    "junit":            "software testing",
    "spring":           "spring boot",
    "pygame":           "game programming",
    "rxjs":             "functional programming",
    "nosql":            "advanced database",
    "mongodb":          "advanced database",

    # ── Course name shortcuts ─────────────────────────────────────────────────
    "bscit":            "bsc it",
    "b.sc it":          "bsc it",
    "commerce":         "b.com",
    "bcom":             "b.com",
    "management":       "bms",
    "it course":        "bsc it",
    "accountancy":      "baf",
    "banking":          "bbi",
    "insurance":        "bbi",
    "stock market":     "bfm",
    "financial market": "bfm",
    "mass media":       "bmm",
    "journalism":       "bmm",
    "advertising":      "bmm",
    "tourism":          "batm",
    "travel":           "batm",
    "postgraduate":     "mcom",
    "pg":               "mcom",
    "masters":          "mcom",

    # ── Question type shortcuts ───────────────────────────────────────────────
    "scope":            "career options",
    "future":           "career options",
    "after degree":     "career options",
    "admit":            "hall ticket",
    "admit card":       "hall ticket",
    "scholarship":      "scholarship",
    "freeship":         "scholarship",
    "concession":       "scholarship",
    "complaint":        "grievance",
    "harassment":       "grievance",
    "ragging":          "college rules",
    "hostel":           "transport hostel",
    "accommodation":    "transport hostel",
    "canteen":          "canteen",
    "food":             "canteen",
    "sports":           "sports activities",
    "nss":              "sports activities",
    "ncc":              "sports activities",
    "festival":         "sports activities",
    "fest":             "sports activities",
    "naac":             "naac",
    "iqac":             "naac",
    "autonomous":       "naac",
}


# =============================================================================
#  SECTION 3 — NLP ENGINE
#  Functions: preprocess → apply_synonyms → get_intent → get_response
#  No changes needed here unless you want to tune scoring weights
# =============================================================================

def preprocess(text: str) -> str:
    """Lowercase, strip punctuation, collapse whitespace."""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s]", " ", text)
    return re.sub(r"\s+", " ", text)


def apply_synonyms(text: str) -> str:
    """Replace known synonyms with canonical forms."""
    tokens = text.split()
    result = []
    i = 0
    while i < len(tokens):
        # Try 2-word synonym first
        if i + 1 < len(tokens):
            pair = tokens[i] + " " + tokens[i + 1]
            if pair in SYNONYMS:
                result.extend(SYNONYMS[pair].split())
                i += 2
                continue
        # Single word synonym
        result.append(SYNONYMS.get(tokens[i], tokens[i]))
        i += 1
    return " ".join(result)


def levenshtein(s1: str, s2: str) -> int:
    """Edit distance between two short strings."""
    if len(s1) > 30 or len(s2) > 30:
        return 999
    m, n = len(s1), len(s2)
    dp = list(range(n + 1))
    for i in range(1, m + 1):
        prev, dp[0] = dp[:], i
        for j in range(1, n + 1):
            dp[j] = (prev[j - 1] if s1[i - 1] == s2[j - 1]
                     else 1 + min(prev[j], dp[j - 1], prev[j - 1]))
    return dp[n]


@lru_cache(maxsize=None)
def normalise(text: str) -> str:
    """Preprocess + synonym-expand a phrase or keyword once; the knowledge base is static."""
    return apply_synonyms(preprocess(text))


def contains_phrase(text: str, phrase: str) -> bool:
    """True if `phrase` appears in `text` as whole words ("semester v" must not match "semester viii")."""
    return f" {phrase} " in f" {text} "


def fuzzy_sim(a: str, b: str) -> float:
    """Return 0–1 similarity. Returns 0 if below 80% threshold."""
    if a == b:
        return 1.0
    sim = 1 - levenshtein(a, b) / max(len(a), len(b), 1)
    return sim if sim >= 0.80 else 0.0


def phrase_in_text(phrase_tokens: list, text_tokens: list) -> float:
    """Fuzzy sequential phrase matching. Returns match ratio 0–1."""
    if not phrase_tokens:
        return 0.0
    matched, t = 0.0, 0
    for pt in phrase_tokens:
        while t < len(text_tokens):
            s = fuzzy_sim(text_tokens[t], pt)
            t += 1
            if s > 0:
                matched += s
                break
    return matched / len(phrase_tokens)


MAX_QUERY_WORDS  = 40     # words of a question used for typo-tolerant matching
MAX_MESSAGE_CHARS = 500   # longest question accepted by /chat


def get_intent(user_input: str) -> str | None:
    """
    Score every intent and return the best match.

    Scoring weights:
      Exact phrase match   → 10 × word_count
      Fuzzy phrase match   →  8 × ratio × word_count   (if ratio ≥ 0.85)
      Exact keyword match  →  2 × word_count
      Fuzzy keyword match  →  1.5 × similarity
    """
    processed  = preprocess(user_input)
    if re.search(r"\b(it|bsc|bca|bms|bcom|syllabus|subjects?|fees?|exams?)\b", processed):
        processed = re.sub(r"\bty\b", "third year", processed)
    expanded   = apply_synonyms(processed)
    text_toks  = expanded.split()[:MAX_QUERY_WORDS]   # long input stays fast

    best_intent = None
    best_score  = 0.0

    for intent, data in KNOWLEDGE_BASE.items():
        score = 0.0

        for phrase in data.get("phrases", []):
            p = normalise(phrase)

            if contains_phrase(expanded, p):           # exact phrase
                score += 10 * len(p.split())
                continue

            pt = p.split()
            if len(pt) >= 2:                           # fuzzy phrase
                ratio = phrase_in_text(pt, text_toks)
                if ratio >= 0.85:
                    score += 8 * ratio * len(pt)

        # Extra wordings that only need exact matching (no typo tolerance): cheap to check
        for phrase in data.get("exact_phrases", []):
            p = normalise(phrase)
            if contains_phrase(expanded, p):
                score += 10 * len(p.split())

        for kw in data.get("keywords", []):
            k = normalise(kw)

            if re.search(r"\b" + re.escape(k) + r"\b", expanded):  # exact kw
                score += 2 * len(k.split())
                continue

            for tok in text_toks:                      # fuzzy keyword
                s = fuzzy_sim(tok, k)
                if 0 < s < 1.0:
                    score += 1.5 * s

        if score > best_score:
            best_score  = score
            best_intent = intent

    return best_intent if best_score > 0 else None


INVALID_RESPONSE = (
    "I don't have an answer for that yet. Please visit the college office for help.\n\n"
    "You can also ask me:\n"
    "• When are the exams?\n"
    "• Admission process\n"
    "• College fees\n"
    "• Sem 6 B.Sc. IT subjects\n"
    "• Library timings\n\n"
    "Or type 'all courses' to see everything the college offers."
)


def get_response(user_input: str) -> tuple:
    """
    Returns (reply_text, intent_name).
    """
    # "TY IT syllabus" names a year, not a semester: show both of that year's semesters
    words = preprocess(user_input)
    years = years_in(user_input)
    if (len(years) == 1 and "sem" not in words and re.search(r"\b(it|bscit)\b", words)
            and re.search(r"\b(syllabus|subjects?)\b", words)):
        first = years[0] * 2 + 1
        both = [KNOWLEDGE_BASE[f"bscit_sem{n}"]["response"] for n in (first, first + 1)]
        return "\n\n".join(both), f"bscit_sem{first}"

    intent = get_intent(user_input)

    # A fee question naming a programme gets that programme's figures, not its course overview
    lowered = user_input.lower()
    if (programmes_in(user_input) and re.search(r"\b(fees?|tuition)\b", lowered)
            and not re.search(r"\b(exam|atkt|revaluation|late|form)\b", lowered)):
        intent = "fees"
    if intent == "fees":
        return fees_answer(user_input), intent

    if intent:
        return KNOWLEDGE_BASE[intent]["response"], intent

    return INVALID_RESPONSE, "invalid"


# =============================================================================
#  SECTION 4 — STORAGE HELPERS
#  Simple JSON file read/write. Easy to swap for a database later.
def kb_stats() -> dict:
    """Counts describing the knowledge base: shown in the UI so copy never goes stale."""
    return {
        "topics":   len(KNOWLEDGE_BASE),
        "phrases":  sum(len(v["phrases"]) + len(v.get("exact_phrases", [])) for v in KNOWLEDGE_BASE.values()),
        "synonyms": len(SYNONYMS),
    }


# Static files are served with versioned URLs (?v=<content hash>), so browsers can cache them for a year
# and still pick up changes immediately.
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 86400


_ASSET_VERSIONS: dict = {}   # filename -> (mtime, content hash)


def asset(filename: str) -> str:
    """URL for a static file, versioned by a hash of its content so browsers never keep a stale copy."""
    path = os.path.join(app.static_folder, filename)
    try:
        mtime = os.path.getmtime(path)
        cached = _ASSET_VERSIONS.get(filename)
        if not cached or cached[0] != mtime:
            with open(path, "rb") as f:
                cached = (mtime, hashlib.md5(f.read()).hexdigest()[:10])
            _ASSET_VERSIONS[filename] = cached
        version = cached[1]
    except OSError:
        version = "0"
    return url_for("static", filename=filename, v=version)


@app.context_processor
def inject_site_context():
    """Variables available in every template."""
    return {"year": clock.now().year, "kb": kb_stats(), "asset": asset}


# ── Response headers and compression ─────────────────────────────────────────────
_API_PREFIXES = ("/api/", "/chat", "/history", "/feedback", "/clear")
_COMPRESSIBLE = {"text/html", "text/css", "text/javascript", "application/javascript",
                 "application/json", "image/svg+xml", "text/plain"}


@app.after_request
def optimise_response(response):
    headers = response.headers
    headers.setdefault("X-Content-Type-Options", "nosniff")
    headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")

    # Caching: API responses are never cached, pages always revalidate,
    # versioned static files are cached for a year.
    if request.path.startswith(_API_PREFIXES):
        headers["Cache-Control"] = "no-store"
    elif request.endpoint == "static" and request.args.get("v"):
        headers["Cache-Control"] = "public, max-age=31536000, immutable"
    elif response.mimetype == "text/html":
        headers["Cache-Control"] = "no-cache"

    # gzip text responses (HTML, CSS, JS, JSON, SVG) when the browser accepts it
    if (response.status_code == 200 and response.mimetype in _COMPRESSIBLE
            and "gzip" in request.headers.get("Accept-Encoding", "")
            and "Content-Encoding" not in headers and request.method != "HEAD"):
        response.direct_passthrough = False
        body = response.get_data()
        if len(body) > 500:
            etag, weak = response.get_etag()
            response.set_data(gzip.compress(body, compresslevel=6))
            headers["Content-Encoding"] = "gzip"
            headers.add("Vary", "Accept-Encoding")
            if etag:
                response.set_etag(etag, weak=True)
    return response


# ── Error pages ──────────────────────────────────────────────────────────────────
_ERROR_TEXT = {
    400: ("Bad request", "The request couldn't be understood. Go back to the home page and try again."),
    415: ("Unsupported request", "This address expects JSON. Go back to the home page and try again."),
    404: ("Page not found", "The page you asked for doesn't exist or has moved. Check the address, or start from the home page."),
    405: ("That action isn't available", "This address doesn't accept that kind of request. Go back to the home page and try again."),
    500: ("Something went wrong", "The server hit a problem while loading this page. Try again in a moment."),
}


def _wants_json() -> bool:
    return (request.path.startswith(_API_PREFIXES) or request.is_json
            or request.accept_mimetypes.best == "application/json")


@app.errorhandler(HTTPException)
def handle_http_error(error):
    code = error.code or 500
    title, message = _ERROR_TEXT.get(code, (error.name, error.description or "Please try again."))
    if _wants_json():
        return jsonify({"error": title}), code
    return render_template("error.html", code=code, title=title, message=message), code


@app.errorhandler(Exception)
def handle_unexpected_error(error):
    if app.debug:
        raise error                      # show the interactive debugger while developing
    app.logger.exception("Unhandled error on %s", request.path)
    title, message = _ERROR_TEXT[500]
    if _wants_json():
        return jsonify({"error": title}), 500
    return render_template("error.html", code=500, title=title, message=message), 500


# ── Files browsers and crawlers request automatically ────────────────────────────
@app.route("/favicon.ico")
def favicon():
    return send_from_directory(app.static_folder, "favicon.ico", max_age=86400)


@app.route("/apple-touch-icon.png")
def apple_touch_icon():
    return send_from_directory(app.static_folder, "apple-touch-icon.png", max_age=86400)


@app.route("/robots.txt")
def robots():
    rules = ["User-agent: *", "Allow: /", "Disallow: /analytics", "Disallow: /api/",
             "Disallow: /chat", "Disallow: /history", "Disallow: /feedback", "Disallow: /clear"]
    return Response("\n".join(rules) + "\n", mimetype="text/plain")


# =============================================================================
#  SECTION 5 — FLASK ROUTES
# =============================================================================

@app.route("/")
def index():
    if "session_id" not in session:
        session["session_id"] = str(uuid.uuid4())
    return render_template("index.html", upcoming=upcoming(clock.now().date()), programme_groups=programme_groups())


@app.route("/analytics")
def analytics_page():
    return render_template("analytics.html", data_url="/api/analytics")


@app.route("/chat", methods=["POST"])
def chat():
    """Receive a user message, return bot reply + update history & stats."""
    data     = request.get_json(silent=True)
    user_msg = data.get("message") if isinstance(data, dict) else None
    if not isinstance(user_msg, str) or not user_msg.strip():
        return jsonify({"error": "Empty message"}), 400
    user_msg = user_msg.strip()[:MAX_MESSAGE_CHARS]

    # Remember the session even if /chat is called before the home page was opened
    sid = session.get("session_id")
    if not sid:
        sid = session["session_id"] = str(uuid.uuid4())
    ts    = clock.now().strftime("%I:%M %p")
    today = clock.now().strftime("%Y-%m-%d")

    reply, intent = get_response(user_msg)
    try:
        storage.add_exchange(sid, user_msg, reply, intent, ts, today)
    except (storage.Error, OSError):  # still answer the student if saving fails
        app.logger.exception("Could not save the conversation")

    return jsonify({"reply": reply, "intent": intent, "time": ts})


@app.route("/history")
def get_history():
    sid = session.get("session_id", "")
    return jsonify({"history": storage.history(sid)})


@app.route("/clear", methods=["POST"])
def clear_history():
    storage.clear(session.get("session_id", ""))
    return jsonify({"status": "cleared"})


@app.route("/feedback", methods=["POST"])
def feedback():
    """Record a helpful / not-helpful vote on an answer."""
    data   = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"error": "Invalid feedback"}), 400
    vote   = data.get("vote")
    intent = data.get("intent", "")
    if vote not in ("up", "down") or not isinstance(intent, str) or intent not in KNOWLEDGE_BASE:
        return jsonify({"error": "Invalid feedback"}), 400

    storage.add_feedback(vote, intent, str(data.get("question", ""))[:300],
                         clock.now().strftime("%Y-%m-%d"))
    return jsonify({"status": "ok"})


@app.errorhandler(storage.Error)
def database_unavailable(error):
    app.logger.error("Database error: %s", error)
    return jsonify({"error": "Saved data is unavailable right now."}), 503


@app.route("/api/analytics")
def api_analytics():
    """Public figures only: no text that anyone typed."""
    return jsonify(analytics_report())


def analytics_report():
    """Analytics as a dict. Contains no text that anyone typed, because the page is public."""
    data = storage.analytics_rows()
    totals = data["totals"]
    total, matched = totals["total"], totals["matched"]
    days = [(clock.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(6, -1, -1)]

    def common(questions, limit):
        return Counter(q.lower().strip() for q in questions if q.strip()).most_common(limit)

    votes = [dict(r) for r in data["votes"]]
    by_topic = sorted((v for v in votes if v["down"]), key=lambda v: (v["down"], -v["up"]), reverse=True)

    report = {
        "unmatched_questions":  common(reversed(data["missed"]), 20),
        "unmatched_recorded":   len(data["missed"]),
        "feedback":             {k: sum(v[k] for v in votes) for k in ("up", "down")},
        "feedback_topics":      by_topic[:10],
        "feedback_recent_down": [dict(r) for r in data["down"]],
        "total_messages": total,
        "matched":        matched,
        "unmatched":      total - matched,
        "accuracy":       round(matched / total * 100, 1) if total else 0,
        "top_intents":    [list(r) for r in data["intents"]],
        "daily":          [{"date": d, "count": data["daily"].get(d, 0)} for d in days],
        "sessions":       totals["users"],
        "unique_users":   totals["users"],
        "most_asked":     common(reversed(data["recent"]), 10),
        "first_use":      totals["first_use"],
        "kb":             kb_stats(),
    }
    for key in ("unmatched_questions", "feedback_recent_down", "most_asked"):
        del report[key]
    return report


# =============================================================================
#  ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    # Debug mode is opt-in: FLASK_DEBUG=1 python app.py
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1", port=5000)
