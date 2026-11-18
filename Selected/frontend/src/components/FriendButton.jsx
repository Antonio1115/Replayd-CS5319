import { useState } from "react";
import { Check, Clock, UserMinus, UserPlus, Users, X } from "lucide-react";
import { api } from "@/api.js";
import { Button } from "@/components/ui/button";

/**
 * Friend actions for another user's profile. `status` is the viewer's friendship with them:
 * "none", "outgoing" (request sent), "incoming" (request received) or "friends".
 */
export default function FriendButton({ username, status, onChange, onError }) {
  const [busy, setBusy] = useState(false);
  const [hover, setHover] = useState(false);

  async function run(action) {
    setBusy(true);
    onError?.("");
    try {
      const result = await action();
      onChange(result.status);
    } catch (err) {
      onError?.(err.message);
    } finally {
      setBusy(false);
    }
  }

  if (status === "incoming") {
    return (
      <div className="grid grid-cols-2 gap-2">
        <Button size="lg" disabled={busy} onClick={() => run(() => api.acceptFriend(username))}>
          <Check data-icon="inline-start" />
          Accept
        </Button>
        <Button size="lg" variant="outline" disabled={busy} onClick={() => run(() => api.removeFriend(username))}>
          <X data-icon="inline-start" />
          Decline
        </Button>
      </div>
    );
  }
  if (status === "outgoing") {
    return (
      <Button size="lg" variant="outline" disabled={busy} onClick={() => run(() => api.removeFriend(username))}>
        <Clock data-icon="inline-start" />
        Request Sent · Cancel
      </Button>
    );
  }
  if (status === "friends") {
    return (
      <Button
        size="lg"
        variant="outline"
        disabled={busy}
        onMouseEnter={() => setHover(true)}
        onMouseLeave={() => setHover(false)}
        onClick={() => window.confirm(`Remove ${username} from your friends?`) && run(() => api.removeFriend(username))}
      >
        {hover ? <UserMinus data-icon="inline-start" /> : <Users data-icon="inline-start" />}
        {hover ? "Unfriend" : "Friends"}
      </Button>
    );
  }
  return (
    <Button size="lg" variant="secondary" disabled={busy} onClick={() => run(() => api.addFriend(username))}>
      <UserPlus data-icon="inline-start" />
      Add Friend
    </Button>
  );
}
