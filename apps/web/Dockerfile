# CoreOps web image. Build context is apps/web.
#   dev  target: server.mjs running next dev with hot reload (used by docker-compose)
#   prod target: server.mjs over the standalone build (e2e stack now, deployment in Phase 7)
# server.mjs strips client-address headers before Next sees a request (docs/plans/phase-3.md).

FROM node:24.22.3-trixie-slim AS base
RUN npm install --global pnpm@12.18.0
WORKDIR /app
ENV NEXT_TELEMETRY_DISABLED=1

FROM base AS deps
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile

FROM deps AS dev
ENV HOSTNAME=0.0.0.0 PORT=3000
COPY . .
EXPOSE 3000
CMD ["node", "server.mjs"]

FROM deps AS builder
COPY . .
RUN pnpm build

FROM node:24.22.3-trixie-slim AS prod
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
COPY --from=builder --chown=node:node /app/.next/standalone ./
COPY --from=builder --chown=node:node /app/.next/static ./.next/static
# Our server replaces the standalone build's generated server.js (same config, same env).
COPY --from=builder --chown=node:node /app/server.mjs ./server.mjs
COPY --from=builder --chown=node:node /app/src/server/client-address.mjs ./src/server/client-address.mjs
USER node
EXPOSE 3000
CMD ["node", "server.mjs"]
