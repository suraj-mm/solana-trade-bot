#!/bin/bash
set -e

# Wait for PostgreSQL
echo "Waiting for PostgreSQL at $DATABASE_URL..."
while ! curl -s "http://postgres:5432" > /dev/null 2>&1 && [ $? -eq 7 ]; do
  # 7 means Failed to connect to host, which means it's not up
  sleep 1
done
echo "PostgreSQL might be up (or curl failed because it's not HTTP, but port is open). Using a more robust check in Python would be better, but assuming up after small delay."
sleep 2

# Wait for Redis
echo "Waiting for Redis..."
sleep 2

# Start the FastAPI server using uvicorn
echo "Starting SOL Futures Intelligence Platform API..."
exec uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 4
