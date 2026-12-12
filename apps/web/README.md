# Revora AI Web

Next.js App Router frontend for Revora AI.

## Local development

Git Bash is the preferred terminal on Windows.

```bash
cd apps/web
if [ ! -f .env.local ]; then cp .env.example .env.local; fi
npm run dev
```

The app runs at `http://localhost:3000`, or `http://localhost:3001` if port 3000 is occupied.

## API configuration

The local API base URL is:

```text
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8001
```

The backend allows both `http://localhost:3000` and `http://localhost:3001` in development.

## Supabase configuration

Add these values to `apps/web/.env.local` manually. Authentication screens are
not implemented until M1.2.

```text
NEXT_PUBLIC_SUPABASE_URL=https://<project-ref>.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<supabase-publishable-key>
```

Never place the Supabase service-role key in the frontend.

## Quality checks

```bash
npm run lint
npm run typecheck
npm run build
```

## Production deployment

Deploy from `apps/web` on Vercel with Node.js 22 (`.nvmrc`) and the repository-root npm workspace. Set `NEXT_PUBLIC_API_BASE_URL` to the deployed API URL, plus the Supabase URL and publishable key. `NEXT_PUBLIC_API_TIMEOUT_MS` defaults to `180000` and is bounded between 10 seconds and 5 minutes.

The client retries safe `GET` requests during cold starts and shows a retryable error when the API is unavailable. The public `/demo` route is prerendered from fixtures and never calls the API. Add each Vercel production or preview origin to the API's `REVORA_CORS_ORIGINS`; wildcards are rejected. See the root `README.md` for the full deployment guide.
