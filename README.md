# Campus Notice Board Management System

A Django and SQLite college notice board for LKCTC (Lyallpur Khalsa College Technical Campus, Cantt. Road, Jalandhar). Students register with their college, mobile number and branch, then sign in to browse current notices. Staff administrators use a separate login to create, publish, edit and delete notices.

## Requirements

- Python 3.10 or later
- pip
- A modern browser
- Internet access for the Bootstrap, Bootstrap Icons and font CDNs used by the interface

## Setup on Windows PowerShell

Open PowerShell in the project directory:

```powershell
cd "D:\notice board"
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
Copy-Item .env.example .env
# Edit .env and set ADMIN_SIGNUP_CODE to a private value.
python manage.py runserver
```

If PowerShell prevents virtual-environment activation, either allow it for the current terminal with `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass`, or call `.\venv\Scripts\python.exe` instead of activating it.

Open the site at <http://127.0.0.1:8000/>, create a student account at <http://127.0.0.1:8000/student/register/>, and log in at <http://127.0.0.1:8000/student/login/> using the Gmail address, college code and password. Before students register, add each college and its code through the existing Django admin at <http://127.0.0.1:8000/admin/>. Students must register and log in to view notices. Staff register at <http://127.0.0.1:8000/admin-signup/> with their full name, email, password and configured admin secret code, then sign in at <http://127.0.0.1:8000/admin-login/> using email and password. Admin signup stays disabled until `ADMIN_SIGNUP_CODE` is set in the process environment. Keep the terminal running while using the site.

## Setup on macOS or Linux

```bash
cd "/path/to/notice board"
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
cp .env.example .env
# Edit .env and set ADMIN_SIGNUP_CODE to a private value.
python manage.py runserver
```

Use the same browser URLs listed above while the development server is running.

## Using the application

### Students

- Create an account with a Gmail address, college code, mobile number, branch (CSE, IT, BCA or ECE), semester and password.
- Log in with your Gmail address, college code and password to view current important and latest announcements for your college and branch.
- Open **All notices** to search notice titles/descriptions or filter by category.
- Select a notice to view its full description, category, publication date and expiry date.
- Use its PDF button to download an attachment, when available.
- Draft and expired notices are not included in the student notice board.
- Notice access requires a student account. Students only see published notices assigned to their college, for their selected branch and notices marked for all branches.

### Staff administrators

- Sign in at `/admin-login/` with the email address and password of an active staff account.
- Create an administrator account at `/admin-signup/` using your full name, email address, password and the private code in `ADMIN_SIGNUP_CODE`. Locally, put the value in `.env`; Render reads it from the service's Environment settings. Signup is disabled if the variable is missing. New accounts are staff accounts, not Django superusers.
- The dashboard shows notice totals, published notices, expired notices and important notices.
- Add or edit notices, assign each notice to a college, select the target branch (CSE, IT, BCA, ECE or all branches), set expiry dates, mark important notices, and publish or unpublish them.
- Attachments must be genuine PDF files no larger than 10 MB.
- Delete a notice from the dashboard and confirm the deletion on the next page.
- Log out using the dashboard or navigation-bar logout button.
- If you forget your password, use **Forgot password?** on the student login page. A secure reset link is sent only to the registered Gmail address of an active student account.

Categories are Examination, Results, Events, Holidays, Admissions, Sports, Placement, General, Scholarships and Time Table.

The board also includes an About page and a Contact Us form. Contact submissions are stored for authorized staff; administrators can review them in the dashboard or Django admin.

## Project layout

```text
manage.py
noticeboard/       Django project settings and root URLs
notices/           Notice model, forms, views, validation and tests
notices/templates/ Public and administrator pages
notices/static/    Shared responsive stylesheet
media/notices/     Uploaded PDF attachments (created as needed)
db.sqlite3         Local SQLite database (created by migrations)
```

## Configuration and deployment notes

- Set `DJANGO_SECRET_KEY` to a long, unique secret outside source control for persistent deployments.
- `DJANGO_DEBUG` defaults to `False`; set it to `True` only for local development when needed.
- `ALLOWED_HOSTS` includes `127.0.0.1`, `localhost`, and both the previously configured and current Render service domains. `DJANGO_ALLOWED_HOSTS` adds comma-separated extra host names; it does not replace these defaults. The current Render domain is `digital-notice-board-1-agnd.onrender.com`.
- `CSRF_TRUSTED_ORIGINS` includes `https://digital-notice-board-1-agnd.onrender.com`. Set `DJANGO_CSRF_TRUSTED_ORIGINS` to a comma-separated list of additional origins including the scheme (for example, `https://www.example.com`).
- Set `ADMIN_SIGNUP_CODE` to a strong private value. For local development, copy `.env.example` to `.env` and set the value there; `.env` is ignored by Git. Never put the secret in Python, HTML, JavaScript or `.env.example`.
- On Render, open your web service **Environment** settings, add `ADMIN_SIGNUP_CODE` with your private value, save the changes and redeploy/restart the service. Render supplies the variable to Django at startup; the local `.env` file is not deployed.
- Set `DATABASE_URL` to the PostgreSQL connection URL in production. Locally, if `DATABASE_URL` is unset, Django continues using the existing `db.sqlite3` (or `DATABASE_PATH` if configured). Render deployments require `DATABASE_URL` so they cannot silently fall back to ephemeral SQLite.
- For password recovery in production, configure `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST=smtp.gmail.com`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=true`, `EMAIL_USE_SSL=false`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` (a Gmail app password), and `DEFAULT_FROM_EMAIL`. Keep all credentials in environment variables.
- `MEDIA_ROOT` defaults to the project `media/` directory. Render's application filesystem is ephemeral: attach a persistent disk mounted at `/var/data`, set `MEDIA_ROOT=/var/data/media`, and copy existing files from `media/` to that location. A persistent PostgreSQL database does not preserve uploaded PDFs. For multiple instances or a portable storage backend, use object storage instead.
- Configure HTTPS, backups and persistent private media storage before deployment. `runserver` and the built-in media serving route are for development, not production. Use Render's PostgreSQL internal connection URL in `DATABASE_URL`, run migrations during deployment, and run `python manage.py collectstatic --noinput` as part of the build. Django trusts Render's forwarded HTTPS protocol, redirects HTTP to HTTPS, and uses secure session/CSRF cookies when `RENDER=true`.
- The secret key is generated for local development if `DJANGO_SECRET_KEY` is not set; setting the environment variable makes sessions persistent across server restarts.

### Moving the existing SQLite data to PostgreSQL

The project does not delete or overwrite the local `db.sqlite3`. To copy its Django records to a new PostgreSQL database:

1. With `DATABASE_URL` unset, back up `db.sqlite3`, then export the records from the existing SQLite database:

   ```powershell
   python manage.py dumpdata --natural-foreign --natural-primary --exclude contenttypes --exclude auth.permission --indent 2 -o data.json
   ```

2. Set `DATABASE_URL` to the destination PostgreSQL URL, install dependencies, and initialize the destination schema:

   ```powershell
   python manage.py migrate
   ```

3. Load the exported records into PostgreSQL:

   ```powershell
   python manage.py loaddata data.json
   ```

Keep `data.json` private because it contains account records and password hashes; do not commit it. The dump does not include uploaded files, so copy the existing `media/` contents to the configured persistent media location separately. Preserve the SQLite file as a backup until the PostgreSQL records and media have been checked.

### Creating a clean project ZIP

Run `python export_project.py` from the project directory. It creates `dist/digital_notice_board.zip` without `.git`, virtual environments, generated static files, local SQLite databases, environment files, Python bytecode or cache directories. Source code, migrations, templates, static assets, README, requirements and the existing `media/` files are retained in the archive. The working repository, database and media are not changed.

## Checks and tests

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```
