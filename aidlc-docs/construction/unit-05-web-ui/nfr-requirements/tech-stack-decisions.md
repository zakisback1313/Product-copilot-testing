# Tech Stack Decisions — UNIT-05: Web UI + Admin Dashboard

**Generated**: 2026-03-18
**Phase**: CONSTRUCTION — NFR Requirements

---

## Core Stack

| Decision | Choice | Version | Rationale |
|---|---|---|---|
| TSD-UI-01 | **Runtime** | Node.js 18 (build/dev only) | LTS, supported by Vite 5 |
| TSD-UI-02 | **Build tool** | Vite 5 | Fast HMR, ES modules, minimal config (Q1=A) |
| TSD-UI-03 | **UI library** | React 18 | Hooks, concurrent features, stable |
| TSD-UI-04 | **Routing** | React Router v6 | Client-side routing, `createBrowserRouter` |
| TSD-UI-05 | **Styling** | Tailwind CSS v3 | Utility-first, PostCSS integration (Q2=A) |
| TSD-UI-06 | **State management** | `useState` / `useReducer` | No extra libs; PoC scope adequate (Q3=C) |
| TSD-UI-07 | **HTTP client** | Native `fetch` (browser built-in) | Zero dependencies |
| TSD-UI-08 | **Package manager** | npm | Standard; lock file committed |

---

## Key Package Versions

```json
{
  "react": "^18.2.0",
  "react-dom": "^18.2.0",
  "react-router-dom": "^6.22.0",
  "tailwindcss": "^3.4.0",
  "autoprefixer": "^10.4.0",
  "postcss": "^8.4.0",
  "@vitejs/plugin-react": "^4.2.0",
  "vite": "^5.1.0"
}
```

devDependencies only — no runtime bundle overhead from build tooling.

---

## Environment Variables (Frontend)

| Variable | Default (dev) | Production | Purpose |
|---|---|---|---|
| `VITE_API_BASE_URL` | `http://localhost:8000` | `` (empty = same origin) | API base URL prefix for all fetch calls |

Set in `frontend/.env` (dev) and `frontend/.env.production` (production build).

---

## Build Output

| Environment | Command | Output | Served by |
|---|---|---|---|
| Development | `npm run dev` | Vite dev server on port 5173 | Vite HMR dev server |
| Production | `npm run build` | `frontend/dist/` static files | `product-copilot-api` FastAPI StaticFiles |

---

## Architecture Notes

### Why no React Query / Zustand?
For a PoC with a single user and no complex cache invalidation logic, React's built-in `useState` + `useEffect` + `fetch` is sufficient. Adding TanStack Query or Zustand would increase bundle size and complexity without clear benefit at this scale.

### API URL Strategy
- In development: the frontend (Vite port 5173) calls `http://localhost:8000` directly. CORS is configured in the API to allow `http://localhost:5173`.
- In production: the frontend is served at the root of `http://api:8000`. All API calls use relative URLs (e.g., `/query/`), so no CORS needed.

### No Server-Side Rendering
This is a pure client-side SPA. No SSR is needed for a PoC internal tool. Vite outputs a static `dist/` directory.
