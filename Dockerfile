FROM node:22-bookworm-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e AS packages
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci --no-fund --no-audit
FROM packages AS web
COPY frontend/ .
RUN npm test && npm run build
FROM python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14 AS dependencies
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/requirements.lock .
RUN --mount=type=secret,id=local_ca \
    if [ -f /run/secrets/local_ca ]; then export PIP_CERT=/run/secrets/local_ca; fi && \
    pip install --no-cache-dir --disable-pip-version-check -r requirements.lock
FROM dependencies AS backend
COPY backend/ .
FROM backend AS production
COPY --from=web /ui/dist ./static
EXPOSE 8000 8443
CMD ["python","-m","uvicorn","app.main:api","--host","0.0.0.0","--port","8000","--workers","1","--no-proxy-headers","--no-access-log"]
