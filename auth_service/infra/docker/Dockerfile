FROM python:3.13.11-slim-bookworm AS builder

RUN apt-get update && apt-get install --no-install-recommends -y \
    build-essential \
    curl \
    ca-certificates \
    && rm -rf /var/lib/apt/lists/* && apt-get clean

ADD https://astral.sh/uv/0.9.22/install.sh /uv-installer.sh

RUN sh /uv-installer.sh && rm /uv-installer.sh

ENV PATH="/root/.local/bin/:$PATH"

WORKDIR /app/auth_service

COPY pyproject.toml uv.lock ./

RUN uv sync --no-cache --locked --no-dev

FROM python:3.13.11-slim-bookworm AS runtime

WORKDIR /app

# Code lives under /app/auth_service and PYTHONPATH=/app, so the absolute
# `auth_service.src...` imports resolve the same in the container as in dev.
COPY . /app/auth_service
COPY --from=builder /app/auth_service/.venv /app/auth_service/.venv

ENV PATH="/app/auth_service/.venv/bin/:$PATH"
ENV PYTHONPATH="/app"

RUN groupadd --gid 12094 non_perm_g \
 && useradd --uid 12094 --gid non_perm_g gonfreecs \
 && chown -R gonfreecs:non_perm_g /app

USER gonfreecs
EXPOSE 8000

CMD ["uvicorn", "auth_service.src.application.app:app", "--host", "0.0.0.0", "--port", "8000"]
