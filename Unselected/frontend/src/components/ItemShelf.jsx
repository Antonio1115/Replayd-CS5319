import { useRef } from "react";
import { Link } from "react-router-dom";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import AlbumArt from "@/components/AlbumArt.jsx";
import { Stars } from "@/components/Stars.jsx";

function ShelfTile({ item, rank }) {
  return (
    <Link
      to={`/item/${item.item_id}`}
      className="group grid w-32 shrink-0 snap-start content-start gap-1.5 rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50 sm:w-36"
    >
      <div className="relative">
        <AlbumArt
          src={item.artwork_url}
          alt={item.title}
          size="fill"
          className="transition group-hover:brightness-90 group-hover:ring-2 group-hover:ring-primary"
        />
        {rank && (
          <span className="absolute left-1.5 top-1.5 rounded-sm bg-background/90 px-1.5 text-xs font-bold tabular-nums text-primary shadow-sm">
            {rank}
          </span>
        )}
      </div>
      <span className="truncate text-sm font-semibold leading-tight group-hover:text-primary">{item.title}</span>
      <span className="-mt-1 truncate text-xs text-muted-foreground">{item.artist}</span>
      {item.review_count > 0 && (
        <span className="flex items-center gap-1 text-xs text-muted-foreground">
          <Stars value={item.avg_rating} size="xs" />
          {item.review_count}
        </span>
      )}
    </Link>
  );
}

/** Horizontally scrolling row of albums or songs. `items === null` renders a loading state. */
export default function ItemShelf({ title, description, items, ranked = false }) {
  const scroller = useRef(null);
  if (Array.isArray(items) && items.length === 0) return null;

  const scroll = (direction) =>
    scroller.current?.scrollBy({ left: direction * scroller.current.clientWidth * 0.8, behavior: "smooth" });

  return (
    <section className="grid gap-2" aria-label={title}>
      <div className="flex items-end justify-between gap-2">
        <div className="grid">
          <h2 className="text-base font-semibold">{title}</h2>
          {description && <p className="text-xs text-muted-foreground">{description}</p>}
        </div>
        <div className="hidden gap-1 sm:flex">
          <Button variant="ghost" size="icon-sm" aria-label={`Scroll ${title} left`} onClick={() => scroll(-1)}>
            <ChevronLeft />
          </Button>
          <Button variant="ghost" size="icon-sm" aria-label={`Scroll ${title} right`} onClick={() => scroll(1)}>
            <ChevronRight />
          </Button>
        </div>
      </div>
      <div
        ref={scroller}
        className="-mx-4 flex snap-x scroll-px-4 gap-3 overflow-x-auto px-4 pb-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
      >
        {items === null
          ? Array.from({ length: 6 }, (_, i) => (
              <div key={i} className="grid w-32 shrink-0 gap-1.5 sm:w-36">
                <Skeleton className="aspect-square w-full rounded-md" />
                <Skeleton className="h-3.5 w-3/4" />
                <Skeleton className="h-3 w-1/2" />
              </div>
            ))
          : items.map((item, i) => <ShelfTile key={item.item_id} item={item} rank={ranked ? i + 1 : null} />)}
      </div>
    </section>
  );
}
