import { useRef } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight, Loader2, Pause, Play } from "lucide-react";
import { cn } from "@/lib/utils";
import { usePlayer } from "@/player.jsx";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import AlbumArt from "@/components/AlbumArt.jsx";
import { Stars } from "@/components/Stars.jsx";

/** Round play button that appears over artwork on hover, like Spotify's. */
export function PlayOverlay({ item, className }) {
  const player = usePlayer();
  const active = player.isActive(item.item_id);
  const busy = player.loadingItemId === item.item_id;
  return (
    <button
      type="button"
      onClick={() => (active ? player.toggle() : player.playItem(item))}
      aria-label={active && player.playing ? `Pause ${item.title}` : `Play ${item.title}`}
      className={cn(
        "relative z-10 grid size-10 place-items-center rounded-full bg-primary text-primary-foreground shadow-lg outline-none transition-all hover:scale-105 focus-visible:ring-3 focus-visible:ring-ring/50",
        active ? "opacity-100" : "translate-y-1 opacity-0 group-hover:translate-y-0 group-hover:opacity-100 focus-visible:translate-y-0 focus-visible:opacity-100",
        className
      )}
    >
      {busy ? (
        <Loader2 className="size-4 animate-spin" />
      ) : active && player.playing ? (
        <Pause className="size-4 fill-current" />
      ) : (
        <Play className="size-4 translate-x-px fill-current" />
      )}
    </button>
  );
}

/** Album or song card: artwork, title, artist. The whole card opens the item; the button plays it. */
export function ItemCard({ item, rank, className }) {
  return (
    <div
      className={cn(
        "group relative grid content-start gap-1.5 rounded-lg p-2 transition-colors hover:bg-card hover:shadow-card dark:hover:bg-secondary/70 dark:hover:shadow-none has-[a:focus-visible]:ring-3 has-[a:focus-visible]:ring-ring/50",
        className
      )}
    >
      <div className="relative">
        <AlbumArt
          src={item.artwork_url}
          alt={item.title}
          size="fill"
          className="shadow-sm transition-[box-shadow,translate] duration-200 group-hover:-translate-y-0.5 group-hover:shadow-lg motion-reduce:transition-none"
        />
        {rank && (
          <span className="absolute left-1.5 top-1.5 rounded-sm bg-background/90 px-1.5 text-xs font-bold tabular-nums text-primary shadow-sm">
            {rank}
          </span>
        )}
        <PlayOverlay item={item} className="absolute right-2 bottom-2" />
      </div>
      {/* The link's ::after stretches over the whole card, so clicking anywhere opens the item. */}
      <Link
        to={`/item/${item.item_id}`}
        className="truncate text-sm font-semibold leading-tight outline-none after:absolute after:inset-0 after:rounded-lg"
      >
        {item.title}
      </Link>
      <span className="-mt-1 truncate text-xs text-muted-foreground">
        {item.item_type === "song" ? "Song" : "Album"} · {item.artist}
      </span>
      {item.review_count > 0 && (
        <span className="flex items-center gap-1 text-xs text-muted-foreground">
          <Stars value={item.avg_rating} size="xs" />
          {item.review_count}
        </span>
      )}
    </div>
  );
}

/**
 * Horizontally scrolling row of albums or songs (a "shelf"). `items === null` renders a loading state.
 * `link` adds a "Show all" link next to the title.
 */
export default function ItemShelf({ title, description, items, ranked = false, link }) {
  const scroller = useRef(null);
  if (Array.isArray(items) && items.length === 0) return null;

  const scroll = (direction) =>
    scroller.current?.scrollBy({ left: direction * scroller.current.clientWidth * 0.8, behavior: "smooth" });

  return (
    <section className="grid gap-1" aria-label={title}>
      <div className="flex items-end justify-between gap-2">
        <div className="grid">
          {link ? (
            <Link to={link} className="text-lg font-bold tracking-tight hover:underline">
              {title}
            </Link>
          ) : (
            <h2 className="text-lg font-bold tracking-tight">{title}</h2>
          )}
          {description && <p className="text-xs text-muted-foreground">{description}</p>}
        </div>
        <div className="flex items-center gap-1">
          {link && (
            <Link to={link} className="mr-1 text-sm font-semibold text-muted-foreground hover:text-foreground hover:underline">
              Show all
            </Link>
          )}
          <Button variant="ghost" size="icon-sm" className="hidden sm:inline-flex" aria-label={`Scroll ${title} left`} onClick={() => scroll(-1)}>
            <ChevronLeft />
          </Button>
          <Button variant="ghost" size="icon-sm" className="hidden sm:inline-flex" aria-label={`Scroll ${title} right`} onClick={() => scroll(1)}>
            <ChevronRight />
          </Button>
        </div>
      </div>
      <div
        ref={scroller}
        className="-mx-4 flex snap-x scroll-px-2 gap-1 overflow-x-auto px-2 pb-1 sm:-mx-6 sm:px-4 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        {items === null
          ? Array.from({ length: 6 }, (_, i) => (
              <div key={i} className="grid w-36 shrink-0 gap-1.5 p-2 sm:w-44">
                <Skeleton className="aspect-square w-full rounded-md" />
                <Skeleton className="h-3.5 w-3/4" />
                <Skeleton className="h-3 w-1/2" />
              </div>
            ))
          : items.map((item, i) => (
              <ItemCard key={item.item_id} item={item} rank={ranked ? i + 1 : null} className="w-36 shrink-0 snap-start sm:w-44" />
            ))}
      </div>
    </section>
  );
}
