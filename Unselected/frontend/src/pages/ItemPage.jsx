import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, CircleCheck, Clock, Loader2, MessageSquare, Music, Pause, Play, Plus } from "lucide-react";
import { api, sleep } from "@/api.js";
import { useAuth } from "@/auth.jsx";
import { cn } from "@/lib/utils";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Textarea } from "@/components/ui/textarea";
import AlbumArt from "@/components/AlbumArt.jsx";
import ItemShelf from "@/components/ItemShelf.jsx";
import ListenLinks from "@/components/ListenLinks.jsx";
import TrackList from "@/components/TrackList.jsx";
import { usePlayer } from "@/player.jsx";
import ReviewCard from "@/components/ReviewCard.jsx";
import { StarInput, Stars } from "@/components/Stars.jsx";
import { EmptyState, ErrorAlert } from "@/components/PageStates.jsx";

const SYNC_MESSAGES = {
  pending: { Icon: Loader2, text: "Review saved. Waiting for the Catalog Service to process ReviewSubmitted…" },
  done: { Icon: CircleCheck, text: "Catalog stats updated by the ReviewSubmitted event." },
  slow: { Icon: Clock, text: "Review saved. Stats are still catching up. Refresh in a moment." },
};

// Track artwork can be missing; fall back to the album's.
const withArtwork = (tracks, item) => tracks.map((t) => ({ ...t, artwork_url: t.artwork_url || item.artwork_url }));

function formatLength(tracks) {
  const minutes = Math.round(tracks.reduce((sum, t) => sum + (t.duration_ms || 0), 0) / 60000);
  return minutes >= 60 ? `${Math.floor(minutes / 60)} hr ${minutes % 60} min` : `${minutes} min`;
}

function ItemSkeleton() {
  return (
    <Card>
      <CardContent className="flex gap-4">
        <Skeleton className="size-28 rounded-md sm:size-36" />
        <div className="grid flex-1 content-start gap-2">
          <Skeleton className="h-5 w-14 rounded-full" />
          <Skeleton className="h-6 w-2/3" />
          <Skeleton className="h-4 w-1/3" />
          <Skeleton className="h-4 w-1/2" />
        </div>
      </CardContent>
    </Card>
  );
}

export default function ItemPage() {
  const { itemId } = useParams();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [item, setItem] = useState(null);
  const [reviews, setReviews] = useState([]);
  const [error, setError] = useState("");
  const [rating, setRating] = useState(0);
  const [body, setBody] = useState("");
  const [formError, setFormError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [sync, setSync] = useState(null);
  const [favoriteMsg, setFavoriteMsg] = useState("");
  const [moreByArtist, setMoreByArtist] = useState(null);
  const [playback, setPlayback] = useState(null);
  const player = usePlayer();
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    setItem(null);
    setError("");
    setReviews([]);
    setMoreByArtist(null);
    setRating(0);
    setBody("");
    setFormError("");
    setSync(null);
    setFavoriteMsg("");
    setPlayback(null);
    // Tracklist, previews and the Apple Music link (best effort; the page works without them).
    player
      .loadTracks(itemId)
      .then((data) => !cancelled && setPlayback(data))
      .catch(() => !cancelled && setPlayback({ tracks: [], apple_url: null }));
    Promise.all([api.getItem(itemId), api.itemReviews(itemId)])
      .then(([itemData, reviewData]) => {
        if (cancelled) return;
        setItem(itemData);
        setReviews(reviewData);
        // Discovery: other albums by the same artist (best effort).
        api
          .search(itemData.artist, "album")
          .then((albums) =>
            !cancelled &&
            setMoreByArtist(
              albums.filter((a) => a.item_id !== itemData.item_id && a.artist === itemData.artist).slice(0, 12)
            )
          )
          .catch(() => !cancelled && setMoreByArtist([]));
      })
      .catch((err) => !cancelled && setError(err.message));
    return () => {
      cancelled = true;
    };
  }, [itemId]);

  function goBack() {
    // Opened directly (e.g. from a shared link) there is no in-app page to go back to.
    if (window.history.state?.idx > 0) navigate(-1);
    else navigate("/");
  }

  async function waitForStats(previousCount) {
    // Catalog stats are updated by the Catalog Service when it receives the
    // ReviewSubmitted event, so they arrive slightly after the review is saved.
    setSync("pending");
    for (let attempt = 0; attempt < 20 && mounted.current; attempt++) {
      await sleep(250);
      const fresh = await api.getItem(itemId).catch(() => null);
      if (fresh && fresh.review_count > previousCount) {
        if (mounted.current) {
          setItem(fresh);
          setSync("done");
        }
        return;
      }
    }
    if (mounted.current) setSync("slow");
  }

  async function submit(event) {
    event.preventDefault();
    if (!rating) {
      setFormError("Pick a star rating first.");
      return;
    }
    setFormError("");
    setSubmitting(true);
    try {
      const review = await api.submitReview({
        item_id: item.item_id,
        item_type: item.item_type,
        title: item.title,
        artist: item.artist,
        artwork_url: item.artwork_url,
        release_date: item.release_date,
        rating,
        body,
      });
      setReviews((current) => [review, ...current]);
      setRating(0);
      setBody("");
      waitForStats(item.review_count);
    } catch (err) {
      setFormError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  async function addFavorite() {
    setFavoriteMsg("");
    try {
      const me = await api.getProfile(user.username);
      const favorites = me.favorite_albums;
      if (favorites.some((f) => f.item_id === item.item_id)) {
        setFavoriteMsg("Already in your Top 4.");
        return;
      }
      if (favorites.length >= 4) {
        setFavoriteMsg("Your Top 4 is full. Remove one from Edit Profile first.");
        return;
      }
      const favorite = { item_id: item.item_id, title: item.title, artist: item.artist, artwork_url: item.artwork_url };
      await api.updateProfile({ display_name: me.display_name, bio: me.bio, favorite_albums: [...favorites, favorite] });
      setFavoriteMsg("Added to your Top 4.");
    } catch (err) {
      setFavoriteMsg(err.message);
    }
  }

  const syncMessage = sync && SYNC_MESSAGES[sync];

  return (
    <div className="grid gap-4">
      <Button variant="ghost" size="sm" className="justify-self-start" onClick={goBack}>
        <ArrowLeft data-icon="inline-start" />
        Back
      </Button>

      {error && <ErrorAlert>{error}</ErrorAlert>}
      {!item && !error && <ItemSkeleton />}

      {item && (
        <>
          {/* Header: artwork, details, and ways to listen. */}
          <Card>
            <CardContent className="flex flex-col gap-5 sm:flex-row sm:items-end">
              <AlbumArt src={item.artwork_url} alt={item.title} size="xl" className="self-center shadow-lg sm:self-auto" />
              <div className="grid min-w-0 flex-1 content-end gap-1.5">
                <Badge variant="secondary" className="capitalize">
                  {item.item_type}
                </Badge>
                <h1 className="text-2xl leading-tight font-black tracking-tight sm:text-4xl">{item.title}</h1>
                <p className="text-sm text-muted-foreground">
                  <span className="font-semibold text-foreground">{item.artist}</span>
                  {item.release_date && <> · {item.release_date.slice(0, 4)}</>}
                  {item.item_type === "album" && playback?.tracks.length > 0 && (
                    <>
                      {" "}
                      · {playback.tracks.length} songs, {formatLength(playback.tracks)}
                    </>
                  )}
                  {item.album_title && <> · from {item.album_title}</>}
                </p>
                <div className="flex flex-wrap items-center gap-2">
                  {item.review_count > 0 ? (
                    <>
                      <Stars value={item.avg_rating} />
                      <span className="font-semibold">{item.avg_rating.toFixed(1)} / 5</span>
                      <span className="text-xs text-muted-foreground">
                        ({item.review_count} review{item.review_count === 1 ? "" : "s"})
                      </span>
                    </>
                  ) : (
                    <span className="text-xs text-muted-foreground">No ratings yet</span>
                  )}
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <Button
                    className="rounded-full"
                    disabled={!playback || !playback.tracks.some(player.canPlay)}
                    onClick={() =>
                      player.isActive(item.item_id)
                        ? player.toggle()
                        : player.playQueue(withArtwork(playback.tracks, item), 0, item.item_id)
                    }
                  >
                    {!playback ? (
                      <Loader2 data-icon="inline-start" className="animate-spin" />
                    ) : player.isActive(item.item_id) && player.playing ? (
                      <Pause data-icon="inline-start" className="fill-current" />
                    ) : (
                      <Play data-icon="inline-start" className="fill-current" />
                    )}
                    {player.isActive(item.item_id) && player.playing ? "Pause" : "Play Preview"}
                  </Button>
                  <ListenLinks title={item.title} artist={item.artist} appleUrl={playback?.apple_url} />
                  {user && item.item_type === "album" && (
                    <Button variant="ghost" size="sm" onClick={addFavorite}>
                      <Plus data-icon="inline-start" />
                      Add to My Top 4
                    </Button>
                  )}
                </div>
                {favoriteMsg && <p className="text-xs text-muted-foreground">{favoriteMsg}</p>}
                {playback && !playback.tracks.some(player.canPlay) && (
                  <p className="text-xs text-muted-foreground">No preview is available. Use the links to listen.</p>
                )}
              </div>
            </CardContent>
          </Card>

          {/* Every song on the album, each with a preview. */}
          {item.item_type === "album" &&
            (playback === null ? (
              <Card>
                <CardContent className="grid gap-2">
                  {Array.from({ length: 6 }, (_, i) => (
                    <Skeleton key={i} className="h-8 w-full" />
                  ))}
                </CardContent>
              </Card>
            ) : playback.tracks.length > 0 ? (
              <TrackList albumId={item.item_id} tracks={withArtwork(playback.tracks, item)} />
            ) : (
              <EmptyState icon={Music}>The songs on this album could not be loaded.</EmptyState>
            ))}

          <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)] lg:items-start">
            {user ? (
              <Card>
                <CardHeader>
                  <CardTitle className="capitalize">Rate this {item.item_type}</CardTitle>
                </CardHeader>
                <CardContent>
                  <form className="grid gap-3" onSubmit={submit}>
                    <StarInput value={rating} onChange={setRating} />
                    <Label htmlFor="review-body" className="sr-only">
                      Write a review
                    </Label>
                    <Textarea
                      id="review-body"
                      value={body}
                      onChange={(e) => setBody(e.target.value)}
                      placeholder="Write your thoughts here…"
                      maxLength={2000}
                      rows={4}
                    />
                    {formError && <ErrorAlert>{formError}</ErrorAlert>}
                    <Button type="submit" size="lg" disabled={submitting}>
                      {submitting && <Loader2 data-icon="inline-start" className="animate-spin" />}
                      {submitting ? "Submitting…" : "Submit Review"}
                    </Button>
                    {syncMessage && (
                      <Alert
                        role="status"
                        className={cn(
                          sync === "pending" && "border-warning-foreground/20 bg-warning text-warning-foreground",
                          sync === "done" && "border-primary/30 bg-secondary text-secondary-foreground",
                          sync === "slow" && "text-destructive"
                        )}
                      >
                        <syncMessage.Icon className={cn(sync === "pending" && "animate-spin")} />
                        <AlertDescription className="text-current">{syncMessage.text}</AlertDescription>
                      </Alert>
                    )}
                  </form>
                </CardContent>
              </Card>
            ) : (
              <Card size="sm">
                <CardContent className="text-muted-foreground">
                  <Link to="/login" className="font-medium text-primary hover:underline">
                    Log in
                  </Link>{" "}
                  to rate and review this {item.item_type}.
                </CardContent>
              </Card>
            )}

            <div className="grid content-start gap-3">
              <h2 className="text-lg font-semibold">
                User Reviews
                {reviews.length > 0 && (
                  <span className="ml-2 text-sm font-normal text-muted-foreground">{reviews.length}</span>
                )}
              </h2>
              {reviews.length === 0 && <EmptyState icon={MessageSquare}>No reviews yet. Be the first!</EmptyState>}
              {reviews.map((review) => (
                <ReviewCard key={review.id} review={review} showItem={false} />
              ))}
            </div>
          </div>

          <div className="mt-2">
            <ItemShelf title={`More by ${item.artist}`} items={moreByArtist} />
          </div>
        </>
      )}
    </div>
  );
}
