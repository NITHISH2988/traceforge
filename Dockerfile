FROM node:22-bookworm AS dashboard
WORKDIR /dashboard
COPY dashboard/package.json dashboard/package-lock.json* ./
RUN npm install
COPY dashboard/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV TRACEFORGE_DATA_DIR=/data
ENV TRACEFORGE_DASHBOARD_DIR=/app/dashboard/dist
ENV TRACEFORGE_COLLECTOR_HOST=0.0.0.0
ENV TRACEFORGE_CHAOS_HOST=0.0.0.0

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY --from=dashboard /dashboard/dist ./dashboard/dist
RUN pip install --no-cache-dir ".[postgres]"

RUN mkdir -p /data
EXPOSE 8080 8090
CMD ["traceforge", "collector", "--host", "0.0.0.0", "--port", "8080"]
