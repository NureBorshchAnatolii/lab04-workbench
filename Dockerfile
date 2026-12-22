FROM python:3.12-slim

RUN pip install --no-cache-dir uv && useradd --create-home --uid 1000 workbench
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY app ./app
COPY kb ./kb
COPY workbench ./workbench
COPY streamlit_app.py ./
COPY .streamlit ./.streamlit
RUN mkdir -p /data/vault /data/chroma /data/db && chown -R workbench:workbench /app /data

USER workbench
ENV OBSIDIAN_VAULT=/data/vault \
    CHROMA_PATH=/data/chroma \
    WORKBENCH_DB=/data/db/workbench.db \
    PATH="/app/.venv/bin:$PATH"
VOLUME ["/data/vault", "/data/chroma", "/data/db"]
EXPOSE 8501
CMD ["streamlit", "run", "streamlit_app.py", "--server.address", "0.0.0.0", "--server.port", "8501"]
