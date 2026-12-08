FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# script.py und daily.py werden NICHT ins Image kopiert, sondern gemountet:
#   -v "$(pwd)/script.py:/app/script.py:ro" -v "$(pwd)/daily.py:/app/daily.py:ro"
CMD ["python", "/app/script.py"]
