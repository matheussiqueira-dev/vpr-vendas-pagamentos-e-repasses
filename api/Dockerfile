FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv/api
COPY api/requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock
COPY fixtures ../fixtures/
COPY api/ .
# Docker Desktop can mark every file in a Windows build context executable.
RUN find . -type f -name '*.py' -exec chmod 0644 {} +
USER 10001
CMD ["sh","-c","alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --no-access-log --no-proxy-headers"]
