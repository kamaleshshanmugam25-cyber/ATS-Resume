# TalentPulse ATS — AI-Powered Applicant Tracking System

An enterprise-grade, AI/ML-powered Applicant Tracking System built with Django, Scikit-learn, spaCy, Sentence Transformers, and Bootstrap 5.

## Features

### Authentication & Portal Switching
- **Role-Based Authentication**: Custom `User` model (`Recruiter` and `Candidate` roles) with registration, login, logout, password reset, profile management, and strict object-level authorization.
- **Instant Role Switcher**: Authenticated users can switch between the Recruiter and Candidate portals from the top navigation bar or sidebar.

### Recruiter Portal
- **Recruiter Analytics Dashboard**: Real-time KPIs and Chart.js visualizations connected directly to database queries.
- **Job Management**: Create, edit, publish, close, delete, search, and filter job postings with normalized required and preferred skills.
- **HR Bulk Resume Upload**: Drag-and-drop up to 100 PDF/DOCX resumes per batch (max 5 MB/file), SHA-256 duplicate detection, independent per-file processing, and live progress polling.
- **Smart Candidate Ranking & 14-Filter Workbench**: ORM-backed filtering (score range, experience, AND/OR skills, education, degree, location, job, status, date range, certifications, availability, interview status, resume uploaded, profile completion), Top 10/20/50/All, sorting, pagination, score recalculation, and CSV export.
- **Candidate Comparison**: Side-by-side comparison of 2–5 candidates for a job, highlighting matched/missing skills, score breakdowns, and print/PDF export.
- **Kanban Hiring Pipeline**: Drag-and-drop board with CSRF-protected AJAX stage updates, internal/shared notes, and activity history.
- **Interview Scheduling**: Schedule, reschedule, cancel, and record interview outcomes with conflict detection, candidate responses, email, and in-app notifications.
- **AI Candidate Insights**: Structured analysis separating extracted resume facts, AI interpretations (strengths, skill gaps, interview focus areas), and unverified fields.

### Candidate Portal
- **Application Tracker & History**: 6-stage visual timeline, shared recruiter feedback, withdraw action, and searchable/filterable application history.
- **Resume Library**: Upload multiple PDF/DOCX resumes, rename, set default, download, delete, and preserve immutable historical application snapshots.
- **Job Recommendations**: Personalized ML-powered job matching excluding closed, expired, hidden, and already-applied jobs.
- **Saved Jobs**: Bookmark positions with duplicate prevention and closed/applied status indicators.
- **Profile Completion**: 10-section weighted completion tracker (100% total) without penalizing optional fields.
- **AI Resume Improvement Assistant**: 10-category quality review with non-fabricated Original vs Suggested improvements and `.docx` export.

### Core AI/ML Engine
- **NLP Resume Parsing (`ml/pipeline/extractor.py`, `entities.py`)**: Extracts text from PDF (`pdfplumber`) and DOCX (`python-docx`) and identifies contact info, skills (`ml/skills_db.json` taxonomy & aliases), education, experience years, certifications, and projects.
- **ML Resume Classification (`ml/pipeline/classifier.py`, `ml/train_classifier.py`)**: Compares Logistic Regression, Linear SVM, Multinomial Naive Bayes, and Random Forest on TF-IDF features and persists the best model with Joblib.
- **Semantic Matching & Explainable ATS Scoring (`ml/pipeline/matcher.py`, `scorer.py`)**: Uses `sentence-transformers/all-MiniLM-L6-v2` cosine similarity, TF-IDF similarity, skill matching, experience alignment, education matching, and completeness (`0.40*Skills + 0.30*Semantic + 0.15*Experience + 0.10*Education + 0.05*Completeness`).

## Technology Stack

- **Backend**: Python 3.13, Django 5, Django REST Framework, Django ORM
- **Database**: SQLite (default development) / PostgreSQL-ready via `DATABASE_URL`
- **Frontend**: HTML5, CSS3, Bootstrap 5, Vanilla JavaScript, Chart.js, Inter typography
- **ML / NLP / Semantic AI**: Scikit-learn, Joblib, spaCy (`PhraseMatcher`), `sentence-transformers/all-MiniLM-L6-v2`, `pdfplumber`, `python-docx`
- **Testing**: `pytest`, `pytest-django`, Django `TestCase`

## Project Structure

```text
ats/
├── manage.py
├── config/                  # Django settings, URLs, WSGI/ASGI
├── apps/
│   ├── accounts/            # Custom User, CandidateProfile, auth, role switcher
│   ├── jobs/                # Job CRUD, SavedJob, HiddenRecommendation
│   ├── applications/        # Applications, CandidateResume, Interview, ranking, Kanban, bulk upload
│   ├── dashboard/           # Recruiter & Candidate dashboards
│   └── notifications/       # In-app notifications & context processor
├── ai/
│   └── services/            # Candidate insights, profile completion, recommendations, resume assistant
├── ml/
│   ├── config.py            # Paths, model names, scoring weights
│   ├── skills_db.json       # 12-category skills taxonomy & aliases
│   ├── train_classifier.py  # ML model training & comparison CLI
│   ├── data/raw/            # Dataset directory (Resume.csv)
│   ├── models/              # Saved Joblib artifacts (best_classifier.joblib, etc.)
│   └── pipeline/            # Extractor, preprocessor, entities, classifier, matcher, scorer, batch processor
├── templates/               # Bootstrap 5 enterprise UI templates
├── static/                  # Custom CSS & JS
├── media/                   # Uploaded resumes (served via authorized views only)
├── tests/                   # Automated test suite
├── requirements.txt
└── .env.example
```

## Setup & Installation

1. **Create and activate a virtual environment**:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. **Install dependencies**:
   ```powershell
   pip install -r requirements.txt
   python -m spacy download en_core_web_sm
   ```

3. **Configure environment variables**:
   ```powershell
   copy .env.example .env
   ```
   Edit `.env` to set `DJANGO_SECRET_KEY` (and `DATABASE_URL` if using PostgreSQL).

4. **Run database migrations**:
   ```powershell
   python manage.py makemigrations
   python manage.py migrate
   ```

5. **Seed sample jobs (optional)**:
   ```powershell
   python manage.py seed_sample_jobs
   ```

6. **Start the development server**:
   ```powershell
   python manage.py runserver
   ```
   Visit `http://127.0.0.1:8000/`.

## Training the ML Resume Classifier

The project includes a CLI training pipeline that loads a labeled resume CSV, preprocesses text in batches via spaCy, builds TF-IDF features (`max_features=5000`, `ngram_range=(1, 2)`), and evaluates four classifiers on an 80/20 stratified split.

### Step 1: Prepare the Dataset
Place your CSV dataset at `ml/data/raw/Resume.csv` (the Kaggle Resume Dataset with `Resume_str` and `Category` columns is already configured at `ml/data/raw/Resume.csv`).

### Step 2: Run the Training Command
```powershell
.\.venv\Scripts\python.exe -m ml.train_classifier
```

To train on a custom CSV path or column names:
```powershell
.\.venv\Scripts\python.exe -m ml.train_classifier --dataset path\to\dataset.csv --text-col Resume_str --category-col Category
```

### Step 3: Generated Artifacts
The script compares **Logistic Regression**, **Linear SVM**, **Multinomial Naive Bayes**, and **Random Forest**, then saves the highest-accuracy model to `ml/models/`:
- `ml/models/best_classifier.joblib`
- `ml/models/tfidf_vectorizer.joblib`
- `ml/models/label_encoder.joblib`
- `ml/models/training_report.json`

`ModelRegistry` automatically loads these artifacts when present. If no trained artifacts exist, `classify_resume()` uses a transparent skill-taxonomy fallback and marks predictions as `fallback_untrained`.

## Running Tests

```powershell
.\.venv\Scripts\python.exe manage.py check
.\.venv\Scripts\python.exe manage.py test
# or with pytest:
.\.venv\Scripts\pytest.exe
```

## Bulk Resume Upload Usage

1. Log in as a **Recruiter** and navigate to **Bulk Resume Upload**.
2. Select the target job posting.
3. Drag and drop up to **100 PDF or DOCX** resumes (max **5 MB** per file).
4. Click **Upload & Analyze Resumes**. Each file is validated independently, checked for SHA-256 duplicates, parsed, scored, and ranked automatically without blocking the rest of the batch.
