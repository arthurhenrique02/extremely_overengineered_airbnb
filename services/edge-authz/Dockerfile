# Static, minimal image for the hot-path translator (ADR-0001: fast + light).
FROM golang:1.24 AS build
WORKDIR /src
COPY go.mod go.sum ./
RUN go mod download
COPY . .
# CGO off -> fully static binary; trimpath for reproducibility.
RUN CGO_ENABLED=0 go build -trimpath -ldflags="-s -w" -o /edge-authz ./cmd/edge-authz

FROM gcr.io/distroless/static-debian12:nonroot
COPY --from=build /edge-authz /edge-authz
EXPOSE 9191
USER nonroot:nonroot
ENTRYPOINT ["/edge-authz"]
