FROM node:24-alpine AS build
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /srv
COPY web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY web/ .
COPY fixtures/*.csv /fixtures/
RUN npm run lint && npm run typecheck && npm run build

FROM node:24-alpine
WORKDIR /srv
ENV NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0
COPY --from=build /srv/.next/standalone ./
COPY --from=build /srv/.next/static ./.next/static
COPY --from=build /srv/public ./public
USER node
CMD ["node","server.js"]
