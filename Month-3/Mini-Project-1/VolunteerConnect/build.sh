#!/usr/bin/env bash
set -e

echo "=== Render Build Script ==="

echo "Installing requirements..."
pip install -r requirements.txt

echo "Running collectstatic..."
python manage.py collectstatic --no-input

echo "Running database migrations..."
python manage.py migrate

echo "=== Build complete ==="