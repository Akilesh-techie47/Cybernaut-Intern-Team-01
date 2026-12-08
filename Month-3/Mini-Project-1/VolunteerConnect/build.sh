#!/usr/bin/env bash
set -e

echo "=== Render Build Script ==="

echo "Installing requirements..."
pip install -r requirements.txt

echo "Running collectstatic..."
python manage.py collectstatic --no-input

echo "Running database migrations..."
python manage.py migrate

# Run demo seed only when explicitly enabled (for production safety)
if [ "${RUN_DEMO_SEED:-}" = "true" ]; then
    echo "Running demo data seeding..."
    python manage.py seed_demo
    echo "Demo data seeding complete."
else
    echo "Demo data seeding skipped (set RUN_DEMO_SEED=true to enable)."
fi

echo "=== Build complete ==="