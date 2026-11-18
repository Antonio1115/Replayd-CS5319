import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Download, Loader2, LogOut, Trash2 } from "lucide-react";
import { api } from "@/api.js";
import { useAuth } from "@/auth.jsx";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { ErrorAlert } from "@/components/PageStates.jsx";

/** Download your data, sign out of every device, or permanently delete your account. */
export default function AccountSettings() {
  const { user, logoutEverywhere, forget } = useAuth();
  const navigate = useNavigate();
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [password, setPassword] = useState("");
  const [typedName, setTypedName] = useState("");

  async function run(name, action) {
    setBusy(name);
    setError("");
    try {
      await action();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  const download = () =>
    run("download", async () => {
      // The file comes from the server with a "download this" header; a link click saves it.
      const response = await fetch("/api/account/export", { credentials: "same-origin" });
      if (!response.ok) throw new Error("Couldn't prepare your data. Try again.");
      const url = URL.createObjectURL(await response.blob());
      const link = Object.assign(document.createElement("a"), {
        href: url,
        download: `replayd-${user.username}.json`,
      });
      link.click();
      URL.revokeObjectURL(url);
    });

  const signOutEverywhere = () =>
    run("logout", async () => {
      await logoutEverywhere();
      navigate("/login");
    });

  const deleteAccount = (event) => {
    event.preventDefault();
    run("delete", async () => {
      await api.deleteAccount(password);
      forget(); // the server already ended every session
      navigate("/login", { replace: true, state: { notice: "Your account and all of its data were deleted." } });
    });
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Your account</CardTitle>
        <CardDescription>Get a copy of your data, or remove it.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <div className="flex flex-wrap gap-2">
          <Button type="button" variant="outline" onClick={download} disabled={!!busy}>
            {busy === "download" ? <Loader2 data-icon="inline-start" className="animate-spin" /> : <Download data-icon="inline-start" />}
            Download my data
          </Button>
          <Button type="button" variant="outline" onClick={signOutEverywhere} disabled={!!busy}>
            <LogOut data-icon="inline-start" />
            Log out on all devices
          </Button>
        </div>

        <div className="grid gap-3 rounded-lg border border-destructive/30 p-3">
          <div className="grid gap-0.5">
            <span className="font-medium text-destructive">Delete account</span>
            <p className="text-xs text-muted-foreground">
              Permanently deletes your account, profile, picture, reviews, follows, friends, activity and Last.fm
              connection. Your ratings are removed from album averages. This can't be undone, so download your data
              first if you want a copy.
            </p>
          </div>
          {!deleting ? (
            <Button type="button" variant="outline" className="justify-self-start text-destructive" onClick={() => setDeleting(true)}>
              <Trash2 data-icon="inline-start" />
              Delete my account…
            </Button>
          ) : (
            <form className="grid gap-3" onSubmit={deleteAccount}>
              <div className="grid gap-1.5">
                <Label htmlFor="confirm-name">
                  Type <span className="font-mono">{user.username}</span> to confirm
                </Label>
                <Input id="confirm-name" value={typedName} onChange={(e) => setTypedName(e.target.value)} autoComplete="off" />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="confirm-password">Your password</Label>
                <Input
                  id="confirm-password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                />
              </div>
              <div className="flex flex-wrap gap-2">
                <Button
                  type="submit"
                  variant="destructive"
                  disabled={!!busy || typedName !== user.username || !password}
                >
                  {busy === "delete" && <Loader2 data-icon="inline-start" className="animate-spin" />}
                  Permanently delete account
                </Button>
                <Button type="button" variant="ghost" onClick={() => setDeleting(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          )}
        </div>
        {error && <ErrorAlert>{error}</ErrorAlert>}
      </CardContent>
    </Card>
  );
}
