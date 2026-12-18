FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
RUN apt-get update && apt-get install --no-install-recommends -y poppler-utils \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 sentinel && useradd --uid 10001 --gid 10001 --no-create-home sentinel \
    && install -d -o sentinel -g sentinel -m 0700 /var/lib/caresentinel
COPY requirements-platform.txt ./
RUN pip install --no-cache-dir -r requirements-platform.txt
COPY caresentinel caresentinel
COPY artifacts/readmission_model.joblib artifacts/readmission_model.joblib
COPY reports/research_evaluation.json reports/feature_importance.csv reports/
USER sentinel
ENV CARESENTINEL_DB=/var/lib/caresentinel/platform.db
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "caresentinel.server:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log", "--ws-max-size", "65536"]
