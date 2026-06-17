FROM node:26-alpine AS builder

WORKDIR /app

COPY package*.json ./


RUN npm install --verbose

COPY . .

RUN npm run build --vebose

FROM nginx:alpine

RUN apk update && apk upgrade --no-cache

COPY --from=builder /app/dist /usr/share/nginx/html

COPY nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
