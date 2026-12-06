FROM node:22-bookworm-slim AS node
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -s /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
 && rm -rf /var/lib/apt/lists/*
ENV PLAYWRIGHT_BROWSERS_PATH=/opt/ui-browsers
WORKDIR /opt/ui-check
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund && npx playwright install --with-deps chromium
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
COPY backend/ ./
COPY ui-runtime/ /opt/studio-adapters/
COPY backend/app/ui_version.py /opt/studio-adapters/ui_version.py
ADD --chmod=0644 --checksum=sha256:194018e6b2b293a7964f037b25c0249ce1418bc9ab3c971060a03aa57861e252 https://raw.githubusercontent.com/google/fonts/b38c5c93af322c45f633e17ac440ec1e6c94d489/ofl/notosanskr/NotoSansKR%5Bwght%5D.ttf /opt/studio-adapters/adapters/mes/NotoSansKR.ttf
ENV PATH="/app/.venv/bin:$PATH" PLAYWRIGHT_BROWSERS_PATH=/opt/ui-browsers
# The browser path is fixed at build and run time; no user's host cache is mounted.
CMD ["python", "/opt/studio-adapters/executor.py"]
