FROM node:24-slim AS build

WORKDIR /app

# Dependências primeiro: a camada só é refeita quando o package-lock.json muda.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
# O build faz a checagem de tipos e gera a pasta dist.
RUN npm run build

# A imagem final leva só o nginx e os arquivos prontos, sem Node nem código-fonte. Roda sem administrador.
FROM nginxinc/nginx-unprivileged:1.30-alpine

# Ao subir, a própria imagem troca estas duas variáveis no modelo e grava a configuração.
# O resolvedor é o DNS do Docker: o site acha a API de novo quando o contêiner dela é recriado.
ENV API_PROXY_TARGET=http://api:8000 \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    NGINX_ENVSUBST_FILTER="^(API_PROXY_TARGET|NGINX_LOCAL_RESOLVERS)$"

COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 5173
