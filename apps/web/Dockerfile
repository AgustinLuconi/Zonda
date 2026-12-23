# Panel web de Zonda para producción: se compila con Node y lo sirve Caddy, que además saca
# solo el certificado HTTPS y le pasa a la API todo lo que empieza con /api.
FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM caddy:2-alpine
COPY Caddyfile /etc/caddy/Caddyfile
COPY --from=build /app/dist /srv
