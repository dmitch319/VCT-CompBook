# VCT CompBook

Pro Valorant (VCT) matches, team compositions and player stats, collected from vlr.gg and
served as a fast, filterable site. The goal is an organized place to learn from the pros:
which comps and archetypes win on each map, with a sample size next to every win rate.

**Live site:** <!-- TODO: replace with the Vercel URL after the first deploy --> https://vct-comp-book.vercel.app
· **API docs:** <!-- TODO: replace with the Render URL --> https://vct-comp-book-api.onrender.com/docs

> The API runs on Render's free tier, which sleeps after 15 idle minutes. The first page
> load after a quiet spell can take up to a minute while it wakes up.

## Screenshots

| Matches | Match: all maps |
| --- | --- |
| ![Match list, newest first, with series and map scores](docs/screenshots/matches.jpg) | ![Match page with the score, veto and each map's comps](docs/screenshots/match-all-maps.jpg) |

**Match: one map**: rounds and each player's stats on that map.

![One map selected: round-by-round results and stat tables](docs/screenshots/match-one-map.jpg)

## Features

- **Matches**: every tracked VCT match, newest first, filterable by event.
- **Match page**: score, map veto, and a toggle between all maps and each single map.
  Each map shows both teams' comps, their archetype (e.g. `1D-2I-1C-1S`) and their
  attack/defense round split. Each player's rating, ACS, K/D/A, KAST, ADR, HS% and
  first kills/deaths, and round-by-round results for a single map.
- **Analysis**: what wins and what fails, filtered by map, patch and one or more events, and
  sorted best or worst first. Every rate shows its sample size and 95% range (Wilson
  interval), charted with error bars, and a slider sets the minimum sample.
  - *Comps*: win rate of each comp on each map. Open one to see each team's record with it.
  - *Comp value*: what each comp adds once team strength is taken out, next to its raw win
    rate, with how well the model predicts and an Elo ranking of the teams.
  - *Archetypes*: single vs double controller, duelist and so on, and exact role splits.
  - *Agents*: pick rates by map or patch, and win rates.
  - *Attack vs defense*: which side wins the rounds on each map.
- **Players**: who plays each agent best. Every player with their top agents and average
  stats, filtered by event, agent or both, and sorted by any stat. A minimum-rounds slider
  keeps one good map from topping the list, and a player who changed handle is one row.
- **Shareable views**: every filter lives in the URL (`/?event=2766&page=2`,
  `/analysis?map=Haven&sort=win`), so any view can be bookmarked or sent.
- **Fresh data**: a scheduled pipeline adds new completed matches automatically, and the
  header says when the data was last updated.
- Works on phones.

See [the design document](docs/Design%20Document.docx) for the plan.

## Architecture

The system is two halves that meet only at the database. A scheduled pipeline collects
data; the web app serves it. A page view never calls vlr.gg, so the site stays fast and
keeps working when vlr.gg is slow or down.

```mermaid
flowchart LR
    vlr["vlr.gg"] --> vlrggapi["vlrggapi<br/>(self-hosted, Docker)"]

    subgraph actions["GitHub Actions, on a schedule"]
        pipeline["vct-pipeline<br/>discover · sync · validate · train"]
    end

    vlrggapi --> pipeline
    pipeline -->|"raw responses +<br/>normalized tables"| db[("PostgreSQL")]
    db --> api["FastAPI<br/>(Render)"]
    api -->|JSON| web["React + Vite<br/>(Vercel)"]
    web --> user(("Browser"))
```

| Part | Where | What it does |
| --- | --- | --- |
| [vlrggapi](https://github.com/axsddlr/vlrggapi) | Docker, inside the pipeline job | Turns vlr.gg's event and match pages into JSON |
| Pipeline (`backend/src/vct/pipeline`) | GitHub Actions ([pipeline.yml](.github/workflows/pipeline.yml)) | Finds tracked events, fetches new completed matches, stores every response as received, parses them into tables, checks each map, retrains the comp model |
| Database | Hosted PostgreSQL | Raw layer (every response), normalized layer (events, matches, maps, players, rounds, vetoes) and analysis views |
| API (`backend/src/vct/api`) | Render ([render.yaml](render.yaml)) | Read-only FastAPI, one router per page |
| Frontend (`frontend/`) | Vercel ([vercel.json](frontend/vercel.json)) | React + TypeScript + TanStack Query, filters in the URL |

Because every vlrggapi response is stored as received, all tables can be rebuilt with
`vct-pipeline reparse` without fetching anything again.

### API

| Endpoint | Returns |
| --- | --- |
| `GET /matches?event=&limit=&offset=` | Matches, newest first, with map scores and a total for paging |
| `GET /matches/{id}?map=1-5` | Score, veto, every map's comps, player stats (one map or all), rounds |
| `GET /analysis/comps?map=&event=&patch=&min_maps=` | Win rate of each comp on each map (`min_maps` defaults to 10) |
| `GET /analysis/archetypes?map=&event=&patch=` | Win rate by exact archetype, and by number of duelists, controllers and so on |
| `GET /analysis/teams?comp=&map=&event=&patch=` | Each team's record on a comp; or give `archetype=`, or `role=` with `count=` |
| `GET /analysis/agents?map=&event=&patch=&breakdown=map` | Agent pick and win rates, split by `map` or `patch` |
| `GET /analysis/sides?map=&event=&patch=` | Attack vs defense rounds won on each map |
| `GET /analysis/adjusted?map=&min_maps=` | What each comp adds on each map, adjusted for team strength, and the model's scores on held-out events |
| `GET /analysis/strength` | Teams ranked by Elo rating |
| `GET /analysis/options` | Maps and patches, for the filters |
| `GET /players?event=&agent=&min_rounds=` | Each player's stats and top agents (`min_rounds` defaults to 100) |
| `GET /events` | Events that have matches, for the event filter |
| `GET /meta/last-sync` | When the last successful sync finished |

The analysis and players endpoints take several events by repeating `event=`.

The analysis ones count one result per team per map. When both teams run the same comp (a
mirror) that adds a win and a loss, so each record also has `vs_others`, which leaves
mirrors out. `patch=none` selects the maps vlr.gg lists no patch for.

`/players` has one row per vlr.gg player ID, under their latest handle. vlr.gg leaves some
stats out of some events (several Chinese ones have no rating), so `min_rounds` also applies to
each stat: it is null when fewer of the player's rounds than that have it.

The answers of both are cached in memory per set of filters, and cleared when a pipeline run
finishes (the API checks `sync_runs` on each request). `vct-pipeline seed` and `track` don't
record a run, so changes made by those alone show after the next run, or within an hour.

Interactive docs are at `/docs` on any running API.

### Comp value model

Raw win rates flatter whatever comps strong teams play. `vct-pipeline train` (code in
`backend/src/vct/ml`) rates every team with Elo, then fits a ridge logistic regression that
predicts each map's winner from both teams' Elo, agents and role counts, overall and on that
map. A comp's value is its predicted win rate between equally rated teams.

**Finding: comps add little beyond team strength.** Every event since January 2026 was
predicted from only the maps played before it (17 events, 1,655 maps, as of December 19, 2026):

| Prediction from | Log loss | Brier | Log loss vs Elo (95% range) |
| --- | --- | --- | --- |
| Always 50% | 0.6932 | 0.2500 | +0.0123 (+0.0037 to +0.0211) |
| Elo alone | 0.6809 | 0.2439 | |
| Elo and comps | 0.6799 | 0.2435 | −0.0010 (−0.0027 to +0.0008) |
| Elo and comps, gradient boosting | 0.6819 | 0.2444 | +0.0010 (−0.0014 to +0.0036) |

Lower is better. The comp model is slightly ahead of Elo, but the range includes zero, so it
isn't proven. Settings were tuned on 2024-25 events only; retuning on the held-out events
would make these scores meaningless. A patch only enters as a number, in the boosting model:
agent values per season didn't help on the tuning events. The site shows the current scores,
and words its finding from them after each retrain.

## Running it locally

You need Docker, Python 3.12+ and Node 22+.

**1. Database and vlrggapi**

```sh
cp .env.example .env          # then set POSTGRES_PASSWORD and DATABASE_URL to match
docker compose up -d          # Postgres on :5432, vlrggapi on :3001
```

**2. Backend: schema and some data**

```sh
cd backend
python -m venv .venv
source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e . --group dev  # --group needs pip 25.1+

alembic upgrade head          # create the schema
vct-pipeline seed             # agent roles, player overrides, match exclusions
vct-pipeline discover         # find VCT events, track the tier-1 ones
vct-pipeline sync --limit 20  # fetch 20 completed matches (drop --limit for all)
vct-pipeline status           # coverage and health checks

pip install -e ".[ml]"        # scikit-learn, only needed for the next command
vct-pipeline train            # the Comp value view; does nothing if there are no new maps
```

**3. API**

```sh
uvicorn vct.api.app:create_app --factory --reload   # http://localhost:8000/docs
```

**4. Frontend** (in another terminal)

```sh
cd frontend
npm install
npm run dev                   # http://localhost:5173, proxies /api to :8000
```

### Tests and checks

Both run in CI ([ci.yml](.github/workflows/ci.yml)) on every pull request.

```sh
# backend/ (needs the ml extra): lint, format, types, tests. The tests drop and recreate the schema of
# TEST_DATABASE_URL, so point it at a throwaway database.
docker compose exec db createdb -U vct vct_test
ruff check src tests migrations && ruff format --check src tests migrations && mypy src
TEST_DATABASE_URL=postgresql://vct:<password>@localhost:5432/vct_test pytest

# frontend/
npm run lint && npm run typecheck && npm test && npm run build
```

Tests never reach vlr.gg: they replay mock responses and real ones saved in
`backend/tests/data`.

## Deploying

The pipeline already runs from GitHub Actions against the hosted database (repository
secret `DATABASE_URL`) and runs the migrations. The API and frontend deploy from `main`.

**1. API on Render**

1. Render dashboard → **New → Blueprint** → choose this repository. Render reads
   [render.yaml](render.yaml) and proposes the `vct-compbook-api` web service.
2. Fill in the variables it asks for:
   - `DATABASE_URL`: the hosted Postgres URL (the same value as the GitHub secret).
   - `CORS_ORIGINS`: the frontend's URL. Use a placeholder for now and fill it in after
     step 2.
   - `CORS_ORIGIN_REGEX`: `https://vct-comp-book(-[a-z0-9-]+)?\.vercel\.app`. This matches the Vercel site
     and its preview deployments (`vct-comp-book-<hash>-<team>.vercel.app`). It must match
     the whole origin, so look-alike domains don't get through.
3. After the first deploy, open `https://<service>.onrender.com/docs` to check it.

Render deploys each push to `main` once its CI checks pass.

**2. Frontend on Vercel**

1. Vercel → **Add New → Project** → import this repository.
2. Set **Root Directory** to `frontend`. Vercel reads [frontend/vercel.json](frontend/vercel.json)
   for the build and the single-page-app routing.
3. Add the environment variable `VITE_API_URL` = the Render URL (e.g.
   `https://vct-compbook-api.onrender.com`). The build fails without it, on purpose.
4. Deploy, then copy the site's URL back into `CORS_ORIGINS` on Render.

**3.** Put both URLs at the top of this README.

The pipeline workflow runs the migrations, so when a change adds one, run the workflow
(Actions → pipeline → nightly) once it is on `main`. For the comp model, that run also trains
the first one.

## Repository layout

```
backend/
  src/vct/pipeline/   vlrggapi -> Postgres: discover, sync, parse, validate, reparse
  src/vct/ml/         Elo, the comp value model and its evaluation
  src/vct/api/        FastAPI app, one router per page
  migrations/         Alembic migrations (raw SQL)
  tests/              pytest; saved real responses in tests/data
frontend/             React + TypeScript + Vite app
seed/                 hand-maintained CSVs: agent roles, player overrides, exclusions
docs/                 design document, backlog, screenshots
.github/workflows/    ci.yml (checks), pipeline.yml (scheduled sync)
render.yaml           Render Blueprint for the API
docker-compose.yml    local Postgres + vlrggapi
```

## Data & credits

- **Match data** comes from [vlr.gg](https://www.vlr.gg), the community Valorant esports
  site. All credit for the underlying results and statistics goes to vlr.gg and its
  contributors. The pipeline requests only completed matches it hasn't stored yet, each
  once, throttled to stay well within rate limits.
- **[vlrggapi](https://github.com/axsddlr/vlrggapi)** by axsddlr (MIT license) turns
  vlr.gg's pages into JSON. This project runs it self-hosted from a pinned commit.
- This project is not affiliated with vlr.gg or vlrggapi.

VCT CompBook isn't endorsed by Riot Games and doesn't reflect the views or opinions of
Riot Games or anyone officially involved in producing or managing Riot Games properties.
Riot Games, VALORANT, and all associated properties are trademarks or registered
trademarks of Riot Games, Inc.

## License

[MIT](LICENSE)
