FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Die Scripts werden NICHT ins Image kopiert, der Projektordner wird gemountet:
#   -v "$(pwd):/app:ro" -v "$(pwd)/data:/app/data"
CMD ["python", "/app/script.py"]
