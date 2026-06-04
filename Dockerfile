# ============================================================================
# SOL Futures Intelligence Platform - Backend Dockerfile
# ============================================================================
FROM python:3.11-slim as builder

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
# Create wheels for faster installation
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /app/wheels -r requirements.txt

# ----------------------------------------------------------------------------
FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy wheels from builder and install
COPY --from=builder /app/wheels /wheels
COPY --from=builder /app/requirements.txt .
RUN pip install --no-cache /wheels/*

# Copy the rest of the application
COPY . .

# Expose API port
EXPOSE 8000

# Make entrypoint executable
RUN chmod +x scripts/entrypoint.sh

# Start using the entrypoint script
CMD ["/app/scripts/entrypoint.sh"]
