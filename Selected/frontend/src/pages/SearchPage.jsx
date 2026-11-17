import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { ChevronRight, SearchX, Disc3 } from "lucide-react";
import { api } from "@/api.js";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import AlbumArt from "@/components/AlbumArt.jsx";
import { Skeleton } from "@/components/ui/skeleton";
import FilterChips from "@/components/FilterChips.jsx";
import GenreTile from "@/components/GenreTile.jsx";
import SearchBar from "@/components/SearchBar.jsx";
import { Stars } from "@/components/Stars.jsx";
import UserAvatar from "@/components/UserAvatar.jsx";
import { EmptyState, ErrorAlert, ListSkeleton } from "@/components/PageStates.jsx";

const TYPES = [
  { value: "all", label: "All" },
  { value: "album", label: "Albums" },
  { value: "song", label: "Songs" },
  { value: "users", label: "People" },
];

function ResultLink({ to, children }) {
  return (
    <Link to={to} className="group block rounded-xl outline-none focus-visible:ring-3 focus-visible:ring-ring/50">
      <Card size="sm" className="h-full transition-shadow group-hover:ring-primary/40">
        <CardContent className="flex items-center gap-3">
          {children}
          <ChevronRight className="ml-auto size-4 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5" />
        </CardContent>
      </Card>
    </Link>
  );
}

/** Shown before you search: colorful genre tiles, like Spotify's "Browse all". */
function BrowseGenres({ genres }) {
  if (genres && genres.length === 0) {
    return <EmptyState icon={Disc3}>Search the iTunes catalog for an album or song to rate.</EmptyState>;
  }
  return (
    <section className="grid gap-3" aria-label="Browse all">
      <h2 className="text-lg font-bold tracking-tight">Browse all</h2>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {genres === null
          ? Array.from({ length: 10 }, (_, i) => <Skeleton key={i} className="aspect-[16/10] rounded-lg" />)
          : genres.map((genre) => <GenreTile key={genre.slug} genre={genre} />)}
      </div>
    </section>
  );
}

export default function SearchPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") || "";
  const type = params.get("type") || "all";
  const [results, setResults] = useState(null);
  const [error, setError] = useState("");
  const [genres, setGenres] = useState(null);
  const browsing = !q && type !== "users";

  useEffect(() => {
    if (browsing && genres === null) api.genres().then(setGenres).catch(() => setGenres([]));
  }, [browsing, genres]);

  useEffect(() => {
    if (!q && type !== "users") {
      setResults(null);
      return;
    }
    let cancelled = false;
    setResults(undefined);
    setError("");
    (type === "users" ? api.listProfiles(q) : api.search(q, type))
      .then((data) => !cancelled && setResults(data))
      .catch((err) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [q, type]);

  const update = (next) => setParams({ q, type, ...next });

  return (
    <div className="grid gap-4">
      <SearchBar key={q} initial={q} onSearch={(term) => update({ q: term })} />
      <FilterChips options={TYPES} value={type} onChange={(value) => update({ type: value })} label="Result type" />

      {error && <ErrorAlert>{error}</ErrorAlert>}
      {results === undefined && <ListSkeleton rows={4} />}
      {browsing && <BrowseGenres genres={genres} />}
      {Array.isArray(results) && results.length === 0 && (
        <EmptyState icon={SearchX}>No results{q && <> for “{q}”</>}.</EmptyState>
      )}

      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {type === "users"
          ? results?.map((p) => (
              <ResultLink key={p.user_id} to={`/u/${p.username}`}>
                <UserAvatar name={p.username} src={p.avatar_url} />
                <div className="grid min-w-0 gap-0.5">
                  <span className="truncate font-semibold">{p.display_name || p.username}</span>
                  <span className="truncate text-xs text-muted-foreground">
                    @{p.username} · {p.followers_count} followers · {p.review_count} reviews
                  </span>
                </div>
              </ResultLink>
            ))
          : results?.map((item) => (
              <ResultLink key={item.item_id} to={`/item/${item.item_id}`}>
                <AlbumArt src={item.artwork_url} alt={item.title} />
                <div className="grid min-w-0 gap-1">
                  <span className="truncate font-semibold">{item.title}</span>
                  <span className="truncate text-muted-foreground">{item.artist}</span>
                  <span className="flex flex-wrap items-center gap-2 text-xs">
                    <Badge variant="secondary" className="capitalize">
                      {item.item_type}
                    </Badge>
                    {item.release_date && (
                      <span className="text-muted-foreground">{item.release_date.slice(0, 4)}</span>
                    )}
                    {item.review_count > 0 && (
                      <span className="flex items-center gap-1 text-muted-foreground">
                        <Stars value={item.avg_rating} size="xs" />({item.review_count})
                      </span>
                    )}
                  </span>
                </div>
              </ResultLink>
            ))}
      </div>
    </div>
  );
}
