FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# script.py wird NICHT ins Image kopiert, sondern beim Start gemountet:
#   -v "$(pwd)/script.py:/app/script.py:ro"
CMD ["python", "/app/script.py"]
