import { Link } from "react-router-dom";
import { AudioLines, Play } from "lucide-react";
import { cn } from "@/lib/utils";
import { formatTime, usePlayer } from "@/player.jsx";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";

/** An album's tracklist. Clicking a row plays from that track; each title opens the song's page. */
export default function TrackList({ albumId, tracks }) {
  const player = usePlayer();
  const playable = tracks.filter((t) => player.canPlay(t)).length;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Tracklist</CardTitle>
        <p className="text-xs text-muted-foreground">
          {tracks.length} songs ·{" "}
          {playable} with 30-second previews
        </p>
      </CardHeader>
      <CardContent className="-mx-2 grid">
        {tracks.map((track, i) => {
          const current = player.current?.item_id === track.item_id && player.sourceId === albumId;
          const canPlay = player.canPlay(track);
          return (
            <div
              key={track.item_id}
              className={cn(
                "group flex items-center gap-3 rounded-md px-2 py-1.5 transition-colors hover:bg-secondary/70",
                current && "bg-secondary/70"
              )}
            >
              <button
                type="button"
                disabled={!canPlay}
                onClick={() => player.playQueue(tracks, i, albumId)}
                aria-label={`Play ${track.title}`}
                className="grid w-6 shrink-0 place-items-center text-sm tabular-nums text-muted-foreground outline-none focus-visible:text-primary disabled:cursor-not-allowed"
              >
                {current && player.playing ? (
                  <AudioLines className="size-4 text-primary" />
                ) : (
                  <>
                    <span className={cn(canPlay && "group-hover:hidden", current && "text-primary")}>{track.track_number ?? i + 1}</span>
                    {canPlay && <Play className="hidden size-3.5 fill-current text-foreground group-hover:block" />}
                  </>
                )}
              </button>
              <div className="grid min-w-0 flex-1">
                <Link to={`/item/${track.item_id}`} className={cn("truncate font-medium hover:underline", current && "text-primary")}>
                  {track.title}
                </Link>
                {track.artist !== tracks[0]?.artist || !canPlay ? (
                  <span className="truncate text-xs text-muted-foreground">
                    {track.artist}
                    {!canPlay && " · no preview"}
                  </span>
                ) : null}
              </div>
              <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{formatTime(track.duration_ms)}</span>
            </div>
          );
        })}
      </CardContent>
    </Card>
  );
}
