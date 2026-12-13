FROM node:24-alpine AS build
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# Empty base means same-origin; nginx proxies /api to the backend container.
ENV VITE_API_BASE_URL=""
RUN npm run build

FROM nginx:1.28-alpine
COPY infrastructure/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /build/frontend/dist /usr/share/nginx/html
EXPOSE 80
