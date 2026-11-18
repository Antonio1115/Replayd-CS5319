import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AudioLines, Check, Headphones, Inbox, ListMusic, Play, Radio, Star, Users, X } from "lucide-react";
import { api, timeAgo } from "@/api.js";
import { usePlayer } from "@/player.jsx";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import AlbumArt from "@/components/AlbumArt.jsx";
import FilterChips from "@/components/FilterChips.jsx";
import { Stars } from "@/components/Stars.jsx";
import UserAvatar from "@/components/UserAvatar.jsx";
import { EmptyState, ErrorAlert, ListSkeleton } from "@/components/PageStates.jsx";

const ACTION = {
  review: { Icon: Star, text: (a) => (a.body ? "reviewed" : "rated") },
  top4: { Icon: ListMusic, text: () => "added to their Top 4" },
  listen: { Icon: Headphones, text: () => "listened to" },
  scrobble: { Icon: Radio, text: () => "listened to" },
};

// Last.fm plays aren't Replayd catalog items, so they link to a search for the song instead.
const itemLink = (a) => (a.item_id ? `/item/${a.item_id}` : `/search?q=${encodeURIComponent(`${a.title} ${a.artist}`)}`);

/** Friends playing something right now on Last.fm (Spotify or anything else that scrobbles). */
function ListeningNow({ items }) {
  if (items.length === 0) return null;
  return (
    <section className="grid gap-2" aria-label="Listening now">
      <h2 className="flex items-center gap-1.5 font-semibold">
        <AudioLines className="size-4 animate-pulse text-primary" />
        Listening now
      </h2>
      <div className="-mx-4 flex gap-3 overflow-x-auto px-4 pb-1 sm:-mx-6 sm:px-6 [scrollbar-width:none]">
        {items.map((a) => (
          <Link
            key={a.id}
            to={itemLink(a)}
            className="flex w-64 shrink-0 items-center gap-3 rounded-xl border bg-card p-2 transition-colors hover:bg-secondary/70"
          >
            <div className="relative shrink-0">
              <AlbumArt src={a.artwork_url} alt={a.title} size="sm" />
              <span className="absolute -right-1.5 -bottom-1.5 rounded-full ring-2 ring-card">
                <UserAvatar name={a.username} src={a.avatar_url} size="xs" />
              </span>
            </div>
            <div className="grid min-w-0">
              <span className="truncate text-xs font-semibold text-primary">{a.username}</span>
              <span className="truncate text-sm font-medium">{a.title}</span>
              <span className="truncate text-xs text-muted-foreground">{a.artist}</span>
            </div>
          </Link>
        ))}
      </div>
    </section>
  );
}

function FindPeople({ children }) {
  return (
    <EmptyState icon={Users}>
      {children}{" "}
      <Link to="/search?type=users" className="font-medium text-primary hover:underline">
        Find people
      </Link>{" "}
      and send them a friend request.
    </EmptyState>
  );
}

function ActivityItem({ a }) {
  const player = usePlayer();
  const { Icon, text } = ACTION[a.kind];
  return (
    <Card size="sm">
      <CardContent className="flex gap-3">
        <Link to={`/u/${a.username}`} className="shrink-0">
          <UserAvatar name={a.username} src={a.avatar_url} size="sm" />
        </Link>
        <div className="grid min-w-0 flex-1 gap-1.5">
          <p className="text-sm">
            <Link to={`/u/${a.username}`} className="font-semibold hover:underline">
              {a.username}
            </Link>{" "}
            <span className="text-muted-foreground">
              <Icon className="mb-0.5 inline size-3.5" /> {text(a)}
            </span>
            <time className="ml-2 text-xs text-muted-foreground">{timeAgo(a.created_at)}</time>
            {a.kind === "scrobble" && <span className="ml-1 text-xs text-muted-foreground">· via Last.fm</span>}
          </p>
          <div className="flex items-center gap-3">
            <div className="group relative shrink-0">
              <Link to={itemLink(a)}>
                <AlbumArt src={a.artwork_url} alt={a.title} size="sm" />
              </Link>
              {a.kind === "listen" && (
                <button
                  type="button"
                  onClick={() => player.playItem(a)}
                  aria-label={`Play ${a.title}`}
                  className="absolute inset-0 grid place-items-center rounded-md bg-black/45 text-white opacity-0 transition-opacity group-hover:opacity-100 focus-visible:opacity-100"
                >
                  <Play className="size-4 fill-current" />
                </button>
              )}
            </div>
            <div className="grid min-w-0">
              <Link to={itemLink(a)} className="truncate font-medium hover:underline">
                {a.title}
              </Link>
              <span className="truncate text-xs text-muted-foreground">
                {a.artist}
                {(a.kind === "listen" || a.kind === "scrobble") && a.album_title && ` · ${a.album_title}`}
              </span>
              {a.kind === "review" && <Stars value={a.rating} size="xs" className="mt-0.5" />}
            </div>
          </div>
          {a.body && <p className="whitespace-pre-wrap break-words text-sm">{a.body}</p>}
        </div>
      </CardContent>
    </Card>
  );
}

function Person({ person, children }) {
  return (
    <Card size="sm">
      <CardContent className="flex items-center gap-3">
        <Link to={`/u/${person.username}`} className="flex min-w-0 flex-1 items-center gap-3">
          <UserAvatar name={person.username} src={person.avatar_url} />
          <div className="grid min-w-0">
            <span className="truncate font-semibold">{person.display_name || person.username}</span>
            <span className="truncate text-xs text-muted-foreground">@{person.username}</span>
          </div>
        </Link>
        {children}
      </CardContent>
    </Card>
  );
}

export default function FriendsPage() {
  const [tab, setTab] = useState("activity");
  const [activity, setActivity] = useState(null);
  const [friends, setFriends] = useState(null);
  const [requests, setRequests] = useState({ incoming: [], outgoing: [] });
  const [error, setError] = useState("");

  const load = useCallback(() => {
    setError("");
    return Promise.all([api.friendActivity(), api.friends(), api.friendRequests()])
      .then(([a, f, r]) => {
        setActivity(a);
        setFriends(f);
        setRequests(r);
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function respond(action, username) {
    try {
      await action(username);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  const tabs = [
    { value: "activity", label: "Activity" },
    { value: "friends", label: `Friends${friends?.length ? ` (${friends.length})` : ""}` },
    { value: "requests", label: `Requests${requests.incoming.length ? ` (${requests.incoming.length})` : ""}` },
  ];

  return (
    <div className="mx-auto grid w-full max-w-3xl gap-4">
      <div className="grid gap-1">
        <h1 className="text-2xl font-extrabold tracking-tight">Friends</h1>
        <p className="text-sm text-muted-foreground">
          See what your friends are rating, adding to their Top 4, and listening to, here and on Last.fm.
        </p>
      </div>
      <FilterChips options={tabs} value={tab} onChange={setTab} label="Show" />
      {error && <ErrorAlert>{error}</ErrorAlert>}

      {tab === "activity" &&
        (activity === null ? (
          <ListSkeleton rows={3} />
        ) : activity.length === 0 ? (
          <FindPeople>
            {friends?.length ? "Your friends haven't done anything yet." : "Add friends to see their activity here."}
          </FindPeople>
        ) : (
          <>
            <ListeningNow items={activity.filter((a) => a.kind === "now_playing")} />
            <div className="grid gap-3">
              {activity
                .filter((a) => a.kind !== "now_playing")
                .map((a) => (
                  <ActivityItem key={`${a.kind}-${a.id}`} a={a} />
                ))}
            </div>
          </>
        ))}

      {tab === "friends" &&
        (friends === null ? (
          <ListSkeleton rows={2} />
        ) : friends.length === 0 ? (
          <FindPeople>You don't have any friends on Replayd yet.</FindPeople>
        ) : (
          <div className="grid gap-3 sm:grid-cols-2">
            {friends.map((f) => (
              <Person key={f.user_id} person={f}>
                <span className="shrink-0 text-xs text-muted-foreground">since {timeAgo(f.accepted_at)}</span>
              </Person>
            ))}
          </div>
        ))}

      {tab === "requests" && (
        <div className="grid gap-5">
          <section className="grid gap-2">
            <h2 className="font-semibold">Received</h2>
            {requests.incoming.length === 0 ? (
              <EmptyState icon={Inbox}>No friend requests right now.</EmptyState>
            ) : (
              requests.incoming.map((p) => (
                <Person key={p.user_id} person={p}>
                  <Button size="sm" onClick={() => respond(api.acceptFriend, p.username)}>
                    <Check data-icon="inline-start" />
                    Accept
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => respond(api.removeFriend, p.username)}>
                    <X data-icon="inline-start" />
                    Decline
                  </Button>
                </Person>
              ))
            )}
          </section>
          <section className="grid gap-2">
            <h2 className="font-semibold">Sent</h2>
            {requests.outgoing.length === 0 ? (
              <p className="text-sm text-muted-foreground">You haven't sent any requests that are still waiting.</p>
            ) : (
              requests.outgoing.map((p) => (
                <Person key={p.user_id} person={p}>
                  <Badge variant="secondary">Pending</Badge>
                  <Button size="sm" variant="ghost" onClick={() => respond(api.removeFriend, p.username)}>
                    Cancel
                  </Button>
                </Person>
              ))
            )}
          </section>
        </div>
      )}
    </div>
  );
}
