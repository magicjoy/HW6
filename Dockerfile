FROM python:3.13-slim
ARG APP_VERSION=dev
LABEL org.opencontainers.image.source="https://github.com/magicjoy/HW6"
LABEL org.opencontainers.image.revision=$APP_VERSION
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATA_DIR=/data HOST=0.0.0.0 PORT=8000 APP_VERSION=$APP_VERSION
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --gid 10001 meal \
    && useradd --uid 10001 --gid meal --no-create-home meal \
    && mkdir /data && chown meal:meal /data
COPY app ./app
COPY run.py .
USER meal
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=4s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health',timeout=3)"
CMD ["python", "run.py"]
