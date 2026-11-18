# Replayd — Client-Server Architecture (Selected)

This folder holds the Client-Server implementation of Replayd, the architecture we selected. The React
client sends HTTP requests to the server. The server handles each request completely before it responds:
when a request needs work from several services, the service handling it calls the others directly, and
all of the work commits in one database transaction.

The user interface is the same as the Event-Driven build in [`../Unselected/`](../Unselected/), and so is
the HTTP API it uses. The one difference is the admin page: instead of an Events page (there is no event
router here), admins get a **Server Monitor** that shows every API request and how long the server took.

This build also has **friends, friend activity, and Last.fm listening**, which the Event-Driven build does not.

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
review fails, profile pictures, album tracklists with previews, friends and the friend activity feed, Last.fm sign-in and listening (with a fake Last.fm), admin accounts and the Server Monitor,
and the catalog preload and Home shelves (works offline, trending and genre charts, top rated). They
don't need network access.

### Configuration

| Variable                 | Default                 | Purpose                                              |
| ------------------------ | ----------------------- | ---------------------------------------------------- |
| `REPLAYD_DB`             | `backend/replayd_cs.db` | SQLite database file                                 |
| `REPLAYD_SECRET`         | generated on first run  | Key used to sign login tokens                        |
| `REPLAYD_PRELOAD_CHARTS` | `1`                     | Fetch Apple Music top charts on startup (`0` = off)  |
| `PORT`                   | `8000`                  | Server port                                          |
| `LASTFM_API_KEY`         | empty                   | Last.fm API key, for listening activity (optional)   |
| `LASTFM_SHARED_SECRET`   | empty                   | Last.fm shared secret (optional, keep private)       |

To reset all data, stop the server and delete `backend/replayd_cs.db`.

Any of these settings can also go in `backend/.env` (one `NAME=value` per line, see
`backend/.env.example`). The file is git-ignored and read on startup; values set in the terminal win.

### Listening to music

Same as the Event-Driven build. Album pages list every song right under the header, each with a
30-second iTunes preview: click a row to play from that song, or press **Play Preview**. Cards and genre
song lists have play buttons too, and a player bar keeps playing while you move between pages.
**Open in Spotify** and **Apple Music** links open the full music in those apps.

The previews stream straight from Apple to the browser. The Music Catalog only stores the preview links
(`GET /api/catalog/items/<id>/tracks`, cached for a week). Fetching a tracklist saves the album and its
songs as catalog items in the same transaction, so every song can be opened and reviewed.

### Friends and activity

Friends are mutual, separate from follows. On someone's profile, **Add Friend** sends a request; they
accept or decline it on the **Friends** page (or on your profile). If two people send each other a
request, they become friends right away. Either person can unfriend at any time. Profiles show a friend
count.

The **Friends** page has three tabs:

- **Activity**: what your friends did, newest first. That includes their reviews and ratings, albums they
  added to their Top 4, and song previews they played. Only friends see this activity.
- **Friends**: everyone you're friends with.
- **Requests**: requests you've received (Accept / Decline) and sent (Cancel).

How it works in this architecture:

- The **Friend** service owns `friendships`, one row per pair of users (smaller id first, so a pair is
  stored once), either `pending` or `accepted`. Declining, cancelling and unfriending delete the row.
- The **Activity** service owns `activity`, which holds Top 4 additions and played previews. The Profile
  service calls `ActivityService.record` directly when a profile save adds a new Top 4 album, inside the
  same transaction. The player calls `POST /api/activity/listens` when a logged-in user starts a preview,
  and replays of the same song within 30 minutes are skipped.
- The activity feed (`GET /api/friends/activity`) is one query: friends' rows from `reviews` plus their
  rows from `activity`, newest first. Nothing is copied, so a new review or listen shows up on a friend's
  next request, and unfriending hides it right away.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/friends` | Your friends |
| `GET /api/friends/requests` | Requests received and sent |
| `GET /api/friends/activity` | Your friends' activity feed |
| `POST /api/friends/{username}` | Send a request (accepts theirs if they already sent one) |
| `POST /api/friends/{username}/accept` | Accept a request |
| `DELETE /api/friends/{username}` | Unfriend, cancel, or decline |
| `POST /api/activity/listens` | Record a played preview |

### Listening activity from Last.fm

Users can connect a Last.fm account in **Settings**. Last.fm records ("scrobbles") what they play in
other apps, including Spotify once they turn on Spotify scrobbling in Last.fm's settings. Replayd then
shows:

- a **Listening** card on their profile: what's playing right now and recent plays,
- a **Listening now** strip and "via Last.fm" plays in their friends' **Friends → Activity** feed.

Only the user and their friends can see it, and **Share my listening with friends** turns it off without
disconnecting. Last.fm plays link to a Replayd search for the song, so friends can open and rate it.

Why Last.fm and not Spotify directly: Spotify's API now limits development apps to 5 allowlisted users
whose owner has Premium. Last.fm's API is free, has no user cap, and receives Spotify plays through its
own partnership with Spotify.

#### Turning it on

1. Create a free API account at https://www.last.fm/api/account/create. Use
   `http://127.0.0.1:8000/api/lastfm/callback` as the callback URL.
2. Copy `backend/.env.example` to `backend/.env` and fill in the key and secret:

   ```
   LASTFM_API_KEY=your api key
   LASTFM_SHARED_SECRET=your shared secret
   ```

   The server reads `backend/.env` on startup. The file is git-ignored, so the secret never gets
   committed. (Setting the same variables in the terminal also works, and takes priority over the file.)
   Restart the server after changing it.

3. In Replayd, open **Settings → Last.fm → Connect Last.fm** and approve access on Last.fm.

Without the keys, everything else works and the Settings card says Last.fm isn't set up.

#### How it works

- **Sign-in** uses Last.fm's web authentication. Replayd sends the user to `last.fm/api/auth` with a
  signed `state` that identifies them. Last.fm sends them back to `/api/lastfm/callback` with a one-time
  token, and the server exchanges it for a session with `auth.getSession`, signed with the shared secret
  (which never leaves the server). Connecting this way proves the Last.fm account belongs to the user.
- The **Last.fm service** owns `lastfm_links` (user, Last.fm username, sharing switch). Listening isn't
  stored. It's fetched from Last.fm's `user.getRecentTracks` when a request needs it and cached in memory
  for a minute per account, which keeps Replayd well within Last.fm's rate guidance.
- The **Friend service** calls `LastfmService.listening_for` directly while it builds the activity feed,
  and merges friends' plays (up to 10 each, plus anything playing now) with reviews, Top 4 additions and
  previews by time.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/lastfm/status` | Whether Last.fm is set up and connected |
| `POST /api/lastfm/connect` | Start sign-in (returns the Last.fm URL) |
| `GET /api/lastfm/callback` | Where Last.fm sends the user back |
| `PUT /api/lastfm/me` | Turn sharing on or off |
| `DELETE /api/lastfm` | Disconnect |
| `GET /api/lastfm/listening/{username}` | Now playing and recent plays (the user and friends only) |

### Admin accounts and the Server Monitor

The **Monitor** page (`/monitor`) is for admins. A small middleware times every `/api` request and keeps
the most recent 500 in memory: the route, which service handled it, the status, the user, and the time
taken. The page shows per-endpoint counts, average, 95th-percentile and maximum times, and the latest
requests (`GET /api/monitor/stats`, `GET /api/monitor/requests`). Everyone else gets `403 Forbidden`.
Because each request does all of its work before responding, these timings show the full cost of an
action. For example, `POST /api/reviews` includes saving the review and updating the album's stats.

For testing, the backend creates one admin account on first startup:

| Username        | Password        |
| --------------- | --------------- |
| `replayd_admin` | `replayd_admin` |

Admin access is stored on each account (the `is_admin` column in `users`) and read at login into the
signed token. To give or remove it, run these from `backend/` with the venv active. The user must log out
and back in for a change to take effect.

```bash
python -m app.manage make-admin <username>
python -m app.manage remove-admin <username>
python -m app.manage list-admins
```

In production you would not ship a default password. The first admin would be created with
`make-admin`.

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
| Authentication        | `users` (including `is_admin`)                    | Profile (`create_profile`)                                  |
| User Profile          | `profiles`, `follows`, `profile_avatars`          | Activity (`record`, for new Top 4 albums)                   |
| Rating & Review       | `reviews`                                         | Catalog (`ensure_item`, `record_rating`), Profile (`touch_activity`, `avatar_urls`) |
| Music Catalog         | `catalog_items`, `catalog_featured`, `catalog_tracks` | iTunes Search API, Apple Music charts                       |
| Social Feed           | — (reads `reviews` and `follows`)                 | Profile (`avatar_urls`)                                     |
| Friends               | `friendships`                                     | Profile (`user_id`, `avatar_urls`), Last.fm (`listening_for`); reads `reviews`, `activity` |
| Last.fm               | `lastfm_links`                                    | Last.fm API (sign-in, recent tracks); reads `friendships`   |
| Activity              | `activity`                                        | Catalog (`ensure_item`)                                     |

Connectors:
- **HTTP/JSON (request/response)**: React client → each service's REST routes. The response is sent
  only after all the work for the request is done.
- **Direct method calls**: service → service, inside the same request and transaction.
- **SQL**: services → the shared database. Services may join across tables they don't own when they
  only read, for example the feed joins `follows` with `reviews`.
- **HTTP**: Music Catalog → iTunes Search API and Apple Music top-charts feed.
- **Audio streams**: the browser plays previews directly from Apple. Audio never passes through the server.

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
| Debugging | Follow one call stack (Server Monitor page) | Follow events across services (Events page) |

### Source layout

```
backend/
  run.py                    entry point (uvicorn)
  app/
    main.py                 wires the database and services together
    config.py, db.py        settings and SQLite access (write transactions use BEGIN IMMEDIATE)
    security.py             password hashing and signed tokens
    monitor.py              request timing middleware and /api/monitor routes (Server Monitor)
    manage.py               admin commands (make-admin, remove-admin, list-admins)
    services/
      base.py               Service base class
      auth_service.py
      profile_service.py
      review_service.py
      catalog_service.py
      itunes_client.py      iTunes Search API and top-charts client
      genres.py             genres used for Home shelves and Browse tiles
      feed_service.py
      friend_service.py     friend requests, friendships, and the friend activity feed
      activity_service.py   Top 4 additions and played previews, shown to friends
      lastfm_client.py      Last.fm API client (sign-in, recent tracks)
      lastfm_service.py     Last.fm connections and friends' listening
    data/
      seed_catalog.json     bundled albums and songs loaded on startup
  tests/
frontend/
  src/
    api.js, auth.jsx        API client and login state
    index.css               Tailwind entry and shadcn theme (Replayd purple palette)
    components/ui/          shadcn/ui components (generated by the shadcn CLI)
    components/             app components built on shadcn (review card, stars, nav…)
    player.jsx              preview player shared by every page
    pages/                  Login, Home, Search, Genre, Item, Profile, Edit Profile, Friends, Monitor
```
