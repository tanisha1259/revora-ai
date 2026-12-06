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
