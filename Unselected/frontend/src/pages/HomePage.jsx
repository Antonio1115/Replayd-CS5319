import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Disc3, Users } from "lucide-react";
import { api } from "@/api.js";
import { useAuth } from "@/auth.jsx";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import ReviewCard from "@/components/ReviewCard.jsx";
import SearchBar from "@/components/SearchBar.jsx";
import { EmptyState, ErrorAlert, ListSkeleton } from "@/components/PageStates.jsx";

export default function HomePage() {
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
    <div className="grid gap-4">
      <SearchBar />
      <Tabs value={activeTab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="recent" className="px-3">
            Recent Reviews
          </TabsTrigger>
          {user && (
            <TabsTrigger value="following" className="px-3">
              Following
            </TabsTrigger>
          )}
        </TabsList>
      </Tabs>

      {error && <ErrorAlert>{error}</ErrorAlert>}
      {reviews === null && !error && <ListSkeleton />}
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
          <EmptyState icon={Disc3}>
            No reviews yet.{" "}
            <Link to="/search" className="font-medium text-primary hover:underline">
              Search for an album
            </Link>{" "}
            and be the first.
          </EmptyState>
        ))}
      <div className="grid gap-3">
        {reviews?.map((review) => (
          <ReviewCard key={review.id} review={review} />
        ))}
      </div>
    </div>
  );
}
