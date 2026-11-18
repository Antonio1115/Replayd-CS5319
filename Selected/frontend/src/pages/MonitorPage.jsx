import { useEffect, useState } from "react";
import { Activity, Radio } from "lucide-react";
import { api, formatDate } from "@/api.js";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { EmptyState, ErrorAlert } from "@/components/PageStates.jsx";

function timeOf(iso) {
  return new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
}

function StatusBadge({ status }) {
  const variant = status >= 500 ? "destructive" : status >= 400 ? "outline" : "secondary";
  return (
    <Badge variant={variant} className={cn("font-mono tabular-nums", status >= 400 && status < 500 && "text-warning-foreground")}>
      {status}
    </Badge>
  );
}

function Summary({ label, value }) {
  return (
    <div className="grid rounded-lg bg-secondary/60 px-4 py-3">
      <span className="text-2xl leading-none font-bold tabular-nums">{value}</span>
      <span className="text-xs text-muted-foreground">{label}</span>
    </div>
  );
}

/**
 * Admin-only view of the server's recent API requests. In the Client-Server build all the work for
 * a request happens before the response, so request timings show where the server spends its time.
 */
export default function MonitorPage() {
  const [stats, setStats] = useState(null);
  const [requests, setRequests] = useState([]);
  const [error, setError] = useState("");
  const [live, setLive] = useState(true);

  useEffect(() => {
    let cancelled = false;
    const refresh = () =>
      Promise.all([api.monitorStats(), api.monitorRequests(40)])
        .then(([s, r]) => {
          if (cancelled) return;
          setStats(s);
          setRequests(r);
          setError("");
        })
        .catch((err) => !cancelled && setError(err.message));
    refresh();
    if (!live) {
      return () => {
        cancelled = true;
      };
    }
    const timer = setInterval(refresh, 2000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [live]);

  const endpoints = stats?.endpoints ?? [];
  const recentCount = endpoints.reduce((sum, e) => sum + e.requests, 0);
  const avg = recentCount ? endpoints.reduce((sum, e) => sum + e.avg_ms * e.requests, 0) / recentCount : 0;
  const errors = endpoints.reduce((sum, e) => sum + e.errors, 0);

  return (
    <div className="grid gap-4">
      <div className="flex items-start justify-between gap-4">
        <div className="grid gap-1">
          <h1 className="text-xl font-bold">Server Monitor</h1>
          <p className="text-sm text-muted-foreground">
            Every API request is handled completely by the server before it responds. Services call each other
            directly inside the request, so these timings include all of the work.
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2 pt-1">
          <Switch id="live" checked={live} onCheckedChange={setLive} />
          <Label htmlFor="live" className="flex items-center gap-1">
            <Radio className={cn("size-3.5", live ? "text-primary" : "text-muted-foreground")} />
            Live
          </Label>
        </div>
      </div>
      {error && <ErrorAlert>{error}</ErrorAlert>}

      <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
        <Summary label="Requests since start" value={stats?.total_requests ?? "–"} />
        <Summary label="Average time (recent)" value={recentCount ? `${avg.toFixed(1)} ms` : "–"} />
        <Summary label="Errors (recent)" value={errors} />
        <Summary label="Server started" value={stats ? formatDate(stats.started_at) : "–"} />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Endpoints</CardTitle>
          <CardDescription>Per-route counts and timings over the last 500 requests.</CardDescription>
        </CardHeader>
        <CardContent className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Route</TableHead>
                <TableHead>Service</TableHead>
                <TableHead className="text-right">Requests</TableHead>
                <TableHead className="text-right">Avg ms</TableHead>
                <TableHead className="text-right">p95 ms</TableHead>
                <TableHead className="text-right">Max ms</TableHead>
                <TableHead className="text-right">Errors</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {endpoints.length === 0 && (
                <TableRow>
                  <TableCell colSpan={7} className="text-muted-foreground">
                    No requests yet.
                  </TableCell>
                </TableRow>
              )}
              {endpoints.map((e) => (
                <TableRow key={`${e.method} ${e.route}`}>
                  <TableCell className="font-mono text-xs">
                    <span className="mr-2 font-semibold text-primary">{e.method}</span>
                    {e.route}
                  </TableCell>
                  <TableCell>
                    <Badge variant="secondary" className="capitalize">
                      {e.service}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{e.requests}</TableCell>
                  <TableCell className="text-right tabular-nums">{e.avg_ms}</TableCell>
                  <TableCell className="text-right tabular-nums">{e.p95_ms}</TableCell>
                  <TableCell className="text-right tabular-nums">{e.max_ms}</TableCell>
                  <TableCell className={cn("text-right tabular-nums", e.errors > 0 && "text-destructive")}>
                    {e.errors}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <h2 className="mt-2 text-lg font-bold tracking-tight">Recent Requests</h2>
      {requests.length === 0 ? (
        <EmptyState icon={Activity}>No requests yet. Browse around the app and they'll show up here.</EmptyState>
      ) : (
        <Card>
          <CardContent className="overflow-x-auto">
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Time</TableHead>
                  <TableHead>Request</TableHead>
                  <TableHead>Service</TableHead>
                  <TableHead>User</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">ms</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {requests.map((r, i) => (
                  <TableRow key={`${r.at}-${i}`}>
                    <TableCell className="text-xs whitespace-nowrap text-muted-foreground">{timeOf(r.at)}</TableCell>
                    <TableCell className="max-w-72 truncate font-mono text-xs" title={r.path}>
                      <span className="mr-2 font-semibold text-primary">{r.method}</span>
                      {r.path}
                    </TableCell>
                    <TableCell className="capitalize">{r.service}</TableCell>
                    <TableCell className="text-muted-foreground">{r.user ?? "—"}</TableCell>
                    <TableCell>
                      <StatusBadge status={r.status} />
                    </TableCell>
                    <TableCell className="text-right tabular-nums">{r.duration_ms}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
