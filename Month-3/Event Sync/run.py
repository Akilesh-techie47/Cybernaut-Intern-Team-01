"""
EventSync – Live Workshop Check-In.

Application entry point for LOCAL DEVELOPMENT only. Starts the Flask
development server using the mode selected by ``EVENTSYNC_ENV``
(defaults to development; debug mode is controlled by the configuration,
never hardcoded here).

For production deployment use the WSGI entry point instead (see wsgi.py
and docs/deployment.md); never run the Flask development server publicly.

Usage (with venv activated):
    Windows PowerShell: .venv\Scripts\Activate.ps1 ; python run.py
    macOS / Linux: source .venv/bin/activate ; python run.py
"""

from app import create_app

# Note: Database tables already created via init script.
# db.create_all() is idempotent but not needed here.

app = create_app()

if __name__ == '__main__':
    app.run(
        host='127.0.0.1',
        port=5000,
        debug=app.config.get('DEBUG', False),
    )
