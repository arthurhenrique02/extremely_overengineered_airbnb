# web image: build the Vite bundle, serve the static files with nginx. In kind
# the browser reaches it through the edge Gateway (/ -> web); the app calls /api,
# /login, /logout relative, which the gateway routes to the BFF — so no Vite dev
# proxy is involved and the whole app lives on one origin.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.30.9-alpine
# Base images lag behind Alpine's security fixes; CI fails on unpatched ones.
RUN apk upgrade --no-cache
COPY --from=build /app/dist /usr/share/nginx/html
COPY infra/docker/nginx.conf /etc/nginx/conf.d/default.conf
EXPOSE 80
