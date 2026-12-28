# BFF image (Bun). Local kind dev image (bff:dev), built + `kind load`ed by the
# bring-up script. Prod would pin the digest, run as non-root, and sign (Fase 1
# Slice C / Fase 7).
FROM oven/bun:1.4.5-alpine
# Base images lag behind Alpine's security fixes; CI fails on unpatched ones.
RUN apk upgrade --no-cache
WORKDIR /app

# Install deps first for layer caching.
COPY package.json bun.lock ./
RUN bun install --frozen-lockfile --production

COPY tsconfig.json ./
COPY src ./src

EXPOSE 3000
# Bun runs the TypeScript entrypoint directly.
CMD ["bun", "run", "src/index.ts"]
