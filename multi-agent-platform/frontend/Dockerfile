# Frontend: build the React/Vite bundle with Node, serve it with an unprivileged nginx
# that also reverse-proxies /api to the backend service (the browser never talks to agents).

# ---- build stage ------------------------------------------------------------------------
FROM docker.io/library/node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html vite.config.js ./
COPY public/ ./public/
COPY src/ ./src/
RUN npm run build

# ---- runtime stage ----------------------------------------------------------------------
# nginx-unprivileged runs as uid 101 and listens on 8080 (no root, no privileged port).
FROM docker.io/nginxinc/nginx-unprivileged:1.27-alpine
ENV BACKEND_HOST=backend \
    BACKEND_PORT=8000 \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1
COPY nginx/default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 8080
HEALTHCHECK --interval=10s --timeout=3s --retries=5 CMD wget -q --spider http://127.0.0.1:8080/healthz || exit 1
