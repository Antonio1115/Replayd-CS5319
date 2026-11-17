import { useEffect, useState } from "react";
import { CircleCheck, CircleX, Clock, Radio } from "lucide-react";
import { api } from "@/api.js";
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

function DeliveryBadge({ delivery }) {
  const ok = delivery.status === "delivered";
  return (
    <Badge
      variant={ok ? "secondary" : "destructive"}
      title={delivery.error || `${delivery.attempts} attempt(s)`}
      className="font-normal"
    >
      {ok ? <CircleCheck data-icon="inline-start" /> : <CircleX data-icon="inline-start" />}
      {delivery.subscriber} · {delivery.latency_ms} ms
    </Badge>
  );
}

export default function EventsPage() {
  const [events, setEvents] = useState([]);
  const [subscriptions, setSubscriptions] = useState({});
  const [stats, setStats] = useState([]);
  const [error, setError] = useState("");
  const [live, setLive] = useState(true);

  useEffect(() => {
    api.eventSubscriptions().then(setSubscriptions).catch((err) => setError(err.message));
  }, []);

  useEffect(() => {
    let cancelled = false;
    const refresh = () =>
      Promise.all([api.events(40), api.eventStats()])
        .then(([e, s]) => {
          if (cancelled) return;
          setEvents(e);
          setStats(s);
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

  return (
    <div className="grid gap-4">
      <div className="flex items-start justify-between gap-4">
        <div className="grid gap-1">
          <h1 className="text-xl font-bold">Event Router Monitor</h1>
          <p className="text-sm text-muted-foreground">
            Services never call each other directly. Each one publishes events to the router, and the router
            delivers them to every subscriber.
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

      <div className="grid gap-4 lg:grid-cols-2 lg:items-start">
      <Card>
        <CardHeader>
          <CardTitle>Subscriptions</CardTitle>
          <CardDescription>Which services receive each event type.</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Event</TableHead>
                <TableHead>Subscribers</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {Object.entries(subscriptions).map(([type, subscribers]) => (
                <TableRow key={type}>
                  <TableCell className="font-mono text-xs">{type}</TableCell>
                  <TableCell>
                    <div className="flex flex-wrap gap-1">
                      {subscribers.map((s) => (
                        <Badge key={s} variant="secondary" className="capitalize">
                          {s}
                        </Badge>
                      ))}
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Delivery Stats</CardTitle>
          <CardDescription>Time from publish to handler completion, per subscriber.</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Subscriber</TableHead>
                <TableHead className="text-right">Deliveries</TableHead>
                <TableHead className="text-right">Avg ms</TableHead>
                <TableHead className="text-right">Max ms</TableHead>
                <TableHead className="text-right">Failed</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {stats.length === 0 && (
                <TableRow>
                  <TableCell colSpan={5} className="text-muted-foreground">
                    No deliveries yet.
                  </TableCell>
                </TableRow>
              )}
              {stats.map((s) => (
                <TableRow key={s.subscriber}>
                  <TableCell className="capitalize">{s.subscriber}</TableCell>
                  <TableCell className="text-right tabular-nums">{s.deliveries}</TableCell>
                  <TableCell className="text-right tabular-nums">{s.avg_latency_ms}</TableCell>
                  <TableCell className="text-right tabular-nums">{s.max_latency_ms}</TableCell>
                  <TableCell className={cn("text-right tabular-nums", s.failed > 0 && "text-destructive")}>
                    {s.failed}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
      </div>

      <h2 className="mt-2 text-lg font-semibold">Recent Events</h2>
      {events.length === 0 && (
        <EmptyState icon={Radio}>No events yet. Register, follow someone, or post a review.</EmptyState>
      )}
      <div className="grid gap-3 lg:grid-cols-2 lg:items-start">
        {events.map((event) => (
          <Card key={event.event_id} size="sm">
            <CardContent className="grid gap-2">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <span className="font-mono text-sm font-semibold text-primary">{event.type}</span>
                <span className="text-xs text-muted-foreground">
                  from <span className="font-medium capitalize text-foreground">{event.source}</span> ·{" "}
                  {timeOf(event.timestamp)}
                </span>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {event.deliveries.length === 0 && (subscriptions[event.type]?.length ?? 0) > 0 && (
                  <Badge variant="outline" className="border-warning-foreground/30 bg-warning font-normal text-warning-foreground">
                    <Clock data-icon="inline-start" />
                    queued…
                  </Badge>
                )}
                {event.deliveries.map((d) => (
                  <DeliveryBadge key={d.subscriber} delivery={d} />
                ))}
              </div>
              <details className="group">
                <summary className="cursor-pointer text-xs text-muted-foreground hover:text-foreground">
                  Payload · <code>{event.event_id.slice(0, 8)}</code>
                </summary>
                <pre className="mt-2 overflow-x-auto rounded-md bg-muted p-3 text-xs">
                  {JSON.stringify(event.payload, null, 2)}
                </pre>
              </details>
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
