# Small, boring, and reproducible. The image ships no model and no data:
# everything the demo needs is either written at runtime or provided by the user.
FROM python:3.12-slim

# Keep Python quiet and predictable inside a container.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

# Dependencies first, so that editing the app does not re-resolve them on every build.
COPY pyproject.toml ./
RUN pip install --no-cache-dir .

COPY app ./app

# Never run as root. If the process is ever reachable, it should own as little as possible.
RUN useradd --create-home --uid 10001 evelynn \
    && chown -R evelynn:evelynn /srv
USER evelynn

EXPOSE 8080

# Inside the container we must bind 0.0.0.0, otherwise the port mapping cannot reach it.
# Exposure is restricted on the *host* side, in docker-compose.yml.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
