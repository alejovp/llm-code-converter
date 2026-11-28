# Deploy on Render (Convert only)

A free, public HTTPS site at `https://<service>.onrender.com`. It runs the **Convert**
step only: `JS2CPP_ALLOW_EXEC=0`, so no submitted code is executed and the Docker
sandbox (spec 002) isn't needed. Public mode is on (`HOST=0.0.0.0`), so the usage
limits of spec 003 apply per visitor. Compile & run on a public site still needs a
server with Docker (the Oracle VM plan, branch `feat/oracle-vm-script`).

## Files

| File | Role |
|---|---|
| `render.yaml` (repo root) | Render Blueprint: one free Docker web service in Frankfurt, built from this repo, health check on `/`, provider keys as secrets (`sync: false`). |
| `deploy/render/Dockerfile` | Image: `python:3.12-slim`, uv 0.13.0, `uv sync --frozen --no-dev`, runs as uid 1000. Sets `HOST=0.0.0.0`, `PORT=10000`, `JS2CPP_ALLOW_EXEC=0`, `JS2CPP_CLIENT_IP_HEADER=CF-Connecting-IP` (see below), `FORWARDED_ALLOW_IPS` (private ranges), `GRADIO_ANALYTICS_ENABLED=False`. |

The image copies only `pyproject.toml`, `uv.lock` and `src/`. Render builds from the
GitHub repo, so untracked files such as `.env` never reach it.

## First deploy

1. Sign up at <https://dashboard.render.com> (signing in with GitHub is easiest) and
   allow Render to read this repository. If it asks for a card, check what it is for:
   the free plan includes 5 GB of bandwidth a month, and traffic above that is billed
   only with a card on file.
2. **New → Blueprint**, pick this repository and the `master` branch. Render reads
   `render.yaml` and shows one web service, `js2cpp`, on the free plan.
3. Render asks for the values of `OPENROUTER_API_KEY`, `GROQ_API_KEY` and
   `GEMINI_API_KEY`. Enter the keys you have. If it refuses an empty value, enter a
   placeholder and delete that variable afterwards in the service's **Environment**
   tab. Keys go only here, never in a file in the repo.
4. **Apply.** Render builds the image and starts the service. The log shows
   `Public mode: … conversions per visitor per hour; …` (conversion limits only,
   since runs are off), then the page answers at the service URL.

## Updates

- Every merge to `master` that changes `src/`, `pyproject.toml`, `uv.lock`,
  `deploy/render/` or `render.yaml` rebuilds and redeploys. Changes to docs alone don't.
- Change or add a key in the service's **Environment** tab; saving restarts the service.
  (Render reads `sync: false` values only when the Blueprint is first created.)
- Roll back from the service's **Events** page (redeploy an earlier deploy).

## Visitor IPs behind Render's proxy

The hourly limits count per visitor IP. Render puts **Cloudflare** in front of the
app (responses carry `server: cloudflare` and a `cf-ray` header), so the connection
the app sees comes from a Cloudflare server, and a different one from request to
request. Tested live on 2026-11-28: with only `X-Forwarded-For` and private ranges in
`FORWARDED_ALLOW_IPS`, two sessions from the same computer counted as two visitors.

Cloudflare sends the real visitor address in its own `CF-Connecting-IP` header and
sets it itself; a request that arrives at Cloudflare already carrying that header is
refused with `403` and `error code: 1000`, so visitors can't supply their own value. The image sets `JS2CPP_CLIENT_IP_HEADER=CF-Connecting-IP`, so the
app counts visitors by that header (see `limits.visitor_address()`). If a request
arrives without a valid IP there, the app falls back to the connection address and
logs one warning: `JS2CPP_CLIENT_IP_HEADER is CF-Connecting-IP, but a request had
no valid CF-Connecting-IP header…`. Seeing it in Render's logs means the proxy setup
changed.

Only set `JS2CPP_CLIENT_IP_HEADER` where every request passes through that proxy;
on a server reachable directly, anyone could send the header with any value.
`FORWARDED_ALLOW_IPS` keeps trusting only private ranges for the fallback case.

## Checks after deploying

1. The page loads over HTTPS; there is no Compile & run button, stdin box, verdict or
   output panels, and the subtitle reads "Pick a free model and convert JavaScript to
   modern C++."
2. The provider list shows only the providers with a key, and a conversion with each
   streams C++ and ends with "Done with `<model>`."
3. Per-visitor limit: from one browser, run one more conversion than the hourly limit
   in the log's `Public mode:` line (a short example and a fast Groq model); the last
   one is refused with the hourly-limit message.
4. One visitor, one count: in two browser windows (or a normal and a private
   window) on the same computer, start a conversion in one and, while it runs, in
   the other. The second must be refused with "You already have a conversion in
   progress".
5. Not shared: repeat step 4 with the second window on another network (a phone on
   mobile data). This time both must run.
6. Not fakeable: request the site with a fake header, for example
   `curl -s -H "CF-Connecting-IP: 203.0.113.7" https://js2cpp.onrender.com/`. Cloudflare
   must answer `403` with `error code: 1000` (the request never reaches the app).

All six passed on 2026-11-28 (checks 4–6 after the `CF-Connecting-IP` change).

## Free-tier facts

- 512 MB RAM and 0.1 CPU. Measured locally with those limits: about 160 MB in use,
  about 490 KB transferred on a first visit, about 1 minute to start.
- The service sleeps after 15 minutes without traffic; the next visitor waits about
  1–2 minutes while it wakes up.
- 750 free instance hours a month per workspace (a sleeping service uses none) and
  5 GB of bandwidth a month.
- Render may restart a free service at any time. The counts of spec 003 are kept in
  memory, so a restart or wake-up resets them.
