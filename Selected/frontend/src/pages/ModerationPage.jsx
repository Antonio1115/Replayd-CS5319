import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Ban, CheckCheck, Eraser, Eye, EyeOff, Flag, RotateCcw, ScrollText, ShieldCheck } from "lucide-react";
import { api, timeAgo } from "@/api.js";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import AlbumArt from "@/components/AlbumArt.jsx";
import { Stars } from "@/components/Stars.jsx";
import UserAvatar from "@/components/UserAvatar.jsx";
import { EmptyState, ErrorAlert, ListSkeleton } from "@/components/PageStates.jsx";
import { ActionDialog, reasonLabel, reviewActions, userActions } from "@/components/ModerationMenu.jsx";

const ACTION_LABELS = {
  hide_review: "Hid review",
  unhide_review: "Unhid review",
  suspend_user: "Suspended",
  unsuspend_user: "Lifted suspension",
  reset_profile: "Reset profile",
  dismiss_reports: "Dismissed reports on",
};

function ReviewPreview({ review }) {
  return (
    <div className="flex gap-3">
      <Link to={`/item/${review.item_id}`} className="shrink-0">
        <AlbumArt src={review.artwork_url} alt={review.title} />
      </Link>
      <div className="grid min-w-0 content-start gap-1">
        <div className="flex flex-wrap items-center gap-x-2 text-sm">
          <Link to={`/u/${review.username}`} className="font-semibold hover:underline">
            {review.username}
          </Link>
          <span className="truncate text-muted-foreground">
            on {review.title} · {review.artist}
          </span>
        </div>
        <Stars value={review.rating} size="sm" />
        {review.body ? (
          <p className="whitespace-pre-wrap break-words text-sm">{review.body}</p>
        ) : (
          <p className="text-sm text-muted-foreground italic">No written review</p>
        )}
      </div>
    </div>
  );
}

function UserPreview({ user }) {
  return (
    <div className="flex items-start gap-3">
      <UserAvatar name={user.username} src={user.avatar_url} size="md" />
      <div className="grid min-w-0 gap-0.5">
        <Link to={`/u/${user.username}`} className="font-semibold hover:underline">
          {user.display_name || user.username}{" "}
          <span className="font-normal text-muted-foreground">@{user.username}</span>
        </Link>
        {user.bio ? (
          <p className="whitespace-pre-wrap break-words text-sm">{user.bio}</p>
        ) : (
          <p className="text-sm text-muted-foreground italic">No bio</p>
        )}
        {user.suspended && <Badge variant="destructive" className="w-fit">Suspended</Badge>}
      </div>
    </div>
  );
}

function ReportGroup({ group, act, dismiss }) {
  const isReview = group.target_type === "review";
  return (
    <Card size="sm">
      <CardHeader className="flex flex-wrap items-center gap-2">
        <Badge variant="secondary">{isReview ? "Review" : "Account"}</Badge>
        <span className="text-sm font-medium">
          {group.report_count} {group.report_count === 1 ? "report" : "reports"}
        </span>
        {Object.entries(group.reasons).map(([reason, n]) => (
          <Badge key={reason} variant="outline">
            {reasonLabel(reason)}
            {n > 1 && ` ×${n}`}
          </Badge>
        ))}
        <span className="ml-auto text-xs text-muted-foreground">last {timeAgo(group.last_reported_at)}</span>
      </CardHeader>
      <CardContent className="grid gap-3">
        <div className="rounded-lg bg-secondary/50 p-3">
          {isReview ? <ReviewPreview review={group.review} /> : <UserPreview user={group.user} />}
        </div>
        {group.reports.some((r) => r.note) && (
          <ul className="grid gap-1 text-sm">
            {group.reports
              .filter((r) => r.note)
              .map((r, i) => (
                <li key={i} className="text-muted-foreground">
                  <span className="font-medium text-foreground">{r.reporter}:</span> "{r.note}"
                </li>
              ))}
          </ul>
        )}
        <div className="flex flex-wrap gap-2">
          {isReview ? (
            <Button variant="destructive" size="sm" onClick={() => act(reviewActions.hide(group.review))}>
              <EyeOff data-icon="inline-start" /> Hide review
            </Button>
          ) : (
            <>
              <Button variant="destructive" size="sm" onClick={() => act(userActions.suspend(group.user.username))}>
                <Ban data-icon="inline-start" /> Suspend
              </Button>
              <Button variant="outline" size="sm" onClick={() => act(userActions.reset(group.user.username))}>
                <Eraser data-icon="inline-start" /> Reset profile
              </Button>
            </>
          )}
          <Button variant="ghost" size="sm" onClick={() => dismiss(group)}>
            <CheckCheck data-icon="inline-start" /> Dismiss
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

/** Admin-only: open reports, everything that's hidden or suspended, and a log of moderator actions. */
export default function ModerationPage() {
  const [tab, setTab] = useState("reports");
  const [reports, setReports] = useState(null);
  const [hidden, setHidden] = useState(null);
  const [log, setLog] = useState(null);
  const [action, setAction] = useState(null);
  const [error, setError] = useState("");

  const load = useCallback(() => {
    setError("");
    Promise.all([api.moderationReports(), api.moderationHidden(), api.moderationLog()])
      .then(([r, h, l]) => {
        setReports(r);
        setHidden(h);
        setLog(l);
      })
      .catch((err) => setError(err.message));
  }, []);

  useEffect(load, [load]);

  async function dismiss(group) {
    try {
      await api.dismissReports(group.target_type, group.target_id);
      load();
    } catch (err) {
      setError(err.message);
    }
  }

  const loading = reports === null && !error;

  return (
    <div className="grid gap-4">
      <header className="grid gap-1">
        <h1 className="flex items-center gap-2 text-2xl font-extrabold tracking-tight">
          <ShieldCheck className="size-6 text-primary" /> Moderation
        </h1>
        <p className="text-sm text-muted-foreground">
          Reports from users, and everything currently hidden or suspended. Every action is logged.
        </p>
      </header>
      {error && <ErrorAlert>{error}</ErrorAlert>}

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="reports" className="px-3">
            <Flag /> Reports{reports?.length ? ` (${reports.length})` : ""}
          </TabsTrigger>
          <TabsTrigger value="hidden" className="px-3">
            <EyeOff /> Hidden & suspended
          </TabsTrigger>
          <TabsTrigger value="log" className="px-3">
            <ScrollText /> Log
          </TabsTrigger>
        </TabsList>

        <TabsContent value="reports" className="mt-4 grid gap-3">
          {loading ? (
            <ListSkeleton />
          ) : reports?.length ? (
            reports.map((group) => (
              <ReportGroup key={`${group.target_type}-${group.target_id}`} group={group} act={setAction} dismiss={dismiss} />
            ))
          ) : (
            <EmptyState icon={CheckCheck}>No open reports. Nice and quiet.</EmptyState>
          )}
        </TabsContent>

        <TabsContent value="hidden" className="mt-4 grid gap-6">
          {hidden && (
            <>
              <section className="grid gap-3">
                <h2 className="font-semibold">Suspended accounts</h2>
                {hidden.users.length ? (
                  hidden.users.map((user) => (
                    <Card key={user.id} size="sm">
                      <CardContent className="flex flex-wrap items-start justify-between gap-3">
                        <div className="grid gap-1">
                          <UserPreview user={user} />
                          {user.suspended_reason && (
                            <p className="text-xs text-muted-foreground">
                              Reason: {user.suspended_reason} · {timeAgo(user.suspended_at)}
                            </p>
                          )}
                        </div>
                        <Button variant="outline" size="sm" onClick={() => setAction(userActions.unsuspend(user.username))}>
                          <RotateCcw data-icon="inline-start" /> Lift suspension
                        </Button>
                      </CardContent>
                    </Card>
                  ))
                ) : (
                  <p className="text-sm text-muted-foreground">No suspended accounts.</p>
                )}
              </section>
              <section className="grid gap-3">
                <h2 className="font-semibold">Hidden reviews</h2>
                {hidden.reviews.length ? (
                  hidden.reviews.map((review) => (
                    <Card key={review.id} size="sm">
                      <CardContent className="flex flex-wrap items-start justify-between gap-3">
                        <div className="grid gap-1">
                          <ReviewPreview review={review} />
                          {review.hidden_reason && (
                            <p className="text-xs text-muted-foreground">
                              Reason: {review.hidden_reason} · {timeAgo(review.hidden_at)}
                            </p>
                          )}
                        </div>
                        <Button variant="outline" size="sm" onClick={() => setAction(reviewActions.unhide(review))}>
                          <Eye data-icon="inline-start" /> Unhide
                        </Button>
                      </CardContent>
                    </Card>
                  ))
                ) : (
                  <p className="text-sm text-muted-foreground">No hidden reviews.</p>
                )}
              </section>
            </>
          )}
        </TabsContent>

        <TabsContent value="log" className="mt-4">
          <Card>
            <CardHeader>
              <CardTitle>Moderation log</CardTitle>
            </CardHeader>
            <CardContent>
              {log?.length ? (
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>When</TableHead>
                      <TableHead>Moderator</TableHead>
                      <TableHead>Action</TableHead>
                      <TableHead>Reason</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {log.map((entry) => (
                      <TableRow key={entry.id}>
                        <TableCell className="whitespace-nowrap text-muted-foreground">{timeAgo(entry.created_at)}</TableCell>
                        <TableCell>{entry.admin_username}</TableCell>
                        <TableCell>
                          {ACTION_LABELS[entry.action] ?? entry.action} <span className="font-medium">{entry.target_label}</span>
                        </TableCell>
                        <TableCell className="text-muted-foreground">{entry.reason || "—"}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              ) : (
                <p className="text-sm text-muted-foreground">Nothing yet.</p>
              )}
            </CardContent>
          </Card>
        </TabsContent>
      </Tabs>

      <ActionDialog action={action} onOpenChange={(open) => !open && setAction(null)} onDone={load} />
    </div>
  );
}
