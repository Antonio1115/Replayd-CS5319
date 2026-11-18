import { useState } from "react";
import { Link } from "react-router-dom";
import { EyeOff } from "lucide-react";
import { formatDate } from "@/api.js";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { ReviewMenu } from "@/components/ModerationMenu.jsx";
import AlbumArt from "@/components/AlbumArt.jsx";
import { Stars } from "@/components/Stars.jsx";
import UserAvatar from "@/components/UserAvatar.jsx";

export default function ReviewCard({ review: initial, showItem = true, showUser = true }) {
  // Moderator actions return the updated review, so the card reflects them straight away.
  const [review, setReview] = useState(initial);
  return (
    <Card size="sm" className={review.hidden ? "h-full opacity-70" : "h-full"}>
      <CardContent className="flex gap-3">
        {showItem ? (
          <Link to={`/item/${review.item_id}`} className="shrink-0">
            <AlbumArt src={review.artwork_url} alt={review.title} />
          </Link>
        ) : (
          showUser && (
            <Link to={`/u/${review.username}`} className="shrink-0">
              <UserAvatar name={review.username} src={review.avatar_url} size="sm" />
            </Link>
          )
        )}
        <div className="grid min-w-0 flex-1 content-start gap-1">
          <div className="flex items-center justify-between gap-2">
            {showUser ? (
              <Link to={`/u/${review.username}`} className="flex min-w-0 items-center gap-1.5 font-semibold hover:underline">
                {showItem && <UserAvatar name={review.username} src={review.avatar_url} size="xs" />}
                <span className="truncate">{review.username}</span>
              </Link>
            ) : (
              <span />
            )}
            <div className="flex shrink-0 items-center gap-1">
              <time className="text-xs text-muted-foreground">{formatDate(review.created_at)}</time>
              <ReviewMenu review={review} onChange={(updated) => setReview((r) => ({ ...r, hidden: updated.hidden }))} className="-my-1 -mr-1.5" />
            </div>
          </div>
          {review.hidden && (
            <Badge variant="outline" className="w-fit text-muted-foreground">
              <EyeOff /> Hidden by moderators. Only you can see it.
            </Badge>
          )}
          {showItem && (
            <Link to={`/item/${review.item_id}`} className="truncate hover:underline">
              {review.title} <span className="text-muted-foreground">· {review.artist}</span>
            </Link>
          )}
          <Stars value={review.rating} size="sm" />
          {review.body && <p className="mt-1 whitespace-pre-wrap break-words">{review.body}</p>}
        </div>
      </CardContent>
    </Card>
  );
}
