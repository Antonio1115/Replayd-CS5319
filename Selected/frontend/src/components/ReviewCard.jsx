import { Link } from "react-router-dom";
import { formatDate } from "@/api.js";
import { Card, CardContent } from "@/components/ui/card";
import AlbumArt from "@/components/AlbumArt.jsx";
import { Stars } from "@/components/Stars.jsx";
import UserAvatar from "@/components/UserAvatar.jsx";

export default function ReviewCard({ review, showItem = true, showUser = true }) {
  return (
    <Card size="sm" className="h-full">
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
            <time className="shrink-0 text-xs text-muted-foreground">{formatDate(review.created_at)}</time>
          </div>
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
