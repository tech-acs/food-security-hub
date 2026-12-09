# ECA Food Security Hub — web frontend (Next.js standalone output).
# Build:  docker build -t fsh-web --build-arg NEXT_PUBLIC_API_BASE=http://localhost:8000 .
# Run:    docker run -p 3000:3000 -e FSH_API_INTERNAL=http://api:8000 fsh-web
#
# NEXT_PUBLIC_API_BASE is inlined into the browser bundle at build time (the address the
# *browser* uses). FSH_API_INTERNAL is read at runtime by server components only.

FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund

FROM node:22-alpine AS build
WORKDIR /app
ARG NEXT_PUBLIC_API_BASE=http://localhost:8000
ENV NEXT_PUBLIC_API_BASE=$NEXT_PUBLIC_API_BASE \
    NEXT_TELEMETRY_DISABLED=1
COPY --from=deps /app/node_modules ./node_modules
COPY . .
RUN npm run build

FROM node:22-alpine AS runtime
WORKDIR /app
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    PORT=3000 \
    HOSTNAME=0.0.0.0
RUN addgroup -S -g 1001 nodejs && adduser -S -u 1001 -G nodejs nextjs
COPY --from=build --chown=nextjs:nodejs /app/public ./public
COPY --from=build --chown=nextjs:nodejs /app/.next/standalone ./
COPY --from=build --chown=nextjs:nodejs /app/.next/static ./.next/static
USER nextjs
EXPOSE 3000
# server.js is emitted by `output: "standalone"`; equivalent to `next start` without node_modules.
CMD ["node", "server.js"]
