import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Disc3, Users } from "lucide-react";
import { api } from "@/api.js";
import { useAuth } from "@/auth.jsx";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import AlbumArt from "@/components/AlbumArt.jsx";
import FilterChips from "@/components/FilterChips.jsx";
import ItemShelf from "@/components/ItemShelf.jsx";
import ReviewCard from "@/components/ReviewCard.jsx";
import SearchBar from "@/components/SearchBar.jsx";
import { EmptyState, ErrorAlert, ListSkeleton } from "@/components/PageStates.jsx";

const FILTERS = [
  { value: "all", label: "All" },
  { value: "album", label: "Albums" },
  { value: "song", label: "Songs" },
  { value: "reviews", label: "Reviews" },
];

// On the "All" view, the community reviews block goes after this many shelves.
const REVIEWS_AFTER = 3;

function greeting() {
  const hour = new Date().getHours();
  if (hour < 5) return "Good evening";
  if (hour < 12) return "Good morning";
  if (hour < 18) return "Good afternoon";
  return "Good evening";
}

/** Compact tiles for things you reviewed recently, like Spotify's shortcuts grid. */
function JumpBackIn({ username }) {
  const [items, setItems] = useState([]);

  useEffect(() => {
    let cancelled = false;
    api
      .userReviews(username)
      .then((reviews) => {
        const seen = new Set();
        const unique = reviews.filter((r) => !seen.has(r.item_id) && seen.add(r.item_id));
        if (!cancelled) setItems(unique.slice(0, 8));
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [username]);

  if (items.length === 0) return null;
  return (
    <section className="grid gap-2" aria-label="Jump back in">
      <h2 className="text-lg font-bold tracking-tight">Jump back in</h2>
      <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
        {items.map((review) => (
          <Link
            key={review.item_id}
            to={`/item/${review.item_id}`}
            className="group flex items-center gap-3 overflow-hidden rounded-lg bg-card pr-2 shadow-card ring-1 ring-foreground/[0.07] outline-none transition-[box-shadow,background-color] hover:bg-secondary/60 hover:shadow-md focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            <AlbumArt src={review.artwork_url} alt={review.title} size="sm" className="rounded-none rounded-l-md ring-0 sm:size-14" />
            <span className="line-clamp-2 min-w-0 text-sm font-semibold leading-tight">{review.title}</span>
          </Link>
        ))}
      </div>
    </section>
  );
}

function ReviewsSection() {
  const { user } = useAuth();
  const [tab, setTab] = useState("recent");
  const [reviews, setReviews] = useState(null);
  const [error, setError] = useState("");
  const activeTab = user ? tab : "recent";

  useEffect(() => {
    let cancelled = false;
    setReviews(null);
    setError("");
    (activeTab === "following" ? api.feed() : api.recentReviews())
      .then((data) => !cancelled && setReviews(data))
      .catch((err) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [activeTab]);

  return (
    <section className="grid gap-3" aria-label="Reviews">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold tracking-tight">From the Community</h2>
        <Tabs value={activeTab} onValueChange={setTab}>
          <TabsList>
            <TabsTrigger value="recent" className="px-3">
              Recent
            </TabsTrigger>
            {user && (
              <TabsTrigger value="following" className="px-3">
                Following
              </TabsTrigger>
            )}
          </TabsList>
        </Tabs>
      </div>

      {error && <ErrorAlert>{error}</ErrorAlert>}
      {reviews === null && !error && <ListSkeleton rows={2} />}
      {reviews?.length === 0 &&
        (activeTab === "following" ? (
          <EmptyState icon={Users}>
            Your feed is empty.{" "}
            <Link to="/search?type=users" className="font-medium text-primary hover:underline">
              Find people to follow
            </Link>{" "}
            and their reviews will show up here.
          </EmptyState>
        ) : (
          <EmptyState icon={Disc3}>No reviews yet. Open any album above and be the first.</EmptyState>
        ))}
      <div className="grid gap-3 lg:grid-cols-2">
        {reviews?.slice(0, 10).map((review) => (
          <ReviewCard key={review.id} review={review} />
        ))}
      </div>
    </section>
  );
}

export default function HomePage() {
  const { user } = useAuth();
  const [filter, setFilter] = useState("all");
  const [sections, setSections] = useState(null);
  const [error, setError] = useState("");
  const musicFilter = filter === "reviews" ? null : filter;

  useEffect(() => {
    if (!musicFilter) return;
    let cancelled = false;
    setSections(null);
    setError("");
    // The Catalog Service decides which shelves Home shows and in what order.
    api
      .home(musicFilter)
      .then((data) => !cancelled && setSections(data.sections))
      .catch((err) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [musicFilter]);

  const shelf = (s) => (
    <ItemShelf key={s.id} title={s.title} description={s.subtitle} items={s.items} ranked={s.ranked} link={s.link} />
  );

  return (
    <div className="grid gap-6">
      <div className="grid gap-4">
        <h1 className="text-2xl font-extrabold tracking-tight sm:text-3xl">
          {greeting()}
          {user && <span className="text-brand">, {user.username}</span>}
        </h1>
        <SearchBar />
        <FilterChips options={FILTERS} value={filter} onChange={setFilter} label="Show" />
      </div>

      {filter === "reviews" ? (
        <ReviewsSection />
      ) : (
        <>
          {filter === "all" && user && <JumpBackIn username={user.username} />}
          {error && <ErrorAlert>{error}</ErrorAlert>}
          {sections === null && !error && <ItemShelf title="Loading…" items={null} />}
          {sections?.slice(0, REVIEWS_AFTER).map(shelf)}
          {filter === "all" && <ReviewsSection />}
          {sections?.slice(REVIEWS_AFTER).map(shelf)}
        </>
      )}
    </div>
  );
}
