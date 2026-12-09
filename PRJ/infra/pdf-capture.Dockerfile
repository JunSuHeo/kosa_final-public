FROM node:22-bookworm-slim AS frontend
WORKDIR /studio
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY frontend/ ./
RUN npm exec -- tsc -b && npm exec -- vite build --config vite.pdf.config.ts

FROM mcr.microsoft.com/playwright:v1.58.2-noble
WORKDIR /opt/ui-check
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund \
 && npx playwright install chromium \
 && apt-get update && apt-get install -y --no-install-recommends fonts-nanum \
 && rm -rf /var/lib/apt/lists/*
COPY --from=frontend /studio/dist /opt/pdf-preview
COPY ui-runtime/pdf-capture.mjs ui-runtime/mes-plan-labels.js /opt/ui-check/
USER pwuser
CMD ["node", "/opt/ui-check/pdf-capture.mjs"]
