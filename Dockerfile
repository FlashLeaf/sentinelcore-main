# SentinelCore Dockerfile
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements
COPY requirements.txt .

# Install Python dependencies
RUN pip install --no-cache-dir -r requirements.txt

# Download spaCy model (optional - can be disabled for faster builds)
# RUN python -m spacy download en_core_web_lg

# Copy application code
COPY backend/ ./backend/
# No .env in the image: keys are passed in at run time (docker run -e or --env-file,
# or docker-compose). The server refuses to start without them.

# Expose port
EXPOSE 8000

# Health check
# urlopen raises on any non-2xx status, so an unhealthy server fails the check.
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=5)"

# Run application
CMD ["python", "-m", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
