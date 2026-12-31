# HireTrack: Job Portal & Applicant Tracking System (ATS)

Student: Muhammad Ibrahim Naveed
Program: Jamwah Studios 4-Week Remote Django Internship (Final Capstone)
Instructor: Jamshed Ali

## 1. Chosen Project Idea

Project #2: Job Portal & Applicant Tracking System (ATS).

HireTrack lets recruiters post jobs for their company and move applicants through a hiring pipeline: Applied > Shortlisted > Interview > Hired / Rejected. Candidates build a profile, upload a PDF resume, search and save jobs, apply, and track the status of their applications. An admin oversees the platform.

## 2. Planned Features

1. Signup, login and logout with three roles (Admin, Recruiter, Candidate) and role-based access control
2. Recruiter company profile and full CRUD for job posts (draft, open, closed)
3. Job search with filters: keyword, location, job type, work mode, experience level, salary
4. Candidate profile and PDF resume upload
5. Apply to a job with a cover letter (one application per job)
6. Application status pipeline with a history of every change
7. Interview scheduling by recruiters, with candidate confirmation
8. Saved jobs for candidates
9. Recruiter and admin dashboards with charts, and CSV export of applicants
10. REST API with JWT authentication (recruiter-only endpoints for applications) and Swagger docs

## 3. Database Models and Relationships

| Model | Main fields | Relationships |
|---|---|---|
| User (custom) | username, email, role (Admin / Recruiter / Candidate) | Base account for every person |
| Company | name, industry, location, website, is_verified | One-to-one with a recruiter User |
| JobPost | title, description, location, job type, salary range, deadline, status | Foreign key to Company |
| CandidateProfile | headline, summary, skills, experience years | One-to-one with a candidate User |
| Resume | filename, PDF data, uploaded date | Foreign key to CandidateProfile |
| Application | cover letter, status, recruiter notes, applied date | Foreign keys to JobPost, CandidateProfile and Resume; one application per job and candidate |
| ApplicationStatusHistory | from status, to status, changed by, date | Foreign key to Application |
| InterviewSlot | date and time, duration, mode, link or location, confirmed | Foreign key to Application |
| SavedJob | saved date | Foreign keys to CandidateProfile and JobPost (many-to-many between candidates and jobs) |

## 4. Main URLs

Website:

- `/` home, `/jobs/` job search, `/jobs/<slug>/` job detail, `/jobs/<slug>/apply/` apply
- `/accounts/signup/`, `/accounts/login/`, `/accounts/logout/`
- `/candidate/applications/`, `/candidate/resumes/`, `/candidate/saved-jobs/`
- `/recruiter/dashboard/`, `/recruiter/jobs/`, `/recruiter/jobs/<id>/applicants/`, `/recruiter/jobs/<id>/pipeline/`, `/recruiter/applications/<id>/`, `/recruiter/interviews/`
- `/dashboard/admin/` and `/admin/`

REST API (JWT):

- `POST /api/auth/register/`, `POST /api/auth/token/`, `POST /api/auth/token/refresh/`
- `/api/jobs/`, `/api/companies/`, `/api/applications/`, `/api/interviews/`, `/api/saved-jobs/`, `/api/resumes/`
- `POST /api/applications/{id}/change-status/` (recruiter only)
- `/api/schema/` and `/api/docs/` (Swagger UI)

## 5. Tech Stack

Django, Django REST Framework, SimpleJWT, drf-spectacular, PostgreSQL, Bootstrap 5, python-decouple, WhiteNoise, Gunicorn, pytest. Deployment on Render.