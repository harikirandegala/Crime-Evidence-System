FROM python:3.12-slim

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends gcc libpq-dev && rm -rf /var/lib/apt/lists/*
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY . .

EXPOSE 5000
CMD ["sh", "-c", "alembic upgrade head && gunicorn -w 1 --threads 4 -b 0.0.0.0:${PORT:-5000} --timeout 120 wsgi:app"]
