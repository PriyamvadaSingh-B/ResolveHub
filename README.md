# ResolveHub — IT Service Desk

A Python web application for employee support requests, admin assignment, priority classification, SLA tracking and diagnostic reporting. The dashboard is backed by a relational database rather than hard-coded metrics. The six initial tickets are synthetic demonstration data.

## Quick start (macOS)

From the extracted ResolveHub directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Visit http://127.0.0.1:8000. Use either local demo account:

| Role | Email | Password |
|---|---|---|
| Admin | admin@example.com | AdminDemo!123 |
| Employee | employee@example.com | EmployeeDemo!123 |

The database is initialized automatically at startup. SQLite is the default and is persisted in `resolvehub.db` (ignored by Git). The application uses a random session secret when none is configured, so sessions expire on restart. Stop with Ctrl+C. Do not expose these demo accounts publicly.

## Demo workflow

1. Sign in as employee. Create a ticket titled `Database outage`, select Software and describe the issue. The keyword rules classify it Critical and set a four-hour SLA.
2. Sign out, sign in as admin, open the new ticket, assign it to IT Administrator, and set the status to In progress. Add a comment and mark it Resolved.
3. Sign in as employee and confirm that the change appears in the activity history. The employee can only see their own tickets. Admins can see all tickets.
4. Use search, priority and status filters on the dashboard. `/api/tickets` and `/api/tickets/{id}` expose authenticated JSON data; `/docs` is the OpenAPI reference. `/health` checks the database connection.

## Architecture

```mermaid
flowchart LR
    B[Browser: HTML and CSS] --> A[FastAPI routes]
    A --> S[Session authentication and CSRF]
    S --> L[Ticket workflow and SLA rules]
    L --> O[SQLAlchemy ORM]
    O --> D[(SQLite or MySQL)]
```

```mermaid
erDiagram
    USERS ||--o{ TICKETS : owns
    USERS o|--o{ TICKETS : assigned_to
    TICKETS ||--o{ ACTIVITY : contains
    USERS ||--o{ ACTIVITY : authors
```

The priority classifier is deterministic keyword matching, not machine learning or Gen AI. SLA targets are 4, 8, 24 and 48 calendar hours for Critical, High, Medium and Low. Open tickets become overdue when their deadline passes; resolved tickets are marked Met or Breached. There is no background notification or email scheduler. Admins can override the priority; due time recalculates from original creation. All times are UTC. The prototype has one seeded employee and one seeded admin; no public signup, email service or password recovery. Search and aggregation are performed in Python over visible tickets; pagination and SQL-side aggregations are future scaling improvements.

## Testing

```bash
python -m pytest -q
```

20 tests passed during package creation using SQLite. Tests cover login, password rejection, CSRF, ticket creation, validation, admin authorization, ticket isolation, updates, comments, search, SLA and priority rules. A GitHub Actions workflow is included; it will run after you push to GitHub. MySQL and Docker deployment are configured but not executed in the package creation environment.

## Optional MySQL configuration

Use a separate database and a least-privilege app account, not root. If you are using the Homebrew server previously started for OrderIQ with `$HOME/orderiq-mysql.sock`, connect via that socket in a separate terminal. This does not alter the OrderIQ database.

```bash
mysql -u root --socket="$HOME/orderiq-mysql.sock"
```

Run the SQL below, replacing the sample password with your own strong unique password (use letters and digits for easy URL handling, or URL-encode special characters in the URL). Do not commit credentials.

```sql
CREATE DATABASE IF NOT EXISTS resolvehub CHARACTER SET utf8mb4;
CREATE USER 'resolvehub_app'@'127.0.0.1' IDENTIFIED BY 'REPLACE_WITH_UNIQUE_PASSWORD';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, INDEX, REFERENCES ON resolvehub.* TO 'resolvehub_app'@'127.0.0.1';
```

Exit MySQL with `exit;`. Stop the local app if running. From the project terminal with the virtual environment active:

```bash
python -m pip install -r requirements-mysql.txt
export DATABASE_URL='mysql+pymysql://resolvehub_app:REPLACE_WITH_UNIQUE_PASSWORD@127.0.0.1:3307/resolvehub?charset=utf8mb4'
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

The app creates tables and demo tickets on the fresh database. No SQLite records are migrated automatically. If login or privileges fail, verify the local MySQL account and TCP port before making changes.

## Cloud deployment (AWS EC2, private demonstration)

See [DEPLOYMENT.md](DEPLOYMENT.md) for a private EC2 demo with a Docker container, persistent database storage and an SSH tunnel. This is a deployment plan, not a claim that the app is hosted yet. The local version is the verified baseline. Do not use the default credentials on an internet-facing service.

## Portfolio notes

Suggested description after you run and understand the implementation: Python-based IT service desk with role-based ticket workflows, rule-based priority classification, SLA tracking, relational data persistence and authenticated JSON APIs; validated with automated tests. Add MySQL and AWS to your project technology list only after you have tested and deployed those configurations yourself. AI-assisted development should be represented honestly; practice explaining and modifying the implementation independently.
