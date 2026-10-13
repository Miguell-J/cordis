FROM python:3.12.12-slim@sha256:f3fa41d74a768c2fce8016b98c191ae8c1bacd8f1152870a3f9f87d350920b7c
WORKDIR /app
ENV UV_LINK_MODE=copy PYTHONDONTWRITEBYTECODE=1 PATH="/app/.venv/bin:$PATH"
RUN pip install --no-cache-dir uv==0.12.13
COPY pyproject.toml uv.lock README.md ./
COPY src/ src/
COPY contracts/ contracts/
RUN uv sync --locked --extra mcp --no-dev --no-editable
RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin capability && chmod -R a+rX /app
USER 10001:10001
