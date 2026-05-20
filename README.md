# SnapGen

A self-hosted AI image and video generation studio. Generate stills with **Gemini 3 Pro Image** and short cinematic clips with **Veo 3.1** (text-to-video and image-to-video). Users sign up, an **admin approves** their account, then each user gets their own gallery, **5 GiB quota**, and full **generation history**. Admins get an **Admin** panel for users, activity, costs, and stats.

- **Multi-user** with cookie sessions, admin approval, and per-user storage under `storage/users/<id>/`.
- **MongoDB** for users, sessions, assets metadata, audit logs, and generation jobs (collection **`snapgen`**). Files remain on disk under `STORAGE_DIR`.
- **Per-user** storage quota (default 5 GiB) plus a **global** ceiling (`MAX_STORAGE_BYTES`).
- One container, one port — see [Deployment](#deployment) below.

---

## Stack

- **Backend**: FastAPI · PyMongo · MongoDB · `google-genai` SDK
- **Frontend**: Next.js 15 (App Router, static export) · Tailwind · shadcn-style components · TanStack Query
- **Runtime**: Python 3.13 serving both `/api/*` and the built Next.js site at `/`

```
snapgen/
  backend/        # FastAPI app, services, API routes
  frontend/       # Next.js app (built into a static export)
  storage/        # generated images/videos/uploads (named volume in prod)
  Dockerfile      # multi-stage: node build -> python runtime
  docker-compose.yml
```

---

## Configuration

Copy `.env.example` to `.env` and set the values:

| Variable             | Default                  | Notes                                                                                  |
| -------------------- | ------------------------ | -------------------------------------------------------------------------------------- |
| `GEMINI_API_KEY`     | _(required)_             | Your Google AI Studio key with access to Gemini 3 Pro Image and Veo 3.1 preview.       |
| `MONGODB_URI`        | _(required)_             | MongoDB connection string. Jobs live in collection **`snapgen`** (database from `MONGODB_DB_NAME`). |
| `MONGODB_DB_NAME`    | `snapgen_app`            | MongoDB database name.                                                                 |
| `IMAGE_PROMPT_MIN_SCORE` | `0`                  | Score threshold stored with image jobs for admin review (0 = informational only).      |
| `MAX_STORAGE_BYTES`  | `5368709120` (5 GiB)     | **Global** disk ceiling (all users + files on disk). Raise for larger deployments.      |
| `PER_USER_STORAGE_BYTES` | `5368709120` (5 GiB) | Default quota per approved user (admin can override per user).                         |
| `ADMIN_EMAIL`        | _(empty)_                | First admin account email; paired with `ADMIN_PASSWORD`, created on first boot if missing. |
| `ADMIN_PASSWORD`     | _(empty)_                | Initial admin password (change after first login).                                     |
| `SESSION_TTL_DAYS`   | `30`                     | Cookie session lifetime.                                                               |
| `SECURE_COOKIES`     | `false`                  | Set `true` behind HTTPS so session cookies are `Secure`.                               |
| `SESSION_SECRET`     | _(optional)_             | Reserved for future signing/hardening.                                                   |
| `STORAGE_DIR`        | `/app/storage`           | Absolute path inside the container; matches the named Docker volume in `docker-compose.yml`. |
| `IMAGE_INPUT_COST_PER_1M_TOKENS`  | `2` | Image input token price per 1M tokens for UI cost estimates. |
| `IMAGE_OUTPUT_COST_PER_1M_TOKENS` | `120` | Image output token price per 1M tokens (Gemini 3 Pro Image image output). |
| `IMAGE_COST_PER_IMAGE_1K_2K` | `0.134` | Per-image output price for 1K/2K image outputs. |
| `IMAGE_COST_PER_IMAGE_4K` | `0.24` | Per-image output price for 4K image outputs. |
| `IMAGE_COST_MODE` | `auto` | `auto` prefers token cost if usage metadata is available, otherwise per-image fallback. |
| `IMAGE_DEFAULT_RESOLUTION_TIER` | `1K_2K` | Used by per-image fallback (`1K_2K` or `4K`). |
| `VIDEO_INPUT_COST_PER_1M_TOKENS`  | `0` | Optional: video input token price if usage metadata is available. |
| `VIDEO_OUTPUT_COST_PER_1M_TOKENS` | `0` | Optional: video output token price if usage metadata is available. |
| `VIDEO_COST_PER_SECOND` | `0.40` | Veo 3.1 Standard paid tier per-second pricing (720p/1080p). |
| `VIDEO_COST_PER_VIDEO` | `0` | Optional flat add-on per output video (disabled by default). |
| `PRICE_CURRENCY` | `USD` | Currency label displayed in UI. |
| `PRICING_VERSION` | `default` | Tag shown in metadata for auditing pricing source/version. |

---

## Run with Docker (recommended)

This is the path that matches the production deploy.

```bash
cp .env.example .env
# edit .env and paste your GEMINI_API_KEY

docker compose -p snapgen up -d --build
```

The app is now at `http://localhost:8020`.

Common ops:

```bash
docker compose -p snapgen ps          # status
docker compose -p snapgen logs -f     # tail logs
docker compose -p snapgen down        # stop, keep volume
docker compose -p snapgen down -v     # stop and DELETE the storage volume
```

---

## Run locally for development (without Docker)

Two terminals — backend and frontend — talking over the same origin via the Next.js dev proxy.

### 1. Backend

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

export MONGODB_URI=mongodb://localhost:27017
export MONGODB_DB_NAME=snapgen_app

uvicorn main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev   # http://localhost:3000
```

In dev mode, `next.config.mjs` proxies `/api/*` to `http://localhost:8000` (override with `NEXT_PUBLIC_DEV_BACKEND`), so you can use the same relative `/api` calls the production build does. In production (Docker), FastAPI serves both the static frontend and the API on the same origin — no proxy needed.

---

## API quick reference

All under `/api`:

| Method | Path                        | Purpose                                                       |
| ------ | --------------------------- | ------------------------------------------------------------- |
| GET    | `/health`                   | Liveness check                                                |
| GET    | `/storage`                  | `{ used_bytes, total_bytes, percent, soft_warned, hard_warned }` |
| GET    | `/assets?type=&source=`     | List assets. `type` ∈ `all\|image\|video`, `source` ∈ `all\|generated\|uploaded` |
| POST   | `/upload`                   | Multipart image upload (PNG/JPEG/WebP/GIF). Pre-flight quota. |
| DELETE | `/assets/{id}`              | Delete file + row.                                            |
| GET    | `/assets/{id}/file`         | Inline stream (used by `<img>`/`<video>`).                    |
| GET    | `/assets/{id}/download`     | Force-download with filename.                                 |
| POST   | `/generate/image`           | `{ prompt, aspect_ratio }` → `{ job_id }`                     |
| POST   | `/generate/video`           | `{ prompt, duration, mode, image_asset_id?, aspect_ratio }` → `{ job_id }` |
| GET    | `/jobs/{id}`                | Live job status (poll every 2s).                              |

`POST /generate/*` and `POST /upload` return **HTTP 413** with a friendly message when storage is full.

---

## Storage and quota

- Everything is stored under `STORAGE_DIR` — generated images, videos, and uploads. MongoDB holds metadata (users, sessions, assets, jobs in **`snapgen`**, audit).
- The quota is the recursive byte size of `STORAGE_DIR` against `MAX_STORAGE_BYTES`.
- Pre-flight: every generate or upload request checks the *estimated* size before starting (5 MB for an image, 30 MB for a video).
- The top bar's storage indicator turns amber at 80% and red at 95% of the quota.
- To raise the limit, change `MAX_STORAGE_BYTES` in `.env` and run `docker compose -p snapgen up -d` (no rebuild required because env is mounted at runtime).

---

## Deployment

1. Push this repo to your server (git or `rsync`).
2. Create `.env` on the server from `.env.example` and set `GEMINI_API_KEY`, `MONGODB_URI`, and auth variables.
3. Run:
   ```bash
   docker compose -p snapgen up -d --build
   ```
4. The container exposes port **8020** on the host (mapped to 8000 inside the container).

The named volume `snapgen_storage` keeps generated files across redeploys; MongoDB data lives on your MongoDB host (not in this volume). Running `down` keeps the volume; `down -v` deletes it.

---

## License

MIT — see [LICENSE](LICENSE).

---

## Roadmap (out of scope today)

- Reverse proxy + TLS (handled at the server level).
- Image-to-image editing on Gemini 3 Pro Image.
- Asset tagging, search, and bulk operations.
