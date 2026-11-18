# Replayd — CS 5319 Final Project

Replayd is a music review app inspired by Letterboxd. Users rate and review songs and albums from the
iTunes catalog, follow other listeners, and browse their reviews in a home feed.

## Features

- Account sign-up and login
- Search for songs and albums (iTunes Search API)
- Spotify-style Home with trending, genre, and classics shelves, plus genre pages to browse
- Album tracklists with 30-second previews, plus Open in Spotify / Apple Music links for full songs
- 1–5 star ratings with written reviews
- Home page with recent reviews and a feed from people you follow
- Profiles with a profile picture, review history, a Top 4 albums display, and follower/following counts
- Mutual friends with a friend activity feed of reviews, Top 4 changes and played previews (Client-Server build)
- Last.fm connection to share what you're listening to, including on Spotify, with friends (Client-Server build)
- Privacy controls (private profiles, listening sharing, search visibility), data download and account deletion, secure cookie sessions, and a PostgreSQL deployment path (Client-Server build)

## Repository layout

The system is implemented twice, once for each candidate architecture:

| Folder                         | Architecture   |
| ------------------------------ | -------------- |
| [`Selected/`](Selected/)       | Client-Server  |
| [`Unselected/`](Unselected/)   | Event-Driven   |

Each folder is self-contained and has its own README with build and run instructions.

Both implementations use the same stack (React frontend, Python/FastAPI backend, SQLite) and the same
user-facing features, so the difference between them is the architecture. In the Client-Server design,
services handle each request directly. In the Event-Driven design, services communicate only through
a central event router.
