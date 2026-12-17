# Jamwah Studios - Django Remote Internship (Final Capstone Guidelines)

Instructor: Jamshed Ali
Program: 4-Week Remote Django Internship (Foundations > Models & CRUD > Auth & DRF APIs > Testing & Deployment)
Main Repository: https://github.com/JAMWAHSTUDIOS/Django-Internship-September-2026

---

## Objective

Build and deploy one advanced, portfolio-ready Django project that demonstrates everything you learned across Weeks 1 to 4.

## Mandatory Technical Requirements

Every final project must include all of the following:

1. User Authentication & Permissions - Signup, login, logout, and role-based access control (e.g., Admin, Staff/Vendor, Regular User).
2. 4+ Related Database Models - Properly structured models using `ForeignKey` / `ManyToManyField` relationships (PostgreSQL in production).
3. Full CRUD Operations - Create, Read, Update, and Delete via Django views/forms and/or API endpoints.
4. REST API with Django REST Framework (DRF) - Serializers, ViewSets/Routers, JWT authentication (`simplejwt`), and Swagger docs (`drf-spectacular`).
5. Security & Environment Variables - Manage `SECRET_KEY`, `DEBUG=False`, `ALLOWED_HOSTS`, `DATABASE_URL` via `.env` using `python-decouple`. Include `.env.example` and never commit `.env`.
6. Automated Testing - At least 5 passing tests using `pytest` (models, views, and API auth returning `401` without a token).
7. Responsive UI - Clean, mobile-friendly interface using Bootstrap 5 (or React/HTML) and WhiteNoise for static files.
8. Live Deployment - Hosted on Render (or equivalent) using Gunicorn + PostgreSQL.
9. Documentation - A clear `README.md` with overview, screenshots, tech stack, setup steps, and the live demo link.

---

## Choose ONE Final Project Idea

| # | Project | Core Models | Key Advanced Features |
|---|---------|-------------|-----------------------|
| 1 | Multi-Vendor E-Commerce Marketplace | User (Customer/Vendor), VendorStore, Category, Product, Order, OrderItem, Review | Vendor dashboard, cart, coupon codes, order pipeline (Pending > Shipped > Delivered), DRF endpoints |
| 2 | Job Portal & Applicant Tracking System (ATS) | Company, JobPost, CandidateProfile, Application, InterviewSlot, SavedJob | Resume PDF upload, status pipeline (Applied > Shortlisted > Interview > Hired/Rejected), filters, recruiter-only JWT API |
| 3 | Learning Management System (LMS) | Course, Module, Lesson, Enrollment, QuizQuestion, LessonProgress | Instructor/Student roles, locked lessons, auto quiz scoring, progress bar, PDF certificate |
| 4 | Telemedicine & Clinic Appointment System | DoctorProfile, Specialization, TimeSlot, Appointment, Prescription, MedicalRecord | Slot availability, double-booking prevention, prescriptions, email notifications, patient history |
| 5 | Real-Estate & Property Rental Platform | Property, PropertyImage, Amenity, Agent, Inquiry, Favorite | Multi-image upload, ORM filters (price, city, beds), map coordinates, agent dashboard, favorites API |
| 6 | Project Management & Kanban Board (Mini Jira/Trello) | Workspace, Project, BoardColumn, Task, Comment, Label | Workspace roles (Owner/Member/Viewer), priorities, due dates, comment threads, activity log, REST API |
| 7 | Finance, Budget & Freelancer Invoice SaaS | Client, Invoice, InvoiceItem, Expense, BudgetCategory | Auto totals/tax, PDF invoices, monthly income vs expense dashboard (Chart.js), overdue tracking |
| 8 | Event Ticketing & QR-Code Check-In Platform | Event, TicketTier, Booking, Attendee, CheckInLog | Ticket inventory limits, unique QR per ticket, check-in API for organizers, event analytics |
| 9 | Community Q&A Forum (Mini StackOverflow) | UserProfile, Tag, Question, Answer, Vote, Report | Upvote/downvote (no duplicates), accepted answer, tag filtering, markdown support, reputation score |

Note: You may propose your own idea, but it must be approved by the instructor and meet all mandatory requirements above.

---

## Step 0: Before You Code - Submit a plan.md

Before writing any code, add a short `plan.md` containing:

- Your chosen project idea
- 5+ planned features
- 4+ database models (with relationships)
- List of main URLs / API endpoints

---

## How to Submit (Step-by-Step Git Commands)

### 1. Fork the repository

Open the link below and click the Fork button (top right):

https://github.com/JAMWAHSTUDIOS/Django-Internship-September-2026

This creates a copy under your own GitHub account.

### 2. Clone YOUR fork to your computer

Replace `YOUR-USERNAME` with your GitHub username:

```bash
git clone https://github.com/YOUR-USERNAME/Django-Internship-September-2026.git
cd Django-Internship-September-2026
```

### 3. Connect the original repo (to get updates later)

```bash
git remote add upstream https://github.com/JAMWAHSTUDIOS/Django-Internship-September-2026.git
git remote -v
```

### 4. Create your own branch

```bash
git checkout -b project/your-name
```

### 5. Create your project folder and work inside it

```bash
mkdir your-name-project
cd your-name-project
python -m venv venv
# Windows:
venv\Scripts\activate
# Mac/Linux:
source venv/bin/activate

pip install django djangorestframework
django-admin startproject config .
```

Your folder should contain: `plan.md`, source code, `requirements.txt`, `.env.example`, tests, screenshots, and your project `README.md`.

```bash
pip freeze > requirements.txt
```

Important: Add a `.gitignore` with `.env`, `venv/`, `__pycache__/`, `db.sqlite3`. Never push secrets.

### 6. Commit often (clear, present-tense messages)

```bash
git add .
git commit -m "Add JWT auth endpoints"
```

### 7. Push your branch to YOUR fork

```bash
git push origin project/your-name
```

### 8. Open a Pull Request (PR)

1. Go to your fork on GitHub.
2. Click "Compare & pull request".
3. Base repository: `JAMWAHSTUDIOS/Django-Internship-September-2026`, branch `main`.
4. Title: `Final Project - Your Name - Project Title`
5. In the description, paste your live deployed URL and a short summary.
6. Click "Create pull request".

### Updating your fork later (if the main repo changes)

```bash
git fetch upstream
git checkout main
git merge upstream/main
git push origin main
```

---

## Submission Checklist

- [ ] plan.md added
- [ ] 4+ models with relationships
- [ ] Auth + roles working
- [ ] CRUD + DRF API + JWT + Swagger docs
- [ ] .env used, .env.example included, secrets not committed
- [ ] 5+ passing pytest tests
- [ ] Responsive UI
- [ ] Deployed live (Render or equivalent)
- [ ] Project README.md with screenshots + live link
- [ ] Pull Request opened with live URL in description

---

Jamwah Studios | Instructor: Jamshed Ali
