"""Load sample job postings for local development."""

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from apps.jobs.models import Job

SAMPLE_JOBS = [
    {
        "title": "Senior Python Engineer",
        "description": (
            "Design and ship Django and Django REST Framework services that power our hiring platform. "
            "You will own API design, PostgreSQL schema changes, background jobs with Celery, and "
            "production Docker deployments. We care about clear tests (pytest), readable code, and "
            "working closely with recruiters who use the product every day."
        ),
        "required_skills": ["Python", "Django", "Django REST Framework", "PostgreSQL", "Docker", "pytest"],
        "min_experience": 4,
        "required_education": "Bachelor's in Computer Science or equivalent",
        "location": "Bengaluru, India",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "salary_range": "₹18–28 LPA",
        "status": Job.Status.PUBLISHED,
    },
    {
        "title": "Machine Learning Engineer",
        "description": (
            "Build the resume scoring and ranking models behind TalentPulse. You will train and compare "
            "classical models with scikit-learn, evaluate them honestly, and ship Joblib artifacts that "
            "the application can load. Experience with NLP, sentence embeddings, and feature engineering "
            "is more important than a specific framework."
        ),
        "required_skills": [
            "Python",
            "Machine Learning",
            "Scikit-learn",
            "Natural Language Processing",
            "Pandas",
            "Joblib",
        ],
        "min_experience": 3,
        "required_education": "Bachelor's or Master's in Computer Science, Statistics, or related field",
        "location": "Hyderabad, India",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "salary_range": "₹20–32 LPA",
        "status": Job.Status.PUBLISHED,
    },
    {
        "title": "Frontend Engineer (React)",
        "description": (
            "Own the recruiter and candidate interfaces: job search, application tracking, and the "
            "analytics dashboard. You will work in React and TypeScript, keep the UI accessible, and "
            "integrate REST APIs without inventing a second source of truth on the client."
        ),
        "required_skills": ["JavaScript", "TypeScript", "React", "HTML5", "CSS3", "REST API"],
        "min_experience": 2,
        "required_education": "Bachelor's degree or equivalent practical experience",
        "location": "Remote",
        "employment_type": Job.EmploymentType.REMOTE,
        "salary_range": "₹12–20 LPA",
        "status": Job.Status.PUBLISHED,
    },
    {
        "title": "DevOps Engineer",
        "description": (
            "Keep the ATS reliable as resume volume grows. You will containerize services, wire CI/CD, "
            "manage Linux hosts, and add the monitoring we actually look at. Terraform and Kubernetes "
            "experience is welcome; a calm incident write-up is required."
        ),
        "required_skills": ["Docker", "Kubernetes", "CI/CD", "Linux", "Terraform", "GitHub Actions"],
        "min_experience": 3,
        "required_education": "Bachelor's in Computer Science or equivalent",
        "location": "Pune, India",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "salary_range": "₹16–26 LPA",
        "status": Job.Status.PUBLISHED,
    },
    {
        "title": "Data Analyst",
        "description": (
            "Turn hiring funnel data into decisions. You will write SQL against PostgreSQL, build "
            "repeatable analyses in Python (Pandas) or Power BI, and explain what the numbers mean "
            "to recruiters who are not analysts. Curiosity about where a metric can mislead matters more "
            "than dashboard polish."
        ),
        "required_skills": ["SQL", "Python", "Pandas", "Data Analysis", "Data Visualization", "Power BI"],
        "min_experience": 2,
        "required_education": "Bachelor's in a quantitative field",
        "location": "Chennai, India",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "salary_range": "₹8–14 LPA",
        "status": Job.Status.PUBLISHED,
    },
    {
        "title": "Security Engineer",
        "description": (
            "Review how the ATS stores resumes, sessions, and candidate data. You will threat-model "
            "new features, check authentication and authorization paths, and help the team fix issues "
            "before they ship. Familiarity with OWASP, JWT, and practical vulnerability assessment is expected."
        ),
        "required_skills": ["Cybersecurity", "OWASP", "OAuth", "JWT", "Python", "Vulnerability Assessment"],
        "min_experience": 4,
        "required_education": "Bachelor's in Computer Science or Information Security",
        "location": "Mumbai, India",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "salary_range": "₹18–30 LPA",
        "status": Job.Status.PUBLISHED,
    },
    {
        "title": "QA Automation Engineer",
        "description": (
            "Automate the paths recruiters and candidates actually use: job publish, resume upload, "
            "scoring, and pipeline moves. You will write pytest coverage for the Django app and a smaller "
            "set of browser checks with Playwright. Flaky tests get fixed, not ignored."
        ),
        "required_skills": ["Python", "pytest", "Playwright", "Test Automation", "Django", "Git"],
        "min_experience": 2,
        "required_education": "Bachelor's degree or equivalent practical experience",
        "location": "Remote",
        "employment_type": Job.EmploymentType.CONTRACT,
        "salary_range": "₹10–16 LPA",
        "status": Job.Status.PUBLISHED,
    },
    {
        "title": "NLP Research Intern",
        "description": (
            "A six-month internship on resume parsing and skill extraction. You will experiment with "
            "spaCy and sentence-transformers, compare results against the existing skill taxonomy, and "
            "write up what improved the match score and what did not. Mentorship is part of the role."
        ),
        "required_skills": ["Python", "Natural Language Processing", "spaCy", "Transformers", "Pandas"],
        "min_experience": 0,
        "required_education": "Pursuing a Bachelor's or Master's in Computer Science or related field",
        "location": "Bengaluru, India",
        "employment_type": Job.EmploymentType.INTERNSHIP,
        "salary_range": "₹25,000–40,000 / month",
        "status": Job.Status.PUBLISHED,
    },
    {
        "title": "Product Designer",
        "description": (
            "Shape the hiring pipeline and candidate profile screens. You will work in Figma from research "
            "through a small design system, and sit with engineers while the screens are built. This role "
            "is still a draft while we confirm headcount."
        ),
        "required_skills": ["UI/UX Design", "Figma", "Wireframing", "Prototyping", "Accessibility"],
        "min_experience": 3,
        "required_education": "Bachelor's in Design or equivalent portfolio",
        "location": "Bengaluru, India",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "salary_range": "₹14–22 LPA",
        "status": Job.Status.DRAFT,
    },
]


class Command(BaseCommand):
    help = "Create sample job postings owned by a recruiter account."

    def add_arguments(self, parser):
        parser.add_argument(
            "--username",
            help="Recruiter username to own the jobs. Defaults to the first non-demo recruiter.",
        )

    def handle(self, *args, **options):
        User = get_user_model()
        recruiter = self._resolve_recruiter(User, options.get("username"))

        created = 0
        skipped = 0
        for data in SAMPLE_JOBS:
            _, was_created = Job.objects.get_or_create(
                recruiter=recruiter,
                title=data["title"],
                defaults=data,
            )
            if was_created:
                created += 1
            else:
                skipped += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Sample jobs for {recruiter.username}: {created} created, {skipped} already present."
            )
        )

    def _resolve_recruiter(self, User, username):
        recruiters = User.objects.filter(role=User.Role.RECRUITER)
        if username:
            recruiter = recruiters.filter(username=username).first()
            if recruiter is None:
                raise CommandError(f"No recruiter named {username!r}.")
            return recruiter

        recruiter = recruiters.exclude(username="demo_recruiter").order_by("id").first()
        if recruiter is None:
            recruiter = recruiters.order_by("id").first()
        if recruiter is None:
            raise CommandError("No recruiter account exists. Register a recruiter, then run this command again.")
        return recruiter
