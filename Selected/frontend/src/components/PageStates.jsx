import { CircleAlert } from "lucide-react";
import { Alert, AlertDescription } from "@/components/ui/alert";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";

export function ErrorAlert({ children }) {
  return (
    <Alert variant="destructive">
      <CircleAlert />
      <AlertDescription className="text-destructive">{children}</AlertDescription>
    </Alert>
  );
}

export function ListSkeleton({ rows = 3 }) {
  return (
    <div className="grid gap-3" aria-label="Loading">
      {Array.from({ length: rows }, (_, i) => (
        <Card key={i} size="sm">
          <CardContent className="flex gap-3">
            <Skeleton className="size-16 rounded-md" />
            <div className="grid flex-1 content-start gap-2 pt-1">
              <Skeleton className="h-4 w-1/3" />
              <Skeleton className="h-4 w-2/3" />
              <Skeleton className="h-3 w-24" />
            </div>
          </CardContent>
        </Card>
      ))}
    </div>
  );
}

export function EmptyState({ icon: Icon, children }) {
  return (
    <div className="grid justify-items-center gap-2 rounded-xl border border-dashed bg-card/50 px-6 py-8 text-center text-muted-foreground">
      {Icon && <Icon className="size-8 text-primary/60" />}
      <div>{children}</div>
    </div>
  );
}
