FROM node:24-slim AS build

WORKDIR /app

# Dependências primeiro: a camada só é refeita quando o package-lock.json muda.
COPY package.json package-lock.json ./
RUN npm ci

COPY . .
# O build faz a checagem de tipos e gera a pasta dist.
RUN npm run build

# A imagem final leva só o nginx e os arquivos prontos, sem Node nem código-fonte. Roda sem administrador.
# É a imagem oficial: a variante "unprivileged" ficou sem as correções de segurança de novembro de 2026.
FROM nginx:1.30-alpine

# Ao subir, a própria imagem troca estas duas variáveis no modelo e grava a configuração.
# O resolvedor é o DNS do Docker: o site acha a API de novo quando o contêiner dela é recriado.
ENV API_PROXY_TARGET=http://api:8000 \
    NGINX_ENTRYPOINT_LOCAL_RESOLVERS=1 \
    NGINX_ENVSUBST_FILTER="^(API_PROXY_TARGET|NGINX_LOCAL_RESOLVERS)$"

# Atualiza o que foi corrigido depois da imagem base e deixa o usuário comum (101) gravar só o que o nginx precisa.
RUN apk upgrade --no-cache \
    && sed -i -e '/^user /d' -e 's,^pid .*,pid /tmp/nginx.pid;,' /etc/nginx/nginx.conf \
    && chown -R 101:101 /var/cache/nginx /etc/nginx/conf.d
USER 101

COPY nginx.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

EXPOSE 5173
