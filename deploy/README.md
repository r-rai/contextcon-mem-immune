# MEM-IMMUNE VPS Deployment (`memimmune.ravirai.in`)

Shared VPS notes:
- Existing `caddy` container owns ports `80`/`443` on the external Docker network `apps` and serves `forgebench.ravirai.in` (must remain untouched and up).
- Do **not** publish host ports or add another Caddy container in `deploy/docker-compose.yml`.
- Known limits (see `docs/DISCLOSURES.md` §10): YSQL password auth is not enforced by `yugabyted` (the DB is protected by the private network only); sessions are in-memory, so run one uvicorn worker; Meko writes are capped by `MEKO_WRITE_BUDGET_PER_HOUR`. `ANTIBODY_HMAC_KEY` / `CANARY_HMAC_KEY` are left blank on the hosted demo so it signs with the same public demo keys the seed and tests use (disclosed; synthetic data only).
- Edit the Caddyfile only by appending or `cat >` (it is a single-file bind mount; `sed -i` swaps the inode and Caddy would keep reading the old file).

## 1. Clone & Configure (`~/apps/mem-immune`)

```bash
git clone https://github.com/r-rai/contextcon-mem-immune.git ~/apps/mem-immune
cd ~/apps/mem-immune
cp deploy/.env.example deploy/.env
# Fill MEKO_API_KEY, YB_PASSWORD, MCP_PROXY_TOKEN, ANTIBODY_HMAC_KEY, CANARY_HMAC_KEY in deploy/.env
```

## 2. Build & Start Containers

```bash
docker compose -f deploy/docker-compose.yml --env-file deploy/.env up -d --build
docker compose -f deploy/docker-compose.yml ps
```

## 3. Add Caddy Site Block & Reload Safely

```bash
cp ~/apps/caddy/Caddyfile ~/apps/caddy/Caddyfile.bak-$(date +%Y%m%d%H%M%S)
cat deploy/Caddyfile >> ~/apps/caddy/Caddyfile
docker exec caddy caddy validate --config /etc/caddy/Caddyfile
docker exec caddy caddy reload --config /etc/caddy/Caddyfile
```

## 4. Smoke Verification

```bash
curl -sI https://memimmune.ravirai.in/
curl -sI https://forgebench.ravirai.in/
curl -fsS https://memimmune.ravirai.in/api/health
# /mcp without Bearer token must return 401
curl -s -o /dev/null -w "%{http_code}\n" -X POST https://memimmune.ravirai.in/mcp -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}'
```

## 5. Local Verification (Laptop / CI)

```bash
cp deploy/.env.example deploy/.env
# Set YB_PASSWORD and MCP_PROXY_TOKEN in deploy/.env (or MEKO_MODE=replay for offline local test)
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.local.yml --env-file deploy/.env up -d --build
curl -fsS http://127.0.0.1:8080/api/health
curl -sI http://127.0.0.1:3080/
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.local.yml down -v
```
