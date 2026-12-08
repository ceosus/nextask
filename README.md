# NexTask

A private, local-first personal workspace for the everyday details around you.

## Stack

- Flask with server-rendered Jinja templates
- MongoDB via PyMongo
- Tailwind CSS compiled locally with a small custom stylesheet (no CDN runtime dependency)

## Run locally

1. Use Python 3.11 or newer.
2. Install dependencies: `python -m pip install -r requirements.txt`
3. Install the CSS build dependency: `npm install`
4. Build the CSS and copy deployment assets into `public/static`: `npm run build:css`
5. Keep `SECRET_KEY` and `MONGODB_URI` in the ignored `.env` file.
6. Before the first launch, add `ADMIN_USERNAME` and `ADMIN_PASSWORD` to `.env`. Use a unique username and a strong password of at least 12 characters. They are only used to create the initial account; change the password later in Settings. [`.env.example`](/E:/folder/peanuts/ceosus/nextask/.env.example) shows the required variable names without real credentials.
7. Start the app: `python app.py`
8. Open `http://127.0.0.1:5000`.

The app binds to loopback only. MongoDB connectivity is checked at startup; connection settings retain PyMongo's defaults rather than imposing pool or timeout values for an unmeasured, single-user local workload.

## Deploy to Vercel

Vercel detects the Flask `app` in `app.py` and serves assets from `public/`. Run `npm run build:css` before deploying so `public/static/` contains the current CSS and JavaScript. Configure `SECRET_KEY`, `MONGODB_URI`, `MONGODB_DATABASE`, `ADMIN_USERNAME`, and `ADMIN_PASSWORD` as Vercel environment variables; never deploy `.env`. The current app is designed for local, single-user use; hosting personal financial records publicly requires additional production security review before deployment.

## Features

The finance-first release includes a private login, financial overview, credit and debit transactions, budgets, savings goals, accounts and wallets, calendar events, searchable notes, preferences, account updates, and JSON data export. Tasks, reminders, and work projects are removed. Records are stored in MongoDB; the UI starts empty until you add your own data.

Backups can contain sensitive personal information. Store downloaded exports securely. Keep `.env` out of version control.
