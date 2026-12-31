# The pipeline: ingestion, gold builds, migrations and publish.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements-pipeline.txt .
# CPU-only PyTorch first: the default Linux wheel pulls in several GB of CUDA
RUN pip install $(grep '^torch==' requirements-pipeline.txt) --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements-pipeline.txt
COPY . .
RUN useradd --create-home app && mkdir /data && chown app /data
USER app
# dbt writes next to its project by default, which this user cannot
ENV NBA_LAKE_ROOT=/data/lake DBT_TARGET_PATH=/tmp/dbt/target DBT_LOG_PATH=/tmp/dbt/logs
ENTRYPOINT ["python", "-m", "pipeline"]
CMD ["--help"]
