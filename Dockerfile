FROM python:3.11-slim AS build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /build
COPY pyproject.toml README.md ./
COPY app ./app
RUN python -m pip install --no-cache-dir --prefix=/install .

FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN groupadd --system cirrus && useradd --system --gid cirrus --home-dir /app cirrus
WORKDIR /app
COPY --from=build /install /usr/local
COPY app ./app
COPY workloads ./workloads
COPY migrations ./migrations
COPY alembic.ini ./
RUN mkdir -p /app/artifacts && chown -R cirrus:cirrus /app
USER cirrus
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"
CMD ["cirrus", "api", "--host", "0.0.0.0"]

