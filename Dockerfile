FROM python:3.12-alpine

WORKDIR /app

RUN addgroup -S swiftgroup && adduser -S swiftuser -G swiftgroup

COPY app/requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY app/ .

ENV APP_PORT=3000
ENV APP_VERSION=1.0.0
ENV MODE=stable

USER swiftuser

EXPOSE 3000

HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
  CMD wget -qO- http://localhost:3000/healthz || exit 1

CMD ["gunicorn", "--bind", "0.0.0.0:3000", "main:app"]
