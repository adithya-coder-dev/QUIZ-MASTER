# Quiz Master — Online Assessment & Examination Management Platform

A comprehensive, production-grade web application connecting students, instructors, and administrators with real-time examination engines, automated evaluation, PDF question extraction, ReportLab scorecards, and Google Gemini AI question generation.

---

## Visual Identity & Design System

- **Color Theme**: **Midnight Blue**
  - Background: `#0a0f1d` (Deep Navy)
  - Surfaces & Cards: `#111827` (Charcoal Slate)
  - Accents: `#3b82f6` (Electric Blue) with `#2563eb` interactive states
  - Text Hierarchy: `#f1f5f9` (Main) & `#94a3b8` (Muted)
  - Semantic Alerts: `#10b981` (Success), `#f59e0b` (Warning), `#ef4444` (Danger)
- **UI Architecture**: Modern SaaS Dashboard with collapsible sidebar navigation, structured metric cards, Lucide icons, responsive tables, and Chart.js analytics.
- **Ergonomics**: Dark/Light mode toggle, animated toast notifications, and client-server synchronized countdown timer.

---

## Key Features & Capabilities

### 1. Student Examination Engine
- **Distraction-Free Interface**: One question presented at a time with instant option selection.
- **Question Navigation Palette**: Visual color-coded matrix tracking answered items, review flags, and unanswered questions.
- **Authoritative Server Timer**: Synchronized countdown calculated from server timestamps, preventing deadline circumvention via browser refreshes.
- **Automated Answer Persistence**: Responses autosave instantly in the background via AJAX fetch.
- **State Recovery**: Restores saved answer states seamlessly across page refreshes or connection interruptions.
- **Official Scorecard & PDF Export**: Instant evaluation displaying correct answers, student choices, marks, percentages, pass/fail status, pedagogical explanations, and downloadable ReportLab PDF scorecards.

### 2. Teacher & Educator Workspace
- **Real Database Dashboard**: Real-time cohort metrics (quizzes created, student attempts, passing rates, submission trends).
- **Comprehensive Quiz Authoring**:
  - Configurable duration, total marks, and passing thresholds.
  - Scheduled availability windows (Start Date & Cut-off Deadline).
  - Configurable negative marking penalties (e.g., 25% deduction for wrong answers).
  - Toggles for answer explanation visibility and immediate scorecard release.
- **Question Types Supported**:
  - Single Correct Answer (MCQ)
  - Multiple Correct Answers (Select All That Apply)
  - True / False statements
- **Question Inventory & Banks**: Author manually, duplicate, delete, reorder, or organize reusable items in Question Banks.
- **Cohort Analytics & CSV Export**: Question-by-question error analysis identifying difficult concepts (<50% pass rate) and one-click CSV result exports.

### 3. Administrator Command Center
- **System Monitoring**: Platform-wide metrics, active user accounts, and database storage telemetry.
- **User Account Administration**: Inspect student and teacher credentials with activation/deactivation controls and guardrails preventing self-deactivation.
- **Platform Quiz Oversight**: Audit and toggle publication of quizzes platform-wide.
- **Immutable Security Audit Log**: Records authentication successes/failures, quiz authoring, status toggles, timestamps, and client IP addresses.
- **Dynamic Application Settings**: Configure site-wide announcement banners, public registration policies, and active Gemini AI model identifiers.

### 4. Real Google Gemini AI Integration
- **Curriculum Question Generator**: Enter topic, subject, difficulty, and item count to synthesize Bloom's taxonomy aligned MCQs with answer keys and pedagogical justifications.
- **PDF Document-to-Quiz Generator**: Upload lecture slides, research papers, or chapter PDFs. PyMuPDF extracts document text and Gemini derives questions grounded strictly in the source material. Detects and reports scanned image PDFs where digital text is absent.
- **AI Concept Explanations**: Generates in-depth pedagogical breakdowns of why a correct answer is right and analyzes common student misconceptions.
- **Interactive Review & Approval**: Educators review, edit, or reject AI-generated questions before approving them directly into a Quiz or Question Bank.
- **Honest Status Reporting**: Never fabricates fake AI data. If `GEMINI_API_KEY` is absent, the system displays an unconfigured status with clear setup instructions.

---

## Technology Stack

| Layer | Technology |
|---|---|
| **Backend** | Python Flask (Application Factory & Blueprints) |
| **Frontend** | Jinja2 Templates, HTML5, CSS3, JavaScript |
| **Database & ORM** | SQLite with Flask-SQLAlchemy |
| **Security & Auth** | Flask Sessions, Werkzeug Password Hashing, Flask-WTF CSRF Protection |
| **Icons & Charts** | Lucide Icons, Chart.js |
| **AI Integration** | Official Google GenAI SDK (`google-genai`) |
| **PDF Processing** | PyMuPDF (`pymupdf`) for text extraction |
| **PDF Generation** | ReportLab for official scorecard certificates |
| **Configuration** | Python Dotenv (`python-dotenv`) |
| **Testing** | Pytest & Flask Test Client |

---

## Project Structure

```
QUIZ-MASTER/
│
├── app/
│   ├── __init__.py               # Application factory, blueprints & context processors
│   ├── auth/                     # Authentication & role management
│   │   ├── __init__.py
│   │   ├── forms.py              # WTForms validators
│   │   └── routes.py             # Login, register, profile & logout
│   ├── student/                  # Student examination portal
│   │   ├── __init__.py
│   │   └── routes.py             # Dashboard, catalog, exam engine, results
│   ├── teacher/                  # Instructor authoring & analytics
│   │   ├── __init__.py
│   │   └── routes.py             # Quiz creator, questions, results, CSV export
│   ├── admin/                    # Administrative oversight
│   │   ├── __init__.py
│   │   └── routes.py             # User accounts, audit logs, global settings
│   ├── ai/                       # Google Gemini AI tools
│   │   ├── __init__.py
│   │   └── routes.py             # Topic generator, PDF to Quiz, explanation studio
│   ├── models/                   # SQLAlchemy database models
│   │   └── __init__.py           # User, Role, Quiz, Question, Attempt, Result, etc.
│   ├── services/                 # Business logic services
│   │   ├── exam_engine.py        # Server timer, autosave, grading & scoring
│   │   ├── gemini_service.py     # Official Google Gemini SDK client
│   │   └── pdf_service.py        # PyMuPDF extraction & ReportLab PDF generator
│   ├── utils/                    # Decorators & audit logging
│   │   └── auth_decorators.py
│   └── templates/                # Modular Jinja2 presentation templates
│       ├── base.html             # Midnight Blue SaaS shell, sidebar, toast system
│       ├── auth/                 # Login, student registration, teacher registration, profile
│       ├── student/              # Dashboard, catalog, take_quiz (exam engine), result, history
│       ├── teacher/              # Dashboard, list_quizzes, create_quiz, edit, questions, results
│       ├── admin/                # Dashboard, users, quizzes, audit_logs, settings
│       ├── ai/                   # Dedicated Gemini AI Studio
│       └── errors/               # 404, 403, 500 error pages
│
├── instance/
│   ├── quizmaster.db             # Persistent SQLite database
│   └── uploads/                  # PDF course material upload storage
│
├── tests/
│   ├── conftest.py               # Pytest fixtures and mock client
│   ├── test_auth.py              # Registration, login, hashing, role boundaries
│   ├── test_quiz_management.py   # Creation, editing, deletion, question authoring
│   ├── test_exam_engine.py       # Autosave, timers, scoring, negative marking
│   ├── test_ai_service.py        # Unconfigured key handling, JSON schema parsing
│   └── test_pdf_service.py       # ReportLab PDF creation, PyMuPDF text extraction
│
├── config.py                     # App configuration & environment parsing
├── requirements.txt              # Production dependency specifications
├── pytest.ini                    # Test runner configuration
├── .env.example                  # Environment template
├── .gitignore                    # Version control exclusions
├── run.py                        # Entrypoint & CLI management commands
└── README.md                     # Documentation
```

---

## Installation & Local Execution

### 1. Clone & Set Up Virtual Environment

```bash
cd /path/to/QUIZ-MASTER
python3 -m venv venv
source venv/bin/activate
```

### 2. Install Dependencies

```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

Edit `.env` to configure your settings:

```env
FLASK_APP=run.py
FLASK_ENV=development
SECRET_KEY=generate-a-secure-random-secret-key
PORT=5000
DATABASE_URL=sqlite:///instance/quizmaster.db

# Optional Google Gemini AI Integration (Required for AI Studio)
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash

# Optional Initial Administrator Provisioning
ADMIN_USERNAME=admin
ADMIN_PASSWORD=AdminSecurePassword2026!
ADMIN_EMAIL=admin@quizmaster.local
```

### 4. Initialize Database & Seed Roles

```bash
python run.py init-db
```

### 5. Provision Administrator Account

You can provision an administrator interactively via the protected management command:

```bash
python run.py create-admin
```

Follow the interactive prompts to define your administrator username, email, full name, and password.

### 6. Run the Application

```bash
python run.py
```

The application will start on `http://127.0.0.1:5000`.

---

## Running Automated Tests

Run the complete test suite using pytest:

```bash
pytest tests/ -v
```

All 14 automated tests covering authentication, access control, examination engine, timer boundaries, scoring, negative marking, PDF extraction, ReportLab PDF scorecards, and AI service error handling will execute.

---

## User Roles & Workflows

1. **Student**: Register via `/auth/register`, browse catalog at `/student/quizzes`, take timed assessments with autosave, review results at `/student/result/<id>`, and download official PDF scorecards.
2. **Educator / Teacher**: Register via `/auth/register-teacher`, author quizzes at `/teacher/quiz/new`, add items manually or generate them with Gemini at `/ai/`, publish quizzes, analyze question difficulties, and export CSV results.
3. **Administrator**: Sign in with provisioned administrator credentials, manage user statuses at `/admin/users`, inspect platform quizzes, review security logs at `/admin/audit-logs`, and adjust settings at `/admin/settings`.

---
admin_login
---
username : admin
fullname : ADMINISTRATOR
mail : adminqm@gmail.com
passkey : admin2026