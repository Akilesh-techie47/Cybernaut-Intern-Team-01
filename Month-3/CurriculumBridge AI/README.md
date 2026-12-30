# CurriculumBridge AI

Django application with an authenticated internal Flask matching service.
Run locally with Python 3.12, install requirements-lock.txt in a virtual environment,
and use python manage.py migrate followed by python manage.py runserver.
The matching service requires CB_ML_TOKEN and a matching internal URL.
For Render use this directory as the service root and Dockerfile.render.
Configure secrets privately, a dedicated PostgreSQL schema and verify-full TLS.
Startup checks migrations without applying them. Review migrations and backups
before a separately authorized release. No curriculum source data is bundled.
