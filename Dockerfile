FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirement.txt ./
RUN pip install --no-cache-dir -r requirement.txt
COPY app ./app
COPY prompt.txt ./prompt.txt

# One-shot daily scrape + configured AI delta-sync job.
CMD ["python", "-m", "app.main"]
