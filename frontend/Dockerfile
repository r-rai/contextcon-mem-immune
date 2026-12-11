FROM node:22-alpine AS builder

WORKDIR /app
COPY seed/demo-data.json /app/seed/demo-data.json
COPY frontend/package.json frontend/package-lock.json* /app/frontend/

WORKDIR /app/frontend
RUN if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund; fi

COPY frontend /app/frontend
ARG BACKEND_URL=http://mem-immune-backend:8000
ENV BACKEND_URL=$BACKEND_URL \
    NEXT_TELEMETRY_DISABLED=1

RUN npm run build

FROM node:22-alpine AS runner

WORKDIR /app/frontend
ARG BACKEND_URL=http://mem-immune-backend:8000
ENV NODE_ENV=production \
    NEXT_TELEMETRY_DISABLED=1 \
    BACKEND_URL=$BACKEND_URL

COPY --from=builder --chown=node:node /app/frontend/.next /app/frontend/.next
COPY --from=builder --chown=node:node /app/frontend/node_modules /app/frontend/node_modules
COPY --from=builder --chown=node:node /app/frontend/package.json /app/frontend/package.json
COPY --from=builder --chown=node:node /app/frontend/next.config.ts /app/frontend/next.config.ts

USER node
EXPOSE 3000

CMD ["npm", "run", "start", "--", "-H", "0.0.0.0", "-p", "3000"]
