import { Link } from "react-router-dom";
import { ExternalLink, Loader2, Pause, Play, SkipBack, SkipForward, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { spotifySearchUrl } from "@/lib/spotify.js";
import { formatTime, usePlayer } from "@/player.jsx";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import AlbumArt from "@/components/AlbumArt.jsx";

function Progress({ position, duration, onSeek }) {
  const percent = duration ? Math.min(100, (position / duration) * 100) : 0;
  return (
    <div className="flex w-full items-center gap-2 text-[11px] tabular-nums text-muted-foreground">
      <span className="w-8 text-right">{formatTime(position)}</span>
      <input
        type="range"
        min={0}
        max={duration || 1}
        value={Math.min(position, duration || 1)}
        onChange={(e) => onSeek(Number(e.target.value))}
        aria-label="Seek"
        className="h-1 flex-1 cursor-pointer accent-primary"
        style={{ background: `linear-gradient(to right, var(--primary) ${percent}%, var(--muted) ${percent}%)` }}
      />
      <span className="w-8">{formatTime(duration)}</span>
    </div>
  );
}

/** "Now playing" bar. Sits above the phone tab bar, and at the bottom of the window on desktop. */
export default function PlayerBar() {
  const p = usePlayer();
  const track = p.current;
  if (!track && !p.notice) return null;

  return (
    <div className="fixed inset-x-0 bottom-14 z-30 border-t bg-card/95 shadow-[0_-4px_16px_-8px_rgb(0_0_0/0.15)] backdrop-blur md:bottom-0">
      {p.notice && (
        <div className="flex items-center justify-between gap-2 bg-warning px-4 py-1 text-xs text-warning-foreground">
          <span>{p.notice}</span>
          <button type="button" onClick={p.dismissNotice} aria-label="Dismiss" className="shrink-0">
            <X className="size-3.5" />
          </button>
        </div>
      )}
      {track && (
        <div className="mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 gap-y-1 px-4 py-2 sm:px-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)_minmax(0,1fr)]">
          <div className="flex min-w-0 items-center gap-3">
            <AlbumArt src={track.artwork_url} alt={track.title} size="sm" />
            <div className="grid min-w-0">
              <Link to={`/item/${track.item_id}`} className="truncate text-sm font-semibold hover:underline">
                {track.title}
              </Link>
              <span className="flex min-w-0 items-center gap-1.5 text-xs text-muted-foreground">
                <span className="truncate">{track.artist}</span>
                <Badge variant="secondary" className="h-4 shrink-0 px-1.5 text-[10px]">
                  Preview
                </Badge>
              </span>
            </div>
          </div>

          <div className="grid justify-items-center gap-0.5">
            <div className="flex items-center gap-1">
              <Button variant="ghost" size="icon-sm" onClick={p.prev} aria-label="Previous" className="hidden sm:inline-flex">
                <SkipBack />
              </Button>
              <Button size="icon" className="rounded-full" onClick={p.toggle} aria-label={p.playing ? "Pause" : "Play"}>
                {p.loading ? <Loader2 className="animate-spin" /> : p.playing ? <Pause /> : <Play className="translate-x-px" />}
              </Button>
              <Button variant="ghost" size="icon-sm" onClick={p.next} aria-label="Next" disabled={!p.hasNext}>
                <SkipForward />
              </Button>
              <Button variant="ghost" size="icon-sm" onClick={p.close} aria-label="Close player" className="md:hidden">
                <X />
              </Button>
            </div>
            <div className="hidden w-full md:block">
              <Progress position={p.position} duration={p.duration} onSeek={p.seek} />
            </div>
          </div>

          <div className="hidden items-center justify-end gap-2 md:flex">
            <Button asChild variant="ghost" size="sm">
              <a href={spotifySearchUrl(track.title, track.artist)} target="_blank" rel="noreferrer" title="Listen to the full song on Spotify">
                <ExternalLink data-icon="inline-start" />
                Spotify
              </a>
            </Button>
            <Button variant="ghost" size="icon-sm" onClick={p.close} aria-label="Close player">
              <X />
            </Button>
          </div>

          <div className={cn("col-span-2 md:hidden")}>
            <Progress position={p.position} duration={p.duration} onSeek={p.seek} />
          </div>
        </div>
      )}
    </div>
  );
}
