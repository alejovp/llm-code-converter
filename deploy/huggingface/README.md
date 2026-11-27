# Deploy on Hugging Face Spaces (Convert only)

A free, public HTTPS site at `https://<user>-<space>.hf.space`. It runs the
**Convert** step only: `JS2CPP_ALLOW_EXEC=0`, so no submitted code is executed and the
Docker sandbox (spec 002) isn't needed. Public mode is on (`HOST=0.0.0.0`), so the
usage limits of spec 003 apply per visitor. Compile & run on a public site still needs
a server with Docker (the Oracle VM plan, branch `feat/oracle-vm-script`).

## Files

| File | Role |
|---|---|
| `space/Dockerfile` | Image: `python:3.12-slim`, uv 0.13.0, `uv sync --frozen --no-dev`, runs as uid 1000. Sets `HOST=0.0.0.0`, `PORT=7860`, `JS2CPP_ALLOW_EXEC=0`, `FORWARDED_ALLOW_IPS=*`, `GRADIO_ANALYTICS_ENABLED=False`. |
| `space/README.md` | The Space card (`sdk: docker`, `app_port: 7860`). It becomes the Space's `README.md`. |
| `push.sh` | Builds the Space contents from the last commit and uploads them. |

The Space repo holds only `Dockerfile`, `README.md`, `pyproject.toml`, `uv.lock` and
`src/`. `push.sh` takes them with `git archive HEAD`, so only committed, tracked files
are uploaded: `.env`, `.venv` and local files can't be pushed. It refuses to run with
uncommitted changes.

## First deploy

1. Create a Hugging Face account and a token with write access
   (<https://huggingface.co/settings/tokens>), then log in once:
   ```bash
   uvx hf auth login
   ```
2. Create the Space at <https://huggingface.co/new-space>: SDK **Docker** (blank
   template), hardware **CPU basic (free)**, visibility **Public**. Note its id
   `<user>/<space>`.
3. Add the provider keys as **secrets** (never as variables, never in a file that is
   pushed). Either in the Space's *Settings → Variables and secrets*, or from a shell
   where the keys are already exported:
   ```bash
   uvx hf spaces secrets add <user>/<space> -s OPENROUTER_API_KEY -s GROQ_API_KEY -s GEMINI_API_KEY
   ```
   `-s NAME` reads the value from the environment, so it doesn't land in shell history.
   Add only the keys you have: in public mode the page offers only the providers
   with a key (and Ollama only if `OLLAMA_BASE_URL` is set as a variable). Visitors
   never see key names, URLs or provider error details; those go to the Space log.
4. Push:
   ```bash
   deploy/huggingface/push.sh <user>/<space>
   ```
   The Space builds the image and starts. Its log starts with the active limits
   (`Public mode: … conversions per visitor per hour; …`), conversion limits only,
   since runs are off.

## Update and roll back

- Update: commit, then run `push.sh` again. `--delete "*"` removes files from the Space
  that are no longer in the upload, so the Space always equals one commit (named in the
  Space commit message).
- Roll back: check out the older commit (or a branch at it) and run `push.sh`.
- Changing a secret restarts the Space; no push needed.

## Visitor IPs behind the HF proxy

The hourly limits count per visitor IP. Gradio's server (uvicorn) only takes the
visitor IP from `X-Forwarded-For` when the direct peer is in `FORWARDED_ALLOW_IPS`.
Without it, every visitor would look like the HF proxy and share one hourly
bucket of conversions. The container is reachable only through the HF proxy, so the
image sets `FORWARDED_ALLOW_IPS=*`. With `*`, uvicorn uses the **leftmost**
`X-Forwarded-For` entry. That is the real visitor if HF builds the header itself, but a
visitor could fake it if HF keeps a header the client sent. Check it after each first
deploy (below). If it can be faked, the limits are best-effort only and the cost is
the free-tier quotas of your keys; a fix would need a code change (a follow-up).

## Checks after deploying

1. The page loads over HTTPS; there is no Compile & run button, stdin box, verdict or
   output panels, and the subtitle reads "Pick a free model and convert JavaScript to
   modern C++."
2. A conversion with each configured provider streams C++ and ends with
   "Done with `<model>`."
3. Per-visitor limit: from one browser, run one more conversion than the hourly
   limit in the log's `Public mode:` line (a short example and a fast Groq model);
   the last one is refused with the hourly-limit message. A second network
   (a phone on mobile data) can still convert, so the count isn't shared.
4. Spoofing: with the limit reached, add a fake `X-Forwarded-For: 203.0.113.7` header
   (for example with a header-editing browser extension) and try again. Still refused:
   the header can't be faked. Accepted: note it as above.

## Free-tier facts

- CPU basic: 2 vCPU, 16 GB RAM. The Space sleeps after a period without visitors and
  takes a few seconds to wake up (the first page load is slow).
- The counts of spec 003 are kept in memory, so a restart or wake-up resets them.
- The Space repo is public: anyone can read its code (not its secrets).
- The provider list shows only the providers whose key is a Space secret; with no
  key at all it shows every provider, each marked "isn't available on this site".
