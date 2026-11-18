import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { CircleCheck, ExternalLink, Info, Loader2, Unplug } from "lucide-react";
import { api } from "@/api.js";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { ErrorAlert } from "@/components/PageStates.jsx";

const OUTCOMES = {
  connected: null,
  denied: "Last.fm access was not granted.",
  invalid: "That Last.fm sign-in link expired. Try again.",
  failed: "Last.fm sign-in failed. Try again in a moment.",
};

/** Link a Last.fm account so friends can see what you're listening to, on Spotify or anywhere else. */
export default function LastfmSettings() {
  const [params, setParams] = useSearchParams();
  const [status, setStatus] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const refresh = () =>
    api
      .lastfmStatus()
      .then(setStatus)
      .catch((err) => setError(err.message));

  useEffect(() => {
    refresh();
  }, []);

  // Last.fm sends the user back to /settings?lastfm=<outcome> after sign-in.
  useEffect(() => {
    const outcome = params.get("lastfm");
    if (!outcome) return;
    if (OUTCOMES[outcome]) setError(OUTCOMES[outcome]);
    params.delete("lastfm");
    setParams(params, { replace: true });
  }, [params, setParams]);

  async function run(action) {
    setBusy(true);
    setError("");
    try {
      await action();
      await refresh();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function connect() {
    setBusy(true);
    setError("");
    try {
      const { url } = await api.lastfmConnect();
      window.location.assign(url);
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Last.fm</CardTitle>
        <CardDescription>
          Connect Last.fm to show friends what you're listening to, including on Spotify and other apps that scrobble
          to Last.fm.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        {status === null ? null : !status.enabled ? (
          <Alert>
            <Info />
            <AlertDescription>
              Last.fm isn't set up on this server. The server owner needs to add Last.fm API keys (see the README).
            </AlertDescription>
          </Alert>
        ) : status.connected ? (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <span className="flex items-center gap-2">
                <CircleCheck className="size-5 text-primary" />
                Connected as{" "}
                <a
                  href={`https://www.last.fm/user/${encodeURIComponent(status.username)}`}
                  target="_blank"
                  rel="noreferrer"
                  className="font-semibold hover:underline"
                >
                  {status.username}
                </a>
              </span>
              <Button type="button" variant="outline" disabled={busy} onClick={() => run(api.lastfmDisconnect)}>
                <Unplug data-icon="inline-start" />
                Disconnect
              </Button>
            </div>
            <div className="flex items-center gap-2">
              <Switch
                id="share-listening"
                checked={status.share}
                disabled={busy}
                onCheckedChange={(share) => run(() => api.lastfmShare(share))}
              />
              <Label htmlFor="share-listening">Share my listening with friends</Label>
            </div>
          </>
        ) : (
          <Button type="button" onClick={connect} disabled={busy} className="justify-self-start">
            {busy && <Loader2 data-icon="inline-start" className="animate-spin" />}
            Connect Last.fm
          </Button>
        )}
        {status?.enabled && (
          <p className="text-xs text-muted-foreground">
            Listening on Spotify? Turn on Spotify scrobbling once in{" "}
            <a
              href="https://www.last.fm/settings/applications"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-0.5 font-medium text-primary hover:underline"
            >
              Last.fm's settings
              <ExternalLink className="size-3" />
            </a>{" "}
            and your Spotify plays will show up here.
          </p>
        )}
        {error && <ErrorAlert>{error}</ErrorAlert>}
      </CardContent>
    </Card>
  );
}
