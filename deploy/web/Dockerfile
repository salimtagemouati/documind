FROM node:22-alpine AS build
WORKDIR /src
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
# Same-origin, so one image works on any host name.
ENV VITE_API_URL=/api/v1
# Leaves out the public landing page and demo links. The mode shown to users comes from the server.
ENV VITE_PRIVATE_SITE=true
RUN npm run build && npm run check:bundle

FROM nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6
COPY --from=deploy nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /src/dist /usr/share/nginx/html
