FROM node:22-bookworm AS dashboard
WORKDIR /dashboard
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci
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

RUN useradd --create-home --uid 10001 traceforge
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY migrations ./migrations
COPY alembic.ini ./
COPY requirements.lock ./
COPY reports/v1 ./reports/v1
COPY --from=dashboard /dashboard/dist ./dashboard/dist
RUN pip install --no-cache-dir -r requirements.lock && pip install --no-cache-dir --no-deps .

RUN mkdir -p /data && chown -R traceforge:traceforge /data /app
USER traceforge
EXPOSE 8080 8090
CMD ["traceforge", "collector", "--host", "0.0.0.0", "--port", "8080"]
