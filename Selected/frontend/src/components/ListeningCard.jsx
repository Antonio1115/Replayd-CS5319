import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { AudioLines, Radio } from "lucide-react";
import { api, timeAgo } from "@/api.js";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import AlbumArt from "@/components/AlbumArt.jsx";

const searchLink = (t) => `/search?q=${encodeURIComponent(`${t.title} ${t.artist}`)}`;

/** A profile's Last.fm listening: what's playing now and recent plays. Shown to the user and their friends. */
export default function ListeningCard({ username, isMe }) {
  const [data, setData] = useState(null);

  useEffect(() => {
    let cancelled = false;
    setData(null);
    const load = () =>
      api
        .lastfmListening(username)
        .then((d) => !cancelled && setData(d))
        .catch(() => {});
    load();
    const timer = setInterval(load, 60000); // the server caches Last.fm for a minute, so match it
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [username]);

  if (!data) return null;
  if (!data.connected) {
    return isMe ? (
      <p className="text-sm text-muted-foreground">
        <Radio className="mb-0.5 inline size-4" />{" "}
        <Link to="/settings" className="font-medium text-primary hover:underline">
          Connect Last.fm
        </Link>{" "}
        to show friends what you're listening to.
      </p>
    ) : null;
  }
  if (!data.visible) return null;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          Listening
          {!data.shared && <Badge variant="outline">Only you can see this</Badge>}
        </CardTitle>
        <CardDescription>
          From{" "}
          <a
            href={`https://www.last.fm/user/${encodeURIComponent(data.lastfm_username)}`}
            target="_blank"
            rel="noreferrer"
            className="hover:underline"
          >
            Last.fm
          </a>
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        {data.error === "private" && (
          <p className="text-sm text-muted-foreground">
            This Last.fm account hides its recent listening. It can be made public in Last.fm's privacy settings.
          </p>
        )}
        {data.error === "unavailable" && <p className="text-sm text-muted-foreground">Last.fm isn't responding right now.</p>}
        {data.now_playing && (
          <Link
            to={searchLink(data.now_playing)}
            className="flex items-center gap-3 rounded-lg bg-secondary/70 p-2 transition-colors hover:bg-secondary"
          >
            <AlbumArt src={data.now_playing.artwork_url} alt={data.now_playing.title} size="sm" />
            <div className="grid min-w-0 flex-1">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-primary">
                <AudioLines className="size-3.5 animate-pulse" />
                Listening now
              </span>
              <span className="truncate font-medium">{data.now_playing.title}</span>
              <span className="truncate text-xs text-muted-foreground">{data.now_playing.artist}</span>
            </div>
          </Link>
        )}
        {data.recent.length > 0 && (
          <div className="-mx-2 grid">
            {data.recent.slice(0, 8).map((t, i) => (
              <Link
                key={`${t.played_at}-${i}`}
                to={searchLink(t)}
                className="flex items-center gap-3 rounded-md px-2 py-1.5 transition-colors hover:bg-secondary/70"
              >
                <AlbumArt src={t.artwork_url} alt={t.title} size="sm" className="size-10" />
                <div className="grid min-w-0 flex-1">
                  <span className="truncate text-sm font-medium">{t.title}</span>
                  <span className="truncate text-xs text-muted-foreground">
                    {t.artist}
                    {t.album && ` · ${t.album}`}
                  </span>
                </div>
                <time className="shrink-0 text-xs text-muted-foreground">{timeAgo(t.played_at)}</time>
              </Link>
            ))}
          </div>
        )}
        {!data.error && !data.now_playing && data.recent.length === 0 && (
          <p className="text-sm text-muted-foreground">Nothing played on Last.fm yet.</p>
        )}
      </CardContent>
    </Card>
  );
}
