# Replayd — Event-Driven Architecture (Unselected)

This folder holds the Event-Driven implementation of Replayd. All service-to-service communication goes
through a central **Event Router**. Services never call each other directly.

## Platform

| Tool    | Version used | Download                              |
| ------- | ------------ | ------------------------------------- |
| Python  | 3.12         | https://www.python.org/downloads/     |
| Node.js | 22 (20+ ok)  | https://nodejs.org/en/download        |

Backend: FastAPI, Uvicorn, httpx, SQLite (bundled with Python). Frontend: React 18, React Router, Vite, Tailwind CSS 4, shadcn/ui (Radix), lucide-react icons.

## Build and run

From this `Unselected/` folder:

```bash
cd frontend
npm install
npm run build
```

```bash
cd ../backend
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
.venv/Scripts/python run.py
```

On macOS/Linux use `.venv/bin/python` instead of `.venv/Scripts/python`.

Open http://127.0.0.1:8000. The backend serves both the built frontend and the API. Interactive API docs
are at http://127.0.0.1:8000/docs.

For frontend development with hot reload, keep the backend running and run `npm run dev` in `frontend/`,
then open http://localhost:5173 (API calls are proxied to port 8000).

### Tests

```bash
cd backend
.venv/Scripts/python -m pytest
```

The tests cover the router (duplicate suppression, failure isolation, replay after restart), the full
review → catalog / profile / feed event flow, and the catalog preload (works offline, trending charts,
top rated). They don't need network access.

### Configuration

| Variable                 | Default                  | Purpose                                              |
| ------------------------ | ------------------------ | ---------------------------------------------------- |
| `REPLAYD_DB`             | `backend/replayd_eda.db` | SQLite database file                                 |
| `REPLAYD_SECRET`         | generated on first run   | Key used to sign login tokens                        |
| `REPLAYD_EVENT_DELAY_MS` | `0`                      | Delay before dispatching each event (demo only)      |
| `REPLAYD_PRELOAD_CHARTS` | `1`                      | Fetch Apple Music top charts on startup (`0` = off)  |
| `PORT`                   | `8000`                   | Server port                                          |

Setting `REPLAYD_EVENT_DELAY_MS=500` makes eventual consistency visible: a submitted review appears
immediately, but the album's average rating updates a moment later.

To reset all data, stop the server and delete `backend/replayd_eda.db`.

### Preloaded music

The catalog is never empty, even on a fresh database:

1. **Classics (offline).** On startup the Music Catalog loads `backend/app/data/seed_catalog.json`, a bundled
   list of 20 well-known albums and 12 songs with their iTunes ids and artwork.
2. **Trending (online).** Right after startup, in the background, it fetches Apple Music's current top
   20 albums and songs. A failed request is retried up to 3 times. If the charts can't be reached, the
   previous trending lists are kept and the app still works.

The Home page shows trending albums and the top rated items on Replayd. The Search page, before you type
anything, shows all four lists. Album pages show other albums by the same artist.

## Architecture

### Components

| Component             | Owns tables                                              | Publishes                       | Subscribes to                                   |
| --------------------- | -------------------------------------------------------- | ------------------------------- | ----------------------------------------------- |
| Authentication        | `users`                                                  | `UserRegistered`                | —                                               |
| User Profile          | `profiles`, `follows`                                    | `UserFollowed`, `UserUnfollowed`| `UserRegistered`, `ReviewSubmitted`, `ActivityCreated` |
| Rating & Review       | `reviews`                                                | `ReviewSubmitted`               | —                                               |
| Music Catalog         | `catalog_items`, `catalog_featured`                      | —                               | `ReviewSubmitted`                               |
| Social Feed           | `feed_follow_graph`, `feed_author_activity`, `feed_items`| `ActivityCreated`               | `ReviewSubmitted`, `UserFollowed`, `UserUnfollowed` |
| Event Router          | `event_log`, `event_deliveries`                          | —                               | —                                               |

Connectors:
- **HTTP/JSON**: React frontend → each service's REST routes.
- **Event Router (async pub/sub)**: service → service. The only path between services.
- **SQL**: each service → its own tables. No service reads another service's tables.
- **HTTP**: Music Catalog → iTunes Search API and Apple Music top-charts feed.

### Event flow: submitting a review

1. The frontend sends `POST /api/reviews`.
2. The Review Service saves the review, publishes `ReviewSubmitted`, and responds right away.
3. The router delivers `ReviewSubmitted` to:
   - **Catalog**, which updates the item's average rating and review count.
   - **Profile**, which increments the author's review count.
   - **Feed**, which adds the review to every follower's feed and publishes `ActivityCreated`.
4. The router delivers `ActivityCreated` to **Profile**, which updates the author's last-active time.

### Event Router guarantees

- **Persistence**: every event is written to `event_log` before dispatch.
- **No duplicates**: publishing an event id twice is ignored, and each (event, subscriber) pair is
  delivered once.
- **Failure isolation**: a failing subscriber is retried up to 3 times and recorded as `failed`, without
  blocking other subscribers or the original HTTP request.
- **Replay**: on startup, events not yet delivered to every current subscriber are queued again.

The **Events** tab in the UI (`/events`, backed by `GET /api/events`) shows each event, its subscribers,
delivery status, and latency.

### Source layout

```
backend/
  run.py                    entry point (uvicorn)
  app/
    main.py                 wires the database, router, and services together
    config.py, db.py        settings and SQLite access
    security.py             password hashing and signed tokens (shared by all services)
    events/
      event.py              Event and EventType definitions
      router.py             EventRouter
      monitor_api.py        /api/events routes
    services/
      base.py               Service base class (emit / subscribe)
      auth_service.py
      profile_service.py
      review_service.py
      catalog_service.py
      itunes_client.py      iTunes Search API and top-charts client
      feed_service.py
    data/
      seed_catalog.json     bundled albums and songs loaded on startup
  tests/
frontend/
  src/
    api.js, auth.jsx        API client and login state
    index.css               Tailwind entry and shadcn theme (Replayd purple palette)
    components/ui/          shadcn/ui components (generated by the shadcn CLI)
    components/             app components built on shadcn (review card, stars, nav…)
    pages/                  Login, Home, Search, Item, Profile, Edit Profile, Events
```
