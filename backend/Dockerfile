FROM python:3.14-slim

RUN apt-get update && apt-get upgrade -y && apt-get clean && rm -rf /var/lib/apt/lists/* && \
    pip install --upgrade "pip>=26.1"

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 3000

CMD ["sh", "-c", "alembic upgrade head && uvicorn app.core.fastapi:app --host 0.0.0.0 --port 3000"]
