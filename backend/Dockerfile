# syntax=docker/dockerfile:1.6
# Pipeline Copilot backend — built on Chainguard's secure Python base.

FROM cgr.dev/chainguard/python:latest-dev AS builder
WORKDIR /app
ENV PIP_NO_CACHE_DIR=1
COPY requirements.txt .
RUN pip install --user -r requirements.txt

FROM cgr.dev/chainguard/python:latest
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/home/nonroot/.local/bin:$PATH"

COPY --from=builder /root/.local /home/nonroot/.local
COPY . .

EXPOSE 8000
ENTRYPOINT ["python", "-m", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
