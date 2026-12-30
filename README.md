# Pharmacy First Connect — Demo MVP

## What is included
- Patient portal: `/patient`
- Seven condition-specific information questionnaires.
- Pharmacy portal: `/pharmacy`
- Pharmacy login and referral inbox.
- Shared SQLite database: patient submissions appear in the selected pharmacy inbox.
- Referral detail view with answers, status, appointment fields and pharmacist notes.
- Responsive interface for mobile and desktop.
- CSRF form token and password hashing for the demonstration login.

## Run in Replit
1. Create a new Python Repl.
2. Upload `app.py` and `requirements.txt`.
3. Replit should install packages from `requirements.txt`. If not, run:
   `pip install -r requirements.txt`
4. Run `python app.py`.
5. Open the web preview.
6. Patient portal: `/patient`
7. Pharmacy portal: `/pharmacy`

Demo pharmacy login:
- Username: `demo`
- Password: `DemoPharmacy123!`

Change the password using the `DEMO_PHARMACY_PASSWORD` environment variable before sharing the demo. Set a strong `SECRET_KEY` in Replit Secrets.

## Important limitations — do not use for live patients
This is a demonstration prototype, not a production clinical system.
- Do not enter real patient data.
- The questionnaires are draft information-collection prompts. They are not complete or validated copies of the NHS England Pharmacy First clinical pathways.
- There is no automated clinical eligibility decision, diagnosis, prescribing, validated red-flag triage, NHS login, NHS record access, BaRS, GP Connect, pharmacy PMR integration, SMS/email notification, live appointment availability, or NHS referral integration.
- All referrals are labelled as requiring pharmacist review.
- A demo database and demo credentials are not suitable for production.
- Before live use, commission clinical review of every question and branch against the current NHS England pathway, PGD and service specification; complete clinical safety, data protection, security, accessibility and regulatory assessments; and implement appropriate hosting, access control, monitoring, backup, retention, incident response and contractual arrangements.

## Environment variables
- `SECRET_KEY`: required strong random secret for deployment.
- `DEMO_MODE`: defaults to `1`; controls demo banner.
- `DEMO_PHARMACY_PASSWORD`: initial demo pharmacy password if database is first created.
- `DATABASE_PATH`: optional SQLite file path.
- `PORT`: defaults to 3000.
- `COOKIE_SECURE`: set to `1` only when serving over HTTPS.

## Production architecture
For a production service, use a managed PostgreSQL database, a production WSGI server, HTTPS, managed secrets, MFA, role-based access, per-pharmacy tenancy, rate limiting, audit events, encrypted backups, retention controls, vulnerability management and tested disaster recovery. SQLite and the demo login are included only to make the prototype easy to run.
