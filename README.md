# Railway Deployment - Payroll API (v2)

## Setup
1) New project on Railway → **Provision PostgreSQL** (plugin).
2) Add this service (connect GitHub repo or drag-drop files).
3) Variables:
   - `SECRET_KEY` = long random string
   - `DATABASE_URL` = injected by Postgres plugin (or paste manually)

## Run
Railway will build and start `gunicorn app:app`.

## Test
GET /api/health
POST /api/login {"username":"admin","password":"admin123"}
Bearer token required for other endpoints:
- GET /api/employees
- POST /api/employees
- POST /api/checks
- GET /api/export?month=YYYY-MM -> CSV
