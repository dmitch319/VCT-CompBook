# Frontend

React + TypeScript + Vite, with TanStack Query for data, React Router for pages and
Recharts for the Analysis charts (not loaded on the match pages). It only talks to the backend API (`backend/src/vct/api`), never to vlr.gg.

```sh
npm install
npm run dev        # http://localhost:5173, proxies /api to the API on :8000
```

Run the API alongside it, from `backend/`:

```sh
uvicorn vct.api.app:create_app --factory --reload
```

| Page | URL | Query string |
| --- | --- | --- |
| Matches | `/` | `event` (vlr.gg event ID), `page` |
| Match | `/matches/{id}` | `map` (1-5; omit for all maps) |
| Analysis | `/analysis` | `view` (`adjusted`, `archetypes`, `agents`, `sides`; omit for comps), `map` (name), `event` (one or more IDs, comma-separated), `patch` (`none` for maps with no patch listed), `min` (minimum maps, default 10), `sort` (a column; `-` first for highest first), `open` (the row showing its teams), `tsort` (that team table's sort); `role` on archetypes; `by` and `psort` on agents; `adjusted` ignores `event` and `patch`, and `esort` sorts its team ratings |
| Players | `/players` | `event` (one or more IDs, comma-separated), `agent` (name), `min` (minimum rounds, default 100), `sort` (a column; `-` first for highest first) |

Every filter lives in the query string, so any view can be bookmarked or shared.

Checks (the same as CI): `npm run lint`, `npm run typecheck`, `npm test`, `npm run build`.

For a build that talks to a deployed API, set `VITE_API_URL` (see `.env.example`).
