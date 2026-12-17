FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ROWKEEPER_DB=/data/rowkeeper.db

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
# Patterns themselves are data and live on the volume. This is one worked
# example, copied in on a fresh install so the app isn't empty on day one.
COPY examples ./examples

# Progress lives on a named volume so it survives redeploys.
#
# Deliberately no `USER` directive: the container runs as root so that the
# freshly created rowkeeper-data volume is writable immediately. Adding a
# non-root user would mean a chown init container (the vikunja-init pattern) for
# an app that stores nothing but row numbers. Revisit if it ever holds more.
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s \
  CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/healthz')"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
