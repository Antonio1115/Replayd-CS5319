import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Camera, Lock, MessageSquare, Music, Pencil, Plus, UserCheck, UserPlus } from "lucide-react";
import { api } from "@/api.js";
import { useAuth } from "@/auth.jsx";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import AlbumArt from "@/components/AlbumArt.jsx";
import FriendButton from "@/components/FriendButton.jsx";
import { UserMenu } from "@/components/ModerationMenu.jsx";
import ListeningCard from "@/components/ListeningCard.jsx";
import ReviewCard from "@/components/ReviewCard.jsx";
import UserAvatar from "@/components/UserAvatar.jsx";
import { EmptyState, ErrorAlert, ListSkeleton } from "@/components/PageStates.jsx";

function Stat({ value, label }) {
  return (
    // Four of these share a narrow card, so keep the side padding small: with more, "Followers" is wider
    // than the box's inside and spills out to the right, which makes it look off-center.
    <div className="grid min-w-0 justify-items-center gap-0.5 rounded-lg bg-secondary/60 px-1 py-2 text-center">
      <span className="text-lg leading-none font-bold tabular-nums">{value ?? "–"}</span>
      <span className="max-w-full truncate text-[0.7rem] text-muted-foreground">{label}</span>
    </div>
  );
}

function ProfileSkeleton() {
  return (
    <div className="grid gap-4">
      <div className="flex items-center gap-4">
        <Skeleton className="size-20 rounded-full" />
        <div className="grid flex-1 gap-2">
          <Skeleton className="h-6 w-40" />
          <Skeleton className="h-4 w-24" />
        </div>
      </div>
      <Skeleton className="h-9 w-full" />
      <ListSkeleton rows={2} />
    </div>
  );
}

export default function ProfilePage() {
  const { username } = useParams();
  const { user } = useAuth();
  const [profile, setProfile] = useState(null);
  const [reviews, setReviews] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  useEffect(() => {
    let cancelled = false;
    setProfile(null);
    setError("");
    Promise.all([api.getProfile(username), api.userReviews(username)])
      .then(([p, r]) => {
        if (cancelled) return;
        setProfile(p);
        setReviews(r);
      })
      .catch((err) => !cancelled && setError(err.status === 404 ? "User not found." : err.message));
    return () => {
      cancelled = true;
    };
  }, [username, user]);

  async function toggleFollow() {
    setBusy(true);
    setActionError("");
    try {
      setProfile(profile.is_following ? await api.unfollow(username) : await api.follow(username));
    } catch (err) {
      setActionError(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (error) return <ErrorAlert>{error}</ErrorAlert>;
  if (!profile) return <ProfileSkeleton />;

  const whose = profile.is_me ? "My" : "Their";

  return (
    <div className="grid gap-4 lg:grid-cols-[20rem_minmax(0,1fr)] lg:items-start lg:gap-6">
      <Card className="pt-0 lg:sticky lg:top-20">
        {/* Banner: their #1 album, blurred, or the Replayd purple when they haven't picked one. */}
        <div aria-hidden="true" className="relative h-24 overflow-hidden bg-brand">
          {profile.favorite_albums[0]?.artwork_url && profile.can_view && (
            <img
              src={profile.favorite_albums[0].artwork_url}
              alt=""
              className="size-full scale-125 object-cover blur-xl saturate-150"
            />
          )}
        </div>
        <CardContent className="-mt-14 grid gap-4">
          <div className="grid gap-3">
            <div className="flex items-start justify-between gap-2">
              {profile.is_me ? (
                <Link to="/settings" className="group relative shrink-0 rounded-full" aria-label="Change profile picture">
                  <UserAvatar name={profile.username} src={profile.avatar_url} size="lg" className="ring-4 ring-card" />
                  <span className="absolute inset-0 grid place-items-center rounded-full bg-black/45 text-white opacity-0 transition-opacity group-hover:opacity-100">
                    <Camera className="size-5" />
                  </span>
                </Link>
              ) : (
                <UserAvatar name={profile.username} src={profile.avatar_url} size="lg" className="ring-4 ring-card" />
              )}
              <UserMenu
                profile={profile}
                onChange={() => window.location.reload()}
                className="mt-12 -mr-2 shrink-0"
              />
            </div>
            {/* Names and bios can be long words; wrap them inside the card instead of overflowing it. */}
            <div className="grid min-w-0 gap-0.5">
              <h1 className="text-xl leading-tight font-bold [overflow-wrap:anywhere]">
                {profile.display_name || profile.username}
              </h1>
              <p className="truncate text-sm text-muted-foreground">@{profile.username}</p>
              {profile.bio && <p className="mt-1 whitespace-pre-wrap [overflow-wrap:anywhere]">{profile.bio}</p>}
            </div>
          </div>
          {profile.suspended && (
            <ErrorAlert>This account is suspended. Only admins can see this profile.</ErrorAlert>
          )}
          <div className="grid grid-cols-4 gap-2">
            <Stat value={profile.friends_count} label="Friends" />
            <Stat value={profile.followers_count} label="Followers" />
            <Stat value={profile.following_count} label="Following" />
            <Stat value={profile.review_count} label="Reviews" />
          </div>
          {profile.is_me ? (
            <Button asChild variant="secondary" size="lg">
              <Link to="/settings">
                <Pencil data-icon="inline-start" />
                Edit Profile
              </Link>
            </Button>
          ) : user ? (
            <div className="grid gap-2">
              <FriendButton
                username={profile.username}
                status={profile.friendship}
                onError={setActionError}
                onChange={(friendship) =>
                  setProfile((p) => ({
                    ...p,
                    friendship,
                    friends_count: p.friends_count + (friendship === "friends" ? 1 : p.friendship === "friends" ? -1 : 0),
                  }))
                }
              />
              <Button
                variant={profile.is_following ? "outline" : "default"}
                size="lg"
                onClick={toggleFollow}
                disabled={busy}
              >
                {profile.is_following ? <UserCheck data-icon="inline-start" /> : <UserPlus data-icon="inline-start" />}
                {profile.is_following ? "Following" : "Follow"}
              </Button>
            </div>
          ) : (
            <Button asChild variant="secondary" size="lg">
              <Link to="/login">Log in to add friends or follow</Link>
            </Button>
          )}
          {actionError && <ErrorAlert>{actionError}</ErrorAlert>}
        </CardContent>
      </Card>

      <div className="grid content-start gap-4">
      {!profile.can_view ? (
        <div className="grid justify-items-center gap-2 rounded-xl border border-dashed bg-card/50 px-6 py-12 text-center">
          <Lock className="size-8 text-primary/60" />
          <h2 className="text-lg font-bold tracking-tight">This profile is private</h2>
          <p className="max-w-sm text-sm text-muted-foreground">
            {user
              ? `Add ${profile.display_name || profile.username} as a friend to see their reviews, Top 4 and listening.`
              : "Log in and add them as a friend to see their reviews, Top 4 and listening."}
          </p>
        </div>
      ) : (
      <>
      <ListeningCard username={profile.username} isMe={profile.is_me} />
      <h2 className="mt-2 text-lg font-bold tracking-tight lg:mt-0">{whose} Top 4 Albums</h2>
      <div className="grid grid-cols-4 gap-2 sm:gap-3">
        {[0, 1, 2, 3].map((i) => {
          const album = profile.favorite_albums[i];
          return album ? (
            <Link
              key={album.item_id}
              to={`/item/${album.item_id}`}
              className="group grid min-w-0 gap-1"
              title={`${album.title} · ${album.artist}`}
            >
              <AlbumArt
                src={album.artwork_url}
                alt={album.title}
                size="fill"
                className="transition-transform group-hover:scale-[1.03]"
              />
              <span className="truncate text-xs">{album.title}</span>
            </Link>
          ) : profile.is_me ? (
            <Link key={i} to="/search?type=album" className="group grid min-w-0 gap-1" title="Find an album to add">
              <div className="grid aspect-square w-full place-items-center rounded-md border border-dashed bg-card/60 text-muted-foreground/50 transition-colors group-hover:border-primary group-hover:text-primary">
                <Plus className="size-1/3" />
              </div>
              <span className="text-xs text-muted-foreground group-hover:text-primary">Add album</span>
            </Link>
          ) : (
            <div key={i} className="grid min-w-0 gap-1">
              <div className="grid aspect-square w-full place-items-center rounded-md border border-dashed bg-card/60 text-muted-foreground/50">
                <Music className="size-1/3" />
              </div>
              <span className="text-xs text-muted-foreground">Empty</span>
            </div>
          );
        })}
      </div>

      <h2 className="mt-2 text-lg font-bold tracking-tight">{whose} Ratings &amp; Reviews</h2>
      {reviews.length === 0 && <EmptyState icon={MessageSquare}>No reviews yet.</EmptyState>}
      <div className="grid gap-3 xl:grid-cols-2">
        {reviews.map((review) => (
          <ReviewCard key={review.id} review={review} showUser={false} />
        ))}
      </div>
      </>
      )}
      </div>
    </div>
  );
}
