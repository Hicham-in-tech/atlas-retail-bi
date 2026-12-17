# Self-contained demo: synthetic data is generated and loaded at first start, then the dashboard serves it.
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir -e .
COPY . .
RUN useradd --create-home app && chown -R app /app
USER app
# Customer names and row identifiers are hidden on a shared server.
# First account: run with -e ATLAS_ADMIN_USER=... -e ATLAS_ADMIN_PASSWORD=... (10 characters or more).
# Keep accounts and imports across restarts: -v atlas-data:/app/data -v atlas-warehouse:/app/warehouse
ENV RETAIL_BI__DASHBOARD__PUBLIC_MODE=true PORT=8501
EXPOSE 8501
HEALTHCHECK CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/_stcore/health')"
CMD ["sh", "-c", "python scripts/bootstrap.py && streamlit run dashboard/app.py --server.address=0.0.0.0 --server.port=$PORT"]
