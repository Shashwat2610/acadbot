# AcadBot 🎓

AcadBot is an academic assistant built to make it easier for college students to find information related to their studies and college life. Students can ask questions about courses, syllabus, examinations, attendance, fees, admissions and more, all in one place.

Instead of searching through different pages and documents, AcadBot brings commonly needed academic information together through a simple chat interface.

## Features

- **Academic Chatbot** – Ask questions and get answers about college-related topics.
- **Course Information** – Explore different programmes, eligibility and course details.
- **Semester-wise Syllabus** – Find subjects covered in different semesters.
- **Academic Calendar** – Check upcoming academic events and important dates.
- **Suggested Questions** – Quickly explore common student queries.
- **Analytics Dashboard** – View chatbot usage, popular topics and feedback statistics.
- **Dark & Light Mode** – Switch between themes based on your preference.
- **Responsive Design** – Access the website across desktop, tablet and mobile devices.

## Built With

- Python
- Flask
- HTML5
- CSS3
- JavaScript
- JSON

## Getting Started

Follow these steps to run AcadBot locally.

### 1. Clone the repository

```bash
git clone https://github.com/Shashwat2610/acadbot.git
```

### 2. Open the project folder

```bash
cd acadbot
```

### 3. Install the dependencies

```bash
pip install -r requirements.txt
```

### 4. Run the application

```bash
python app.py
```

### 5. Open in your browser

Visit:

```text
http://localhost:5000
```

## Project Structure

```text
acadbot/
│
├── app.py
├── curriculum.py
├── curriculum_data.py
├── calendar_data.py
├── requirements.txt
├── Procfile
│
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── _chat.html
│   ├── analytics.html
│   ├── error.html
│   └── _footer.html
│
└── static/
    ├── css/
    │   ├── base.css
    │   ├── index.css
    │   ├── chat.css
    │   └── analytics.css
    │
    └── js/
        ├── site.js
        ├── theme.js
        ├── chat.js
        ├── format.js
        ├── index.js
        ├── analytics.js
        └── error.js
```

## How It Works

AcadBot uses a Flask backend with a rule-based knowledge base to understand student questions and return relevant academic information.

The frontend is built using HTML, CSS and JavaScript, with JavaScript handling the chatbot interactions and dynamic content.

No external AI service is required for the chatbot to work.

## Updating Academic Information

Academic information can be updated directly in the project files:

- `curriculum_data.py` – Update programme syllabi and semester subjects.
- `curriculum.py` – Manage programme information and generate syllabus entries.
- `calendar_data.py` – Update academic events and important dates.
- `app.py` – Manage chatbot knowledge-base entries and responses.

## Future Improvements

- Expand the academic knowledge base.
- Improve question matching.
- Add more academic programmes and information.
- Enhance the chatbot experience.

## Author

Developed as an academic project to make college-related information easier for students to access.
