FROM node:20-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY sekeyure/ sekeyure/
COPY demo_app/ demo_app/
COPY --from=web /web/dist frontend/dist
RUN useradd --system app && mkdir /data && chown app /data
# Windows checkouts can turn line endings into CRLF, which breaks shell scripts
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN sed -i 's/\r$//' /usr/local/bin/docker-entrypoint.sh && chmod +x /usr/local/bin/docker-entrypoint.sh
ENV SEKEYURE_DATA_DIR=/data PORT=8000
VOLUME /data
EXPOSE 8000
HEALTHCHECK CMD python -c "import os,urllib.request;urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/api/health')"
ENTRYPOINT ["docker-entrypoint.sh"]
CMD ["sh", "-c", "uvicorn demo_app.app:app --host 0.0.0.0 --port ${PORT}"]