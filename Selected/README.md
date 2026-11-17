# Replayd — Client-Server Architecture (Selected)

This folder holds the Client-Server implementation of Replayd, the architecture we selected. The React
client sends HTTP requests to the server. The server handles each request completely before it responds:
when a request needs work from several services, the service handling it calls the others directly, and
all of the work commits in one database transaction.

The user interface is the same as the Event-Driven build in [`../Unselected/`](../Unselected/), and so is
the HTTP API it uses. The only UI difference is that there is no Events page, because there is no event
router to monitor.

## Platform

| Tool    | Version used | Download                              |
| ------- | ------------ | ------------------------------------- |
| Python  | 3.12         | https://www.python.org/downloads/     |
| Node.js | 22 (20+ ok)  | https://nodejs.org/en/download        |

Backend: FastAPI, Uvicorn, httpx, SQLite (bundled with Python). Frontend: React 18, React Router, Vite, Tailwind CSS 4, shadcn/ui (Radix), lucide-react icons.

## Build and run

From this `Selected/` folder:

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

The tests cover the full request flows (sign-up, reviews, follows, the home feed, profiles and the Top 4),
the fact that every effect of a request is visible as soon as it returns, the rollback when one step of a
review fails, profile pictures, and the catalog preload and Home shelves (works offline, trending and
genre charts, top rated). They don't need network access.

### Configuration

| Variable                 | Default                 | Purpose                                              |
| ------------------------ | ----------------------- | ---------------------------------------------------- |
| `REPLAYD_DB`             | `backend/replayd_cs.db` | SQLite database file                                 |
| `REPLAYD_SECRET`         | generated on first run  | Key used to sign login tokens                        |
| `REPLAYD_PRELOAD_CHARTS` | `1`                     | Fetch Apple Music top charts on startup (`0` = off)  |
| `PORT`                   | `8000`                  | Server port                                          |

To reset all data, stop the server and delete `backend/replayd_cs.db`.

### Preloaded music and the Home page

These work the same as in the Event-Driven build. The Music Catalog loads the bundled classics from
`backend/app/data/seed_catalog.json` on startup, then fetches Apple Music's current top charts and per-genre
charts in the background, with retries. The Home page shelves come from `GET /api/catalog/home`, and
Search shows genre tiles from `GET /api/catalog/genres`.

## Architecture

### Components

All components run in one server process and share one SQLite database, with foreign keys between tables.

| Component             | Owns tables                                       | Calls directly                                              |
| --------------------- | ------------------------------------------------- | ----------------------------------------------------------- |
| Authentication        | `users`                                           | Profile (`create_profile`)                                  |
| User Profile          | `profiles`, `follows`, `profile_avatars`          | —                                                           |
| Rating & Review       | `reviews`                                         | Catalog (`ensure_item`, `record_rating`), Profile (`touch_activity`, `avatar_urls`) |
| Music Catalog         | `catalog_items`, `catalog_featured`               | iTunes Search API, Apple Music charts                       |
| Social Feed           | — (reads `reviews` and `follows`)                 | Profile (`avatar_urls`)                                     |

Connectors:
- **HTTP/JSON (request/response)**: React client → each service's REST routes. The response is sent
  only after all the work for the request is done.
- **Direct method calls**: service → service, inside the same request and transaction.
- **SQL**: services → the shared database. Services may join across tables they don't own when they
  only read, for example the feed joins `follows` with `reviews`.
- **HTTP**: Music Catalog → iTunes Search API and Apple Music top-charts feed.

### Request flow: submitting a review

1. The frontend sends `POST /api/reviews`.
2. In one transaction, the Review Service:
   - calls **Catalog** `ensure_item` so the reviewed item exists,
   - saves the review,
   - calls **Catalog** `record_rating`, which updates the item's average rating and review count,
   - calls **Profile** `touch_activity`, which updates the author's last-active time.
3. The transaction commits and the server responds with the saved review.

Nothing else needs updating. The author's review count and follower counts are counted from `reviews`
and `follows` when a profile is read. The home feed is a query over `follows` and `reviews`. Review cards
read the author's current name and picture through joins. So every follower sees the new review on their
next request.

If any step fails, the whole transaction rolls back and the request returns an error. No review is saved
without its stats.

### Request flow: changing a profile picture

1. The frontend crops the photo to a 256×256 JPEG and sends it to `PUT /api/profiles/me/avatar`.
2. The Profile Service checks the image type and size (max 512 KB) and stores it in `profile_avatars`.
3. Review and feed responses look up each author's picture through `ProfileService.avatar_urls`, so the
   new picture shows everywhere on the next request. There are no copies to update.

### Compared with the Event-Driven build

| | Client-Server (this folder) | Event-Driven (`../Unselected/`) |
| --- | --- | --- |
| Service-to-service | Direct method calls | Events through the Event Router only |
| Data | One shared, normalized database | Each service owns its tables and keeps copies of others' data |
| After a review is posted | Stats, counts and feeds are current when the request returns | Updated a moment later as subscribers process events |
| A failing step | The request fails and rolls back | The review is kept, and the failed delivery is retried |
| Adding a new reaction to reviews | Edit `ReviewService.submit` | Add a new subscriber, without changing the publisher |
| Debugging | Follow one call stack | Follow events across services (Events page) |

### Source layout

```
backend/
  run.py                    entry point (uvicorn)
  app/
    main.py                 wires the database and services together
    config.py, db.py        settings and SQLite access (write transactions use BEGIN IMMEDIATE)
    security.py             password hashing and signed tokens
    services/
      base.py               Service base class
      auth_service.py
      profile_service.py
      review_service.py
      catalog_service.py
      itunes_client.py      iTunes Search API and top-charts client
      genres.py             genres used for Home shelves and Browse tiles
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
    pages/                  Login, Home, Search, Genre, Item, Profile, Edit Profile
```
