# Ship Behavior Analytics · 智能船舶行为分析系统

A MySQL-backed dashboard for exploring simulated commercial vessel activity, tracking recent movements, and reviewing alerts. Built with Flask, Vue 3, and Socket.IO as a database systems course project.

```mermaid
flowchart LR
    UI[Vue dashboard] -->|REST requests with JWT| API[Flask API]
    API -->|SQLAlchemy queries| DB[(MySQL 8)]
    DB -->|Spatial indexes and alert triggers| API
    API -->|Socket.IO updates| UI
```

- Query vessel and port records, map recent tracks, and review alerts.
- Create local demo accounts to explore administrator, supervisor, and company access.
- Inspect the schema and generated trajectories in `db/`. The optional Qwen integration requires a DashScope API key.

## Run locally

Use MySQL 8, Python 3.11 or 3.12, and Node.js 20 or later. The SQL scripts are intended for a disposable demo database. The schema recreates tables in `ship_behavior`.

1. Run `mysql --default-character-set=utf8mb4 -u root -p`. At the MySQL prompt, enter `source db/schema.sql` followed by `source db/sample_data.sql`. Create a local MySQL user with access to `ship_behavior` for the app.
2. Copy `.env.example` to `.env` and set `DATABASE_URL` using that local user's credentials, the `mysql+pymysql` dialect, and the `ship_behavior` database. URL-encode special characters in the database password. Optionally set `JWT_SECRET_KEY` to a random value to keep local sessions valid across restarts.
3. Create and activate a Python virtual environment. Run `python -m pip install -r backend/requirements.txt` from the repository root.
4. Run `python -m flask --app backend.app create-demo-user --username demo-admin --role admin`. The command prompts for a password and stores its bcrypt hash in your local database.
5. Run `python -m backend.app`. In another terminal, run `cd frontend`, `npm ci`, and `npm run dev`. Open `http://localhost:5173` and sign in with the account you created.

Repeat the account command with `--role supervisor` or `--role company --company-id 1` to try the other roles. The sample data adds two companies and simulated vessels. It creates zero accounts. This project is a loopback-only course demo using sample data.
