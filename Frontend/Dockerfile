# syntax=docker/dockerfile:1

# ---- Build stage: type-check and bundle the Vite/React app ----
FROM node:24-bookworm-slim AS build

WORKDIR /app

ENV npm_config_update_notifier=false \
    npm_config_fund=false

COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY . .

# Same-origin default: nginx proxies /api/ to the backend container.
# Override at build time for a standalone deployment:
#   docker build --build-arg VITE_API_BASE_URL=http://localhost:8000/api/v1 -t spotter-frontend .
ARG VITE_API_BASE_URL=/api/v1
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}

RUN npm run build

# ---- Runtime stage: nginx serving the static bundle + reverse proxy to Django ----
FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
