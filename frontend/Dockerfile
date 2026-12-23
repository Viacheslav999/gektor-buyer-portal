FROM node:22.22.0-alpine AS build
WORKDIR /app
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ .
RUN npm run build
FROM nginx:1.30.9-alpine-slim
RUN apk upgrade --no-cache
COPY --from=build /app/dist /srv/www
COPY infrastructure/nginx/ /etc/nginx/
USER nginx
EXPOSE 8080 8443
ENTRYPOINT ["nginx","-g","daemon off;"]
