# API image for Railway. The same image runs the weekly refresh job (different start command).
FROM python:3.12-slim

# LightGBM needs the OpenMP runtime.
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
# Editable install keeps PROJECT_ROOT=/app, so model_artifacts/ and alembic.ini resolve.
RUN pip install --no-cache-dir -e ".[train]"
COPY . .

ENV PYTHONUNBUFFERED=1
# Apply migrations, then serve. Railway provides $PORT.
CMD ["sh", "-c", "alembic upgrade head && uvicorn ffproj.api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
