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
review → catalog / profile / feed event flow, profile pictures, admin-only access to the monitor, album tracklists with previews, and the catalog preload and Home shelves (works offline, trending and genre charts,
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

### Preloaded music and the Home page

The catalog is never empty, even on a fresh database:

1. **Classics (offline).** On startup the Music Catalog loads `backend/app/data/seed_catalog.json`, a bundled
   list of 20 well-known albums and 12 songs with their iTunes ids and artwork.
2. **Charts (online).** Right after startup, in the background, it fetches Apple Music's current top 20
   albums and songs, plus the top 16 albums and songs in each of 10 genres (Pop, Hip-Hop, R&B / Soul,
   Rock, Alternative, Country, Dance & Electronic, Latin, Jazz, K-Pop). A failed request is retried up to
   3 times. If the charts can't be reached, the previous lists are kept. A genre with no chart falls back
   to matching items already in the catalog, so the app still works offline.

The Home page follows Spotify's layout: a greeting, filter chips (All / Albums / Songs / Reviews), a
"Jump back in" grid of items you reviewed recently, then horizontal shelves. The Catalog Service decides
which shelves appear and in what order (`GET /api/catalog/home`), and the page only draws them. That is
how Spotify assembles its Home on the server. The shelves are trending albums and songs, top rated on
Replayd, one shelf per genre (each with "Show all"), and the classics. Search, before you type anything,
shows colorful "Browse all" genre tiles (`GET /api/catalog/genres`), and each genre has its own page
(`/genre/<slug>`) with its top albums and songs.

### Listening to music

- **Album pages list every song.** Clicking an album shows its tracklist right under the header, with
  track numbers and lengths. Each song has a 30-second preview: click a row to play from that song, or
  press **Play Preview** to play the album from the start. Song titles open the song's own page.
- **Play buttons elsewhere.** Cards on Home and genre pages, and genre song lists, have play buttons too.
- **Player bar.** It keeps playing while you move between pages and has play/pause, skip, and seek.
- **Full songs.** **Open in Spotify** (Spotify's search for the song or album) and **Apple Music** links
  open the full music in those apps. Nobody needs an account with either for Replayd to work.

The previews stream straight from Apple to the browser. The Music Catalog only stores the preview links
(`GET /api/catalog/items/<id>/tracks`, cached for a week), and songs on a tracklist become catalog items
so they can be opened and reviewed.

In-app full-song playback through Spotify was tried and left out. Spotify only lets development apps
play full songs for up to 5 allowlisted Premium accounts, which doesn't work for a public app.

### Admin accounts and the Events monitor

The **Events** page is a developer view of the Event Router, so only admins can open it. Event payloads
include user activity such as follows and review text. Admin access is stored on each account (the
`is_admin` column in `users`). At login the Authentication Service reads it and puts it in the signed
token, so the monitor can check it without calling another service. Everyone else gets `403 Forbidden`
from `/api/events`.

For testing, the backend creates one admin account on first startup:

| Username        | Password        |
| --------------- | --------------- |
| `replayd_admin` | `replayd_admin` |

To give or remove admin access, run these from `backend/` with the venv active. They work whether or
not the server is running. The user must log out and back in for a change to take effect.

```bash
python -m app.manage make-admin <username>
python -m app.manage remove-admin <username>
python -m app.manage list-admins
```

In production you would not ship a default password. The first admin would be created with
`make-admin`, and admin tokens would expire quickly so that removing access takes effect right away.

## Architecture

### Components

| Component             | Owns tables                                              | Publishes                       | Subscribes to                                   |
| --------------------- | -------------------------------------------------------- | ------------------------------- | ----------------------------------------------- |
| Authentication        | `users`                                                  | `UserRegistered`                | —                                               |
| User Profile          | `profiles`, `follows`, `profile_avatars`                 | `UserFollowed`, `UserUnfollowed`, `ProfileUpdated` | `UserRegistered`, `ReviewSubmitted`, `ActivityCreated` |
| Rating & Review       | `reviews`, `review_authors`                              | `ReviewSubmitted`               | `ProfileUpdated`                                |
| Music Catalog         | `catalog_items`, `catalog_featured`, `catalog_tracks`    | —                               | `ReviewSubmitted`                               |
| Social Feed           | `feed_follow_graph`, `feed_author_activity`, `feed_items`, `feed_authors` | `ActivityCreated` | `ReviewSubmitted`, `UserFollowed`, `UserUnfollowed`, `ProfileUpdated` |
| Event Router          | `event_log`, `event_deliveries`                          | —                               | —                                               |

Connectors:
- **HTTP/JSON**: React frontend → each service's REST routes.
- **Event Router (async pub/sub)**: service → service. The only path between services.
- **SQL**: each service → its own tables. No service reads another service's tables.
- **HTTP**: Music Catalog → iTunes Search API and Apple Music top-charts feed.
- **Audio streams**: the browser plays previews directly from Apple. Audio never passes through Replayd.

### Event flow: submitting a review

1. The frontend sends `POST /api/reviews`.
2. The Review Service saves the review, publishes `ReviewSubmitted`, and responds right away.
3. The router delivers `ReviewSubmitted` to:
   - **Catalog**, which updates the item's average rating and review count.
   - **Profile**, which increments the author's review count.
   - **Feed**, which adds the review to every follower's feed and publishes `ActivityCreated`.
4. The router delivers `ActivityCreated` to **Profile**, which updates the author's last-active time.

### Event flow: changing a profile picture

1. The frontend crops the photo to a 256×256 JPEG and sends it to `PUT /api/profiles/me/avatar`.
2. The Profile Service checks the image type and size (max 512 KB), stores it in `profile_avatars`, and
   publishes `ProfileUpdated` with the new picture URL. Each URL includes a version, so browsers can cache
   pictures safely.
3. The **Review** and **Feed** services each save the URL in their own copy of author info
   (`review_authors`, `feed_authors`). Review cards then show pictures without asking the Profile Service.
   An older event never overwrites a newer one.

### Event Router guarantees

- **Persistence**: every event is written to `event_log` before dispatch.
- **No duplicates**: publishing an event id twice is ignored, and each (event, subscriber) pair is
  delivered once.
- **Failure isolation**: a failing subscriber is retried up to 3 times and recorded as `failed`, without
  blocking other subscribers or the original HTTP request.
- **Replay**: on startup, events not yet delivered to every current subscriber are queued again.

The **Events** page (`/events`, backed by `GET /api/events`, admins only) shows each event, its
subscribers, delivery status, and latency.

### Source layout

```
backend/
  run.py                    entry point (uvicorn)
  app/
    main.py                 wires the database, router, and services together
    config.py, db.py        settings and SQLite access
    security.py             password hashing and signed tokens (shared by all services)
    manage.py               admin commands (make-admin, remove-admin, list-admins)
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
    pages/                  Login, Home, Search, Genre, Item, Profile, Edit Profile, Events
```
