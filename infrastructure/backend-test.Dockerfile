# Reproducible ephemeral integration-test image. Never used by runtime services.
FROM python:3.12-slim
WORKDIR /workspace/backend
ENV PYTHONPATH=/workspace/backend
COPY backend/requirements.lock backend/requirements-dev.lock ./
RUN pip install --no-cache-dir -r requirements-dev.lock
WORKDIR /workspace
COPY backend/app /workspace/backend/app
COPY backend/alembic.ini /workspace/backend/alembic.ini
COPY backend/migrations /workspace/backend/migrations
COPY pyproject.toml /workspace/pyproject.toml
COPY tests /workspace/tests
COPY tests/fixtures /workspace/tests/fixtures
CMD ["python", "-m", "pytest", "-q"]
