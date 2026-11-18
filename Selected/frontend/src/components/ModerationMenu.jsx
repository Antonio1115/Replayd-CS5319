import { useState } from "react";
import { Ban, Eye, EyeOff, Eraser, Flag, MoreHorizontal, RotateCcw } from "lucide-react";
import { api } from "@/api.js";
import { useAuth } from "@/auth.jsx";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { ErrorAlert } from "@/components/PageStates.jsx";

export const REPORT_REASONS = [
  { value: "spam", label: "Spam or scam" },
  { value: "harassment", label: "Harassment or bullying" },
  { value: "hate", label: "Hate speech" },
  { value: "sexual", label: "Sexual content" },
  { value: "violence", label: "Violence or threats" },
  { value: "impersonation", label: "Pretending to be someone else" },
  { value: "other", label: "Something else" },
];

export const reasonLabel = (value) => REPORT_REASONS.find((r) => r.value === value)?.label ?? value;

/** Asks why something is being reported, then sends the report. */
export function ReportDialog({ open, onOpenChange, target, what }) {
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [state, setState] = useState("idle"); // idle | sending | sent
  const [error, setError] = useState("");

  function close(next) {
    onOpenChange(next);
    if (!next) {
      setReason("");
      setNote("");
      setState("idle");
      setError("");
    }
  }

  async function send(event) {
    event.preventDefault();
    setState("sending");
    setError("");
    try {
      await api.report({ ...target, reason, note });
      setState("sent");
    } catch (err) {
      setError(err.message);
      setState("idle");
    }
  }

  return (
    <Dialog open={open} onOpenChange={close}>
      <DialogContent className="sm:max-w-md">
        {state === "sent" ? (
          <>
            <DialogHeader>
              <DialogTitle>Thanks for letting us know</DialogTitle>
              <DialogDescription>
                A moderator will look at this {what}. The person you reported won't find out who reported them.
              </DialogDescription>
            </DialogHeader>
            <DialogFooter>
              <Button onClick={() => close(false)}>Done</Button>
            </DialogFooter>
          </>
        ) : (
          <form onSubmit={send} className="grid gap-4">
            <DialogHeader>
              <DialogTitle>Report this {what}</DialogTitle>
              <DialogDescription>What's wrong with it?</DialogDescription>
            </DialogHeader>
            <div className="grid gap-1.5" role="radiogroup" aria-label="Reason">
              {REPORT_REASONS.map((option) => (
                <button
                  key={option.value}
                  type="button"
                  role="radio"
                  aria-checked={reason === option.value}
                  onClick={() => setReason(option.value)}
                  className={cn(
                    "rounded-lg border px-3 py-2 text-left text-sm transition-colors hover:bg-muted",
                    reason === option.value && "border-primary bg-primary/10 font-medium hover:bg-primary/10",
                  )}
                >
                  {option.label}
                </button>
              ))}
            </div>
            <div className="grid gap-1.5">
              <Label htmlFor="report-note">Anything else? (optional)</Label>
              <Textarea id="report-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} rows={2} />
            </div>
            {error && <ErrorAlert>{error}</ErrorAlert>}
            <DialogFooter>
              <Button type="button" variant="ghost" onClick={() => close(false)}>
                Cancel
              </Button>
              <Button type="submit" disabled={!reason || state === "sending"}>
                {state === "sending" ? "Sending…" : "Send report"}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

/** Confirms a moderator action and asks for a short reason, which goes in the moderation log. */
export function ActionDialog({ action, onOpenChange, onDone }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  function close(next) {
    onOpenChange(next);
    if (!next) {
      setReason("");
      setError("");
    }
  }

  async function confirm(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const result = await action.run(reason.trim());
      close(false);
      onDone?.(result);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={Boolean(action)} onOpenChange={close}>
      <DialogContent className="sm:max-w-md">
        {action && (
          <form onSubmit={confirm} className="grid gap-4">
            <DialogHeader>
              <DialogTitle>{action.title}</DialogTitle>
              <DialogDescription>{action.description}</DialogDescription>
            </DialogHeader>
            <div className="grid gap-1.5">
              <Label htmlFor="action-reason">Reason (for the moderation log)</Label>
              <Input id="action-reason" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} autoFocus />
            </div>
            {error && <ErrorAlert>{error}</ErrorAlert>}
            <DialogFooter>
              <Button type="button" variant="ghost" onClick={() => close(false)}>
                Cancel
              </Button>
              <Button type="submit" variant={action.destructive ? "destructive" : "default"} disabled={busy}>
                {busy ? "Working…" : action.confirm}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  );
}

// ---- what moderators can do, shared by the menus and the Moderation page ----------------------

export const reviewActions = {
  hide: (review) => ({
    title: "Hide this review?",
    description: `${review.username}'s review stops showing for everyone else and stops counting toward the rating. They still see it, marked as hidden. You can undo this.`,
    confirm: "Hide review",
    destructive: true,
    run: (reason) => api.hideReview(review.id, reason),
  }),
  unhide: (review) => ({
    title: "Show this review again?",
    description: `${review.username}'s review becomes visible again and counts toward the rating.`,
    confirm: "Unhide review",
    run: (reason) => api.unhideReview(review.id, reason),
  }),
};

export const userActions = {
  suspend: (username) => ({
    title: `Suspend ${username}?`,
    description:
      "They're logged out everywhere and can't log in. Their profile, reviews and activity disappear and their ratings stop counting. You can undo this.",
    confirm: "Suspend account",
    destructive: true,
    run: (reason) => api.suspendUser(username, reason),
  }),
  unsuspend: (username) => ({
    title: `Lift ${username}'s suspension?`,
    description: "They can log in again, and their profile and reviews come back.",
    confirm: "Lift suspension",
    run: (reason) => api.unsuspendUser(username, reason),
  }),
  reset: (username) => ({
    title: `Reset ${username}'s profile?`,
    description: "Clears their display name, bio and profile picture. This can't be undone.",
    confirm: "Reset profile",
    destructive: true,
    run: (reason) => api.resetProfile(username, reason),
  }),
};

function MenuButton({ label, className }) {
  return (
    <DropdownMenuTrigger asChild>
      <Button variant="ghost" size="icon-sm" aria-label={label} className={cn("text-muted-foreground", className)}>
        <MoreHorizontal />
      </Button>
    </DropdownMenuTrigger>
  );
}

/** "…" menu on a review: Report, and for admins Hide / Unhide. */
export function ReviewMenu({ review, onChange, className }) {
  const { user, isAdmin } = useAuth();
  const [reporting, setReporting] = useState(false);
  const [action, setAction] = useState(null);
  const mine = user && user.username === review.username;
  if (!user || (mine && !isAdmin)) return null;

  return (
    <>
      <DropdownMenu>
        <MenuButton label="Review options" className={className} />
        <DropdownMenuContent align="end">
          {!mine && (
            <DropdownMenuItem onSelect={() => setReporting(true)}>
              <Flag /> Report review
            </DropdownMenuItem>
          )}
          {isAdmin && (
            <>
              {!mine && <DropdownMenuSeparator />}
              <DropdownMenuLabel>Moderator</DropdownMenuLabel>
              {review.hidden ? (
                <DropdownMenuItem onSelect={() => setAction(reviewActions.unhide(review))}>
                  <Eye /> Unhide review
                </DropdownMenuItem>
              ) : (
                <DropdownMenuItem variant="destructive" onSelect={() => setAction(reviewActions.hide(review))}>
                  <EyeOff /> Hide review
                </DropdownMenuItem>
              )}
            </>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      <ReportDialog open={reporting} onOpenChange={setReporting} target={{ target_type: "review", review_id: review.id }} what="review" />
      <ActionDialog action={action} onOpenChange={(open) => !open && setAction(null)} onDone={onChange} />
    </>
  );
}

/** "…" menu on a profile: Report, and for admins Suspend / Reset profile. */
export function UserMenu({ profile, onChange, className }) {
  const { user, isAdmin } = useAuth();
  const [reporting, setReporting] = useState(false);
  const [action, setAction] = useState(null);
  if (!user || profile.is_me) return null;
  const name = profile.username;

  return (
    <>
      <DropdownMenu>
        <MenuButton label="Profile options" className={className} />
        <DropdownMenuContent align="end">
          <DropdownMenuItem onSelect={() => setReporting(true)}>
            <Flag /> Report account
          </DropdownMenuItem>
          {isAdmin && (
            <>
              <DropdownMenuSeparator />
              <DropdownMenuLabel>Moderator</DropdownMenuLabel>
              <DropdownMenuItem onSelect={() => setAction(userActions.reset(name))}>
                <Eraser /> Reset profile
              </DropdownMenuItem>
              {profile.suspended ? (
                <DropdownMenuItem onSelect={() => setAction(userActions.unsuspend(name))}>
                  <RotateCcw /> Lift suspension
                </DropdownMenuItem>
              ) : (
                <DropdownMenuItem variant="destructive" onSelect={() => setAction(userActions.suspend(name))}>
                  <Ban /> Suspend account
                </DropdownMenuItem>
              )}
            </>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      <ReportDialog open={reporting} onOpenChange={setReporting} target={{ target_type: "user", username: name }} what="account" />
      <ActionDialog action={action} onOpenChange={(open) => !open && setAction(null)} onDone={onChange} />
    </>
  );
}
