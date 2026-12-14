from django.core.management.base import BaseCommand
from apps.accounts.models import User
from apps.jobs.models import Job


SAMPLE_JOBS = [
    {
        "title": "Senior Python & Django Engineer",
        "location": "Remote",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "min_experience": 4,
        "required_education": "Bachelor's in Computer Science",
        "salary_range": "$130,000 - $165,000",
        "status": Job.Status.PUBLISHED,
        "required_skills": ["Python", "Django", "Django REST Framework", "PostgreSQL", "Docker", "REST API"],
        "description": (
            "We are seeking a Senior Python & Django Engineer to architect scalable backend services, "
            "design RESTful APIs, optimize PostgreSQL queries, and collaborate with product and ML teams."
        ),
    },
    {
        "title": "Machine Learning & NLP Engineer",
        "location": "New York, NY (Hybrid)",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "min_experience": 3,
        "required_education": "Master's in Computer Science or AI",
        "salary_range": "$145,000 - $185,000",
        "status": Job.Status.PUBLISHED,
        "required_skills": ["Python", "Machine Learning", "Natural Language Processing", "Scikit-learn", "PyTorch", "spaCy"],
        "description": (
            "Join our AI team to build resume parsing, semantic search, and candidate ranking pipelines "
            "using Transformers, spaCy, and Scikit-learn."
        ),
    },
    {
        "title": "Frontend React & TypeScript Developer",
        "location": "San Francisco, CA",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "min_experience": 2,
        "required_education": "Bachelor's Degree",
        "salary_range": "$115,000 - $145,000",
        "status": Job.Status.PUBLISHED,
        "required_skills": ["TypeScript", "JavaScript", "React", "HTML5", "CSS3", "Tailwind CSS"],
        "description": (
            "Build responsive, accessible enterprise SaaS interfaces with React, TypeScript, and modern CSS."
        ),
    },
    {
        "title": "DevOps & Cloud Infrastructure Engineer",
        "location": "Remote",
        "employment_type": Job.EmploymentType.CONTRACT,
        "min_experience": 3,
        "required_education": "Bachelor's Degree",
        "salary_range": "$125,000 - $155,000",
        "status": Job.Status.PUBLISHED,
        "required_skills": ["Docker", "Kubernetes", "AWS", "Terraform", "CI/CD", "Linux"],
        "description": (
            "Manage multi-region cloud infrastructure, CI/CD automation, container orchestration, "
            "and observability stacks."
        ),
    },
    {
        "title": "Data Scientist — People Analytics",
        "location": "Austin, TX (Hybrid)",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "min_experience": 2,
        "required_education": "Bachelor's or Master's in Data Science",
        "salary_range": "$120,000 - $150,000",
        "status": Job.Status.PUBLISHED,
        "required_skills": ["Python", "Pandas", "NumPy", "Scikit-learn", "SQL", "Data Visualization"],
        "description": (
            "Analyze recruitment funnel metrics, build predictive hiring models, and deliver executive dashboards."
        ),
    },
    {
        "title": "QA Automation Engineer",
        "location": "Chicago, IL",
        "employment_type": Job.EmploymentType.FULL_TIME,
        "min_experience": 2,
        "required_education": "Bachelor's Degree",
        "salary_range": "$95,000 - $120,000",
        "status": Job.Status.DRAFT,
        "required_skills": ["Python", "pytest", "Playwright", "Selenium", "CI/CD", "Test Automation"],
        "description": (
            "Design and maintain end-to-end automated test suites for web applications and APIs."
        ),
    },
]


class Command(BaseCommand):
    help = "Seed sample job postings for existing recruiter accounts."

    def handle(self, *args, **options):
        recruiters = list(User.objects.filter(role=User.Role.RECRUITER))
        if not recruiters:
            self.stdout.write(self.style.WARNING("No recruiter users found. Skipping."))
            return

        created_count = 0
        for recruiter in recruiters:
            for item in SAMPLE_JOBS:
                _, created = Job.objects.get_or_create(
                    recruiter=recruiter,
                    title=item["title"],
                    defaults={
                        "location": item["location"],
                        "employment_type": item["employment_type"],
                        "min_experience": item["min_experience"],
                        "required_education": item["required_education"],
                        "salary_range": item["salary_range"],
                        "status": item["status"],
                        "required_skills": item["required_skills"],
                        "description": item["description"],
                    },
                )
                if created:
                    created_count += 1

        self.stdout.write(
            self.style.SUCCESS(f"Seeded {created_count} sample jobs across {len(recruiters)} recruiter(s).")
        )
