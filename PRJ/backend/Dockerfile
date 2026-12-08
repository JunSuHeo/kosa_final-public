FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates fonts-nanum \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev
# Graphify needs an older tree-sitter than the app, so it gets its own environment.
COPY backend/graphify-requirements.txt ./
RUN uv venv /opt/graphify \
    && uv pip install --python /opt/graphify/bin/python --no-cache --only-binary :all: --require-hashes -r graphify-requirements.txt
COPY backend/ ./
COPY prompts/ /prompts/
COPY ui-runtime/adapters/ /app/ui-runtime/adapters/
COPY ui-runtime/generic/ /opt/studio-adapters/generic/
ENV PATH="/app/.venv/bin:$PATH"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
