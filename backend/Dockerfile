FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY deploy/init_db.py /app/deploy/init_db.py
COPY seed /app/seed
COPY docs/evidence/rc3-meko-datapacks.json /app/docs/evidence/rc3-meko-datapacks.json

RUN useradd --system --uid 10001 --create-home appuser \
    && chown -R appuser:appuser /app

USER appuser
WORKDIR /app/backend

ENV PYTHONPATH=/app/backend:/app \
    PYTHONUNBUFFERED=1

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
