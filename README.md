# Douyin H5 Downloader

本项目包含：
- `backend/`: FastAPI 下载服务（Docker 常驻）
- `frontend/`: Vue3 H5 页面（部署到 GitHub Pages）
- `docker-compose.yml`: `api + cloudflared` 一键启动

## 1. 后端部署（本地 Docker + Cloudflare Tunnel）

### 1.1 准备环境文件

```bash
cd /Users/pengdahan/WorkSpace/douyin-h5-downloader
cp backend/.env.example backend/.env
cp .env.example .env
```

修改以下配置：
- `backend/.env` 里的 `FRONTEND_ORIGIN` 改成你的 GitHub Pages 地址
- `.env` 里的 `CLOUDFLARED_TOKEN` 改成你在 Cloudflare Zero Trust 里创建 tunnel 后拿到的 token

### 1.2 启动

```bash
docker compose up -d --build
```

健康检查：

```bash
curl http://127.0.0.1:8000/health
```

## 2. 前端部署到 GitHub Pages

### 2.1 配置 API 地址

```bash
cd frontend
cp .env.example .env
```

把 `.env` 中 `VITE_API_BASE_URL` 改为你 tunnel 对应的 HTTPS 域名（例如 `https://api.example.com`）。
如果是项目页（`https://<user>.github.io/<repo>/`），再设置 `VITE_BASE_PATH=/<repo>/`。

### 2.2 构建和发布

```bash
npm install
npm run build
npm run deploy
```

> `deploy` 使用 `gh-pages` 包推送 `dist` 到 `gh-pages` 分支。

## 3. 下载后自动删除说明

- 用户点下载后，后端会返回文件流。
- 文件流返回完成后执行后台清理：删除 `/douyin_video` 对应文件。
- 任务状态会变为 `deleted`。

## 4. Cloudflare Tunnel 配置建议

在 Cloudflare Zero Trust 中创建 Named Tunnel 并绑定域名，例如：
- `api.your-domain.com -> http://api:8000`

本项目 `cloudflared` 容器使用 token 模式运行，域名映射规则由 Cloudflare 面板托管。

## 5. 常用命令

```bash
# 查看日志
docker compose logs -f api
docker compose logs -f cloudflared

# 重启
 docker compose restart

# 停止
 docker compose down
```
