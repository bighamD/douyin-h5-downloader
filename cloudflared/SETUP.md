# Cloudflare Tunnel Setup

## 1. 在 Cloudflare Zero Trust 创建 Tunnel

1. 打开 `Zero Trust -> Networks -> Tunnels`
2. 创建 `Named Tunnel`（例如 `douyin-api`）
3. 选择 `Docker` 方式，拿到 `token`

## 2. 配置 Public Hostname

为 tunnel 添加公网域名路由：

- Hostname: `api.your-domain.com`
- Service: `http://api:8000`

> 这里 `api` 是 `docker-compose.yml` 中后端服务名。

## 3. 回填本项目配置

- `/Users/pengdahan/WorkSpace/douyin-h5-downloader/.env`
  - `CLOUDFLARED_TOKEN=<你的token>`
- `/Users/pengdahan/WorkSpace/douyin-h5-downloader/backend/.env`
  - `FRONTEND_ORIGIN=https://<user>.github.io/<repo>`
- `/Users/pengdahan/WorkSpace/douyin-h5-downloader/frontend/.env`
  - `VITE_API_BASE_URL=https://api.your-domain.com`

## 4. 启动

```bash
cd /Users/pengdahan/WorkSpace/douyin-h5-downloader
docker compose up -d --build
```
