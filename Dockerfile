# Small, boring, and reproducible. The image ships no model and no data:
# everything the demo needs is either written at runtime or provided by the user.
FROM python:3.12-slim

# Keep Python quiet and predictable inside a container.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /srv

# The source has to be here before installing: `pip install .` builds the package, so
# copying pyproject.toml alone fails with "package directory 'app' does not exist".
# Splitting this to cache dependencies would mean duplicating the dependency list -
# not worth it for three packages that install in seconds.
COPY pyproject.toml ./
COPY app ./app
RUN pip install --no-cache-dir .

# Never run as root. If the process is ever reachable, it should own as little as possible.
# /srv/data holds the SQLite file and is a mount point: it must belong to the app user,
# otherwise the first write fails with a permission error inside the container.
RUN useradd --create-home --uid 10001 evelynn \
    && mkdir -p /srv/data \
    && chown -R evelynn:evelynn /srv
USER evelynn

EXPOSE 8080

# Inside the container we must bind 0.0.0.0, otherwise the port mapping cannot reach it.
# Exposure is restricted on the *host* side, in docker-compose.yml.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
