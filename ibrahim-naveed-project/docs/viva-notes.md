# HireTrack Viva Notes

## Project overview in 60 seconds

HireTrack is a Django job portal and applicant tracking system with three roles: candidate, recruiter, and platform admin. Candidates search and save jobs, keep a private resume library, apply, follow application history, and confirm interviews. Recruiters manage a company and its jobs, review applications, move candidates through a constrained pipeline, and schedule interviews. The same business rules power the HTML site and a JWT-protected REST API. PostgreSQL stores production data and resume bytes; SQLite is convenient for local development. The tests cover models, services, web flows, API access, and repeatable demo seeding.

## Repository map

| Path | Responsibility |
| --- | --- |
| `config/settings.py` | Environment-backed settings, security, middleware, API and static configuration |
| `config/urls.py` | Root web, account, API and admin URL routing |
| `accounts/models.py` | Custom role-aware user model |
| `accounts/forms.py` | Signup, login, profile and password forms |
| `accounts/decorators.py` | Role-based access guard |
| `accounts/views.py` | Authentication, profile and password flows |
| `core/models.py` | Company, jobs, candidate profile, resumes, applications, history, interviews and saved jobs |
| `core/services.py` | Shared domain operations and business rules |
| `core/forms.py` | Job, company, profile, interview and resume forms |
| `core/views.py` | Public, candidate, recruiter and admin pages/actions |
| `core/urls.py` | Web route map |
| `core/management/commands/seed_demo_data.py` | Idempotent fictional demo data and optional environment-configured admin |
| `api/serializers.py` | Validated API input/output representations |
| `api/permissions.py` | Role and object-level API authorization |
| `api/filters.py` | REST query filtering |
| `api/views.py` | JWT endpoints, viewsets and custom actions |
| `api/urls.py` | REST router, schema, Swagger and Redoc |
| `templates/` | Shared and role-specific HTML |
| `static/` | CSS, JavaScript, favicon and hero illustration |
| `tests/` | pytest fixtures and tests grouped by behavior |
| `plan.md` | Project scope, data model, route plan and delivery plan |

## Four important request flows

### 1. Candidate applies to a job

1. The candidate opens an active job page and submits an application with a resume from their library.
2. The web view verifies the role, job status/deadline, resume ownership, and duplicate application rule.
3. `core.services.apply_to_job()` creates the `Application` and its initial history row in a transaction.
4. The candidate sees the application detail page and can follow later status history.

### 2. Recruiter changes application status

1. The recruiter opens an application attached to their own company's job.
2. The view or API retrieves it through a company-scoped queryset; another company's application is not exposed.
3. `core.services.change_application_status()` checks `ALLOWED_TRANSITIONS` and rejects invalid moves.
4. A successful move updates status and writes `ApplicationStatusHistory` together.

### 3. Recruiter or candidate downloads a resume

1. A user requests `/resumes/<id>/download/`.
2. The server checks that the requester owns the resume, is a recruiter with an application using it for their company, or is an admin.
3. Unauthorized or unrelated users receive 404; authorized users receive PDF bytes with inline disposition and `nosniff`.
4. Resume bytes are not returned by ordinary API serializers.

### 4. API recruiter changes application status

1. The client obtains an access token at `POST /api/auth/token/`.
2. It sends `Authorization: Bearer <access-token>` to `POST /api/applications/{id}/change-status/` with the target status.
3. JWT authentication identifies the user; API permissions and company-scoped querysets authorize the object.
4. The action delegates the transition to the shared service and returns a validation response for forbidden moves.

## Key design choices

- **Why a custom User?** Roles are part of identity and authorization. Setting `AUTH_USER_MODEL` before the first migration avoids a disruptive later user-model swap.
- **Why a services layer?** Web views and REST actions must enforce the same application, resume, transition, and interview rules. One service function is easier to review and test than duplicated business logic.
- **Why store resume bytes in PostgreSQL?** The target free web service uses ephemeral disk. Database storage keeps uploaded resumes after a restart or deploy and enables consistent authorization on every download.
- **How do permissions work?** Web decorators gate roles; filtered querysets scope company and candidate records; API permission classes enforce role and object-level rules. Foreign tenant records return 404 to avoid exposing their existence.
- **How does JWT work?** The token endpoint verifies credentials and returns a short-lived access token and longer-lived refresh token. The client sends the access token as a Bearer header; the refresh endpoint issues a new access token.
- **How are tests organized?** `conftest.py` provides plain helper factories and authenticated clients. `test_models.py`, `test_services.py`, `test_views.py`, `test_api.py`, and `test_seed_demo_data.py` cover their corresponding layers. Coverage uses pytest-cov.
- **How is it deployed?** Render builds the project from `ibrahim-naveed-project`, installs requirements, collects static files, migrates and seeds data. Gunicorn serves the WSGI app; PostgreSQL is configured by `DATABASE_URL`, with `/healthz/` as the health check.

## 25 likely viva questions

1. **What problem does HireTrack solve?** It connects public job discovery to a recruiter workflow for reviewing applicants and scheduling interviews.
2. **Who are the user roles?** Candidate, recruiter, and platform administrator.
3. **Why is Django suitable here?** It provides authentication, ORM, forms, CSRF protection, admin, migrations and a mature request framework.
4. **Why did you create a custom user model?** The role and identity fields are central to every authorization decision.
5. **What are the main domain models?** Company, JobPost, CandidateProfile, Resume, Application, ApplicationStatusHistory, InterviewSlot and SavedJob, plus the custom User.
6. **How do you prevent duplicate applications?** A database uniqueness constraint and service/view validation guard the candidate-job pair.
7. **How are status transitions controlled?** The `ALLOWED_TRANSITIONS` map is checked by a shared service before saving.
8. **How is status history preserved?** Each transition writes an `ApplicationStatusHistory` row in the same transaction.
9. **Why use a service layer?** It keeps business rules consistent across web and API entry points.
10. **How do you stop recruiter cross-company access?** Recruiter queries are scoped to the recruiter's company and return 404 for foreign objects.
11. **How are candidates isolated from each other?** Candidate querysets are filtered to the authenticated candidate; API serializers also omit recruiter-only notes.
12. **How are uploaded resumes validated?** Extension, PDF magic bytes and a 2 MB size limit are checked server-side.
13. **Why not use a public FileField URL?** Database bytes persist on ephemeral hosting disks and downloads can enforce owner/company/admin authorization.
14. **Are resume bytes exposed in API JSON?** No. Regular API representations expose metadata, and file access goes through controlled actions.
15. **How is a password stored?** Django stores a salted password hash, not the raw password.
16. **How does JWT authentication work?** Credentials are exchanged for access and refresh tokens; the client sends the access token as a Bearer header.
17. **How do you protect HTML forms?** Django CSRF middleware and template tokens protect state-changing requests.
18. **Why must logout be POST?** Logging out changes session state, so it should not occur through a linkable GET request.
19. **What are the job filters?** Keyword, location, type, work mode, experience, salary, recency and sorting filters with query parameters preserved.
20. **How do you prevent CSV formula injection?** The export sanitizes fields that begin with spreadsheet formula characters before writing CSV.
21. **How do interview rules work?** Slots must be future-dated, have mode-specific details, avoid same-company overlap, and be associated with an eligible application.
22. **How is the demo seed repeatable?** The management command uses stable fixture identifiers and supports `--reset` for removing demo records before reseeding.
23. **What does the test suite cover?** Models, business services, role-based web flows, API auth/permissions/actions, and seed idempotency/reset.
24. **What is the current test result?** The recorded run is 112 passing tests and 86% aggregate coverage across accounts, core and api.
25. **What remains to verify?** The browser viewport review and real screenshots still need a reachable local browser session; never claim those were completed until captured.

## Five-minute demo script

1. Sign in as `demo_candidate` with `Demo@12345`; browse and filter jobs.
2. Open a job, save it, apply using the seeded resume, then show the application timeline.
3. Sign out using the POST logout form; sign in as `demo_recruiter` with the same demo password.
4. Open the recruiter dashboard, inspect applicants and the pipeline, move an eligible application forward, and schedule an interview.
5. Show the resume download authorization context, then open `/api/docs/`, authorize with a JWT, and show a documented API route.
6. Finish with the test output and point to the business rules in `core/services.py`.
