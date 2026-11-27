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
| `deploy/render/Dockerfile` | Image: `python:3.12-slim`, uv 0.13.0, `uv sync --frozen --no-dev`, runs as uid 1000. Sets `HOST=0.0.0.0`, `PORT=10000`, `JS2CPP_ALLOW_EXEC=0`, `FORWARDED_ALLOW_IPS` (private ranges, see below), `GRADIO_ANALYTICS_ENABLED=False`. |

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

The hourly limits count per visitor IP. Gradio's server (uvicorn) takes the visitor
IP from `X-Forwarded-For` only through proxies listed in `FORWARDED_ALLOW_IPS`.
Render **appends** to an `X-Forwarded-For` header the visitor sent instead of
replacing it, so trusting everything (`*`, which takes the leftmost entry) would let
a visitor fake their IP. The image trusts only private ranges
(`10.0.0.0/8,172.16.0.0/12,192.168.0.0/16`, plus loopback). uvicorn then reads the
header from the right, skips Render's internal hops and stops at the first public
address, the one Render's edge appended, so a faked entry further left is ignored.

If a public proxy (for example Cloudflare) sits between Render's edge and the app,
that first public address would be the proxy's, not the visitor's. The checks below
catch this. The fix would then be to read the proxy's own client header in the app,
a separate change.

## Checks after deploying

1. The page loads over HTTPS; there is no Compile & run button, stdin box, verdict or
   output panels, and the subtitle reads "Pick a free model and convert JavaScript to
   modern C++."
2. The provider list shows only the providers with a key, and a conversion with each
   streams C++ and ends with "Done with `<model>`."
3. Per-visitor limit: from one browser, run one more conversion than the hourly limit
   in the log's `Public mode:` line (a short example and a fast Groq model); the last
   one is refused with the hourly-limit message.
4. Not shared: from a second network (a phone on mobile data), a conversion still
   works. If it is refused too, every visitor is counted as one address (see above).
5. Not fakeable: with the limit reached, add a fake `X-Forwarded-For: 203.0.113.7`
   header (for example with a header-editing browser extension) and try again. It
   must still be refused.

## Free-tier facts

- 512 MB RAM and 0.1 CPU. Measured locally with those limits: about 160 MB in use,
  about 490 KB transferred on a first visit, about 1 minute to start.
- The service sleeps after 15 minutes without traffic; the next visitor waits about
  1–2 minutes while it wakes up.
- 750 free instance hours a month per workspace (a sleeping service uses none) and
  5 GB of bandwidth a month.
- Render may restart a free service at any time. The counts of spec 003 are kept in
  memory, so a restart or wake-up resets them.
