# ResolveHub — interview practice

- **What problem does it solve?** Centralizes IT service requests with visibility, assignment, history and service deadlines.
- **How does the architecture work?** Browser sends HTTP requests to FastAPI; routes validate input and session roles, then use SQLAlchemy to read/write relational tables. Templates render HTML from live data.
- **Authentication vs authorization?** Authentication checks password hashes; authorization enforces roles and ticket ownership on each protected endpoint, including JSON APIs.
- **What protects credentials?** PBKDF2-HMAC-SHA256 with per-user random salt, constant-time comparison, signed session cookies, and CSRF tokens for forms. Demo passwords are not appropriate for public hosting.
- **How does priority work?** Deterministic keyword rules; no trained ML model. Admins can override it. Explain false positives and how you would evaluate a better classifier.
- **How does SLA tracking work?** Creation time plus a priority-dependent duration; compare UTC time or resolution time with due date. No automatic messages or background jobs.
- **Why a relational database?** Users, tickets and activity have explicit foreign keys; user emails are unique and selected ticket fields indexed. SQLAlchemy parameterizes queries.
- **What does the API provide?** Authenticated GET endpoints for ticket collections and individual tickets; form POST endpoints handle mutations. Status codes include 401, 403, 404 and 400.
- **How did you test it?** Pytest plus FastAPI TestClient and an isolated temporary SQLite database; test business logic and HTTP access rules. Verify MySQL separately before claiming compatibility.
- **What would you improve?** Pagination, database-side aggregation, notification worker, richer assignment, login rate limiting, HTTPS, backups and operational monitoring.

Practice: change the High SLA target, write a test for the change, trace how ticket creation writes to the database, and demonstrate the difference between employee and admin access. Explain your actual contributions and use of AI assistance accurately.
