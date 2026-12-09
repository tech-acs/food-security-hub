# ECA Food Security Hub — web frontend

Next.js (App Router, TypeScript strict). No chart or map library: the price chart is a hand-written SVG component.

```bash
npm ci
npm run dev        # http://localhost:3000 (expects the API at http://localhost:8000)
npm run build && npm run start
npm run lint
```

Environment:

| Variable | Used by | Default |
|---|---|---|
| `NEXT_PUBLIC_API_BASE` | browser + server (inlined at build time) | `http://localhost:8000` |
| `FSH_API_INTERNAL` | server components only (runtime) | falls back to `NEXT_PUBLIC_API_BASE` |

Docker: `docker build -t fsh-web --build-arg NEXT_PUBLIC_API_BASE=http://localhost:8000 .` then
`docker run -p 3000:3000 -e FSH_API_INTERNAL=http://api:8000 fsh-web`.

Locale: `?lang=fr` / `?lang=en` (persisted in the `fsh_lang` cookie by `proxy.ts`).
