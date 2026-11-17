import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Disc3 } from "lucide-react";
import { api } from "@/api.js";
import { Skeleton } from "@/components/ui/skeleton";
import AlbumArt from "@/components/AlbumArt.jsx";
import FilterChips from "@/components/FilterChips.jsx";
import { ItemCard } from "@/components/ItemShelf.jsx";
import { Stars } from "@/components/Stars.jsx";
import { EmptyState, ErrorAlert } from "@/components/PageStates.jsx";

const VIEWS = [
  { value: "albums", label: "Albums" },
  { value: "songs", label: "Songs" },
];

function SongRow({ song, rank }) {
  return (
    <Link
      to={`/item/${song.item_id}`}
      className="group flex items-center gap-3 rounded-md px-2 py-1.5 outline-none transition-colors hover:bg-secondary/70 focus-visible:ring-3 focus-visible:ring-ring/50"
    >
      <span className="w-6 shrink-0 text-right text-sm tabular-nums text-muted-foreground">{rank}</span>
      <AlbumArt src={song.artwork_url} alt={song.title} size="sm" />
      <div className="grid min-w-0 flex-1">
        <span className="truncate font-medium">{song.title}</span>
        <span className="truncate text-xs text-muted-foreground">{song.artist}</span>
      </div>
      <span className="hidden min-w-0 flex-1 truncate text-sm text-muted-foreground md:block">{song.album_title}</span>
      {song.review_count > 0 && <Stars value={song.avg_rating} size="xs" className="shrink-0" />}
    </Link>
  );
}

export default function GenrePage() {
  const { slug } = useParams();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [view, setView] = useState("albums");

  useEffect(() => {
    let cancelled = false;
    setData(null);
    setError("");
    api
      .genre(slug)
      .then((d) => !cancelled && setData(d))
      .catch((err) => !cancelled && setError(err.status === 404 ? "Genre not found." : err.message));
    return () => {
      cancelled = true;
    };
  }, [slug]);

  if (error) return <ErrorAlert>{error}</ErrorAlert>;

  const hue = data?.genre.hue ?? 295;
  const items = data?.[view] ?? [];

  return (
    <div className="grid gap-5">
      <header
        className="-mx-4 -mt-4 grid gap-1 px-4 pt-10 pb-6 text-white sm:-mx-6 sm:px-6 md:-mt-6 md:rounded-b-2xl"
        style={{ background: `linear-gradient(160deg, oklch(0.55 0.17 ${hue}), oklch(0.35 0.12 ${hue + 20}))` }}
      >
        <span className="text-xs font-semibold tracking-wider uppercase opacity-80">Genre</span>
        {data ? (
          <h1 className="text-4xl font-black tracking-tight sm:text-5xl">{data.genre.name}</h1>
        ) : (
          <Skeleton className="h-12 w-48 bg-white/20" />
        )}
        <p className="text-sm opacity-80">Top albums and songs in the US right now</p>
      </header>

      <FilterChips options={VIEWS} value={view} onChange={setView} label="Show" />

      {!data && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
          {Array.from({ length: 10 }, (_, i) => (
            <div key={i} className="grid gap-1.5 p-2">
              <Skeleton className="aspect-square w-full rounded-md" />
              <Skeleton className="h-3.5 w-3/4" />
            </div>
          ))}
        </div>
      )}
      {data && items.length === 0 && (
        <EmptyState icon={Disc3}>Nothing here yet. The charts load shortly after the server starts.</EmptyState>
      )}
      {data && view === "albums" && (
        <div className="-mx-2 grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5">
          {items.map((item, i) => (
            <ItemCard key={item.item_id} item={item} rank={i + 1} />
          ))}
        </div>
      )}
      {data && view === "songs" && (
        <div className="-mx-2 grid">
          {items.map((song, i) => (
            <SongRow key={song.item_id} song={song} rank={i + 1} />
          ))}
        </div>
      )}
    </div>
  );
}
