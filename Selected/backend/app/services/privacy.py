"""Who can see whose content. One definition, used by every service that lists reviews or activity.

A user's reviews, Top 4, bio and follower lists are visible to:
  * everyone, if their profile is public (the default);
  * themselves and their friends, if their profile is private.
Ratings from private profiles still count, anonymously, toward album averages.
"""


def visible_author_sql(author_col: str) -> str:
    """SQL that is true when the viewer may see content written by `author_col`.
    Takes three `?` parameters, all the viewer's user id (None when logged out): use `viewer_params`."""
    return (
        f"(EXISTS (SELECT 1 FROM profiles vp WHERE vp.user_id = {author_col} AND vp.private_profile = 0)"
        f" OR {author_col} = ?"
        " OR EXISTS (SELECT 1 FROM friendships vf WHERE vf.status = 'accepted'"
        f" AND ((vf.user_low = {author_col} AND vf.user_high = ?) OR (vf.user_low = ? AND vf.user_high = {author_col}))))"
    )


def viewer_params(viewer) -> tuple:
    viewer_id = viewer.id if viewer is not None else None
    return (viewer_id, viewer_id, viewer_id)


def visible_review_sql(review: str = "r") -> str:
    """SQL that is true when the viewer may see this review: it isn't hidden by moderators (authors
    still see their own), its author isn't suspended, and the author's privacy settings allow it.
    Takes four `?` parameters: use `review_params(viewer)`."""
    return (
        f"({review}.hidden_at IS NULL OR {review}.user_id = ?)"
        f" AND EXISTS (SELECT 1 FROM users mu WHERE mu.id = {review}.user_id AND mu.suspended_at IS NULL)"
        f" AND {visible_author_sql(f'{review}.user_id')}"
    )


def review_params(viewer) -> tuple:
    return (viewer.id if viewer is not None else None, *viewer_params(viewer))
