import { useRef } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import AlbumArt from "@/components/AlbumArt.jsx";
import { Stars } from "@/components/Stars.jsx";

/** Album or song card: artwork, title, artist. Used in shelves and grids. */
export function ItemCard({ item, rank, className }) {
  return (
    <Link
      to={`/item/${item.item_id}`}
      className={cn(
        "group grid content-start gap-1.5 rounded-lg p-2 outline-none transition-colors hover:bg-secondary/70 focus-visible:ring-3 focus-visible:ring-ring/50",
        className
      )}
    >
      <div className="relative">
        <AlbumArt
          src={item.artwork_url}
          alt={item.title}
          size="fill"
          className="shadow-sm transition-shadow group-hover:shadow-md"
        />
        {rank && (
          <span className="absolute left-1.5 top-1.5 rounded-sm bg-background/90 px-1.5 text-xs font-bold tabular-nums text-primary shadow-sm">
            {rank}
          </span>
        )}
      </div>
      <span className="truncate text-sm font-semibold leading-tight">{item.title}</span>
      <span className="-mt-1 truncate text-xs text-muted-foreground">
        {item.item_type === "song" ? "Song" : "Album"} · {item.artist}
      </span>
      {item.review_count > 0 && (
        <span className="flex items-center gap-1 text-xs text-muted-foreground">
          <Stars value={item.avg_rating} size="xs" />
          {item.review_count}
        </span>
      )}
    </Link>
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
