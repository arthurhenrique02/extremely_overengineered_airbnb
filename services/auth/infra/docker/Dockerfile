FROM python:3.13.18-slim-bookworm AS builder

RUN apt-get update && apt-get install --no-install-recommends -y \
    build-essential \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* && apt-get clean

ADD https://astral.sh/uv/0.9.22/install.sh /uv-installer.sh

RUN sh /uv-installer.sh && rm /uv-installer.sh

ENV PATH="/root/.local/bin/:$PATH"

WORKDIR /app

COPY pyproject.toml uv.lock ./

RUN uv sync --no-cache --locked --no-dev

FROM python:3.13.18-slim-bookworm AS runtime

# Not needed at runtime, and the libraries pip bundles carry known CVEs.
RUN pip uninstall --yes pip

WORKDIR /app

# Code lives under /app and PYTHONPATH=/app, so `src...` imports resolve the
# same in the container as in dev (service dir is the project root).
COPY . /app
COPY --from=builder /app/.venv /app/.venv

ENV PATH="/app/.venv/bin/:$PATH"
ENV PYTHONPATH="/app"

RUN groupadd --gid 12094 non_perm_g \
 && useradd --uid 12094 --gid non_perm_g gonfreecs \
 && chown -R gonfreecs:non_perm_g /app

USER gonfreecs
EXPOSE 8000

CMD ["uvicorn", "src.application.app:app", "--host", "0.0.0.0", "--port", "8000"]
