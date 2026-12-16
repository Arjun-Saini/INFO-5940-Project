# Images are pinned by digest. To update one, change the tag and the digest together.
FROM ghcr.io/astral-sh/uv:0.13.6@sha256:af22a52f5eafef3d78e551599d405c02df61919d18028f0cea8eda93bc9986d0 AS uv

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build
COPY --from=uv /uv /bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy PYTHONPATH=/app HF_HOME=/opt/models
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache
# Only what the download needs, so that changing other code does not repeat it.
COPY app/__init__.py app/config.py app/embeddings.py app/
# The settings refuse to load without a password. This value is used for this one command.
RUN POSTGRES_PASSWORD=unused-at-build .venv/bin/python -m app.embeddings

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
RUN useradd --uid 10001 --create-home coursepilot
WORKDIR /app
COPY --from=build /opt/models /opt/models
COPY --from=build /app/.venv .venv
COPY .streamlit .streamlit
COPY app app
RUN chmod -R a+rX /app/app /app/.streamlit
# HF_HUB_OFFLINE: the running app makes no internet calls.
ENV PATH=/app/.venv/bin:$PATH PYTHONPATH=/app PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    HF_HOME=/opt/models HF_HUB_OFFLINE=1 STREAMLIT_SERVER_ADDRESS=0.0.0.0
USER coursepilot
EXPOSE 8501
CMD ["python", "-m", "app.startup"]
