import { NavLink } from "react-router-dom";
import { House, Search, User, Zap } from "lucide-react";
import { cn } from "@/lib/utils";

const items = [
  { to: "/", label: "Home", Icon: House, end: true },
  { to: "/search", label: "Search", Icon: Search },
  { to: "/profile", label: "Profile", Icon: User },
  { to: "/events", label: "Events", Icon: Zap },
];

export default function BottomNav() {
  return (
    <nav className="fixed inset-x-0 bottom-0 z-20 mx-auto grid max-w-2xl grid-cols-4 border-t bg-card/95 backdrop-blur">
      {items.map(({ to, label, Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          className={({ isActive }) =>
            cn(
              "flex flex-col items-center gap-0.5 py-2 text-xs text-muted-foreground transition-colors hover:text-foreground",
              isActive && "font-semibold text-primary hover:text-primary"
            )
          }
        >
          {({ isActive }) => (
            <>
              <Icon className={cn("size-5", isActive && "fill-primary/15")} />
              {label}
            </>
          )}
        </NavLink>
      ))}
    </nav>
  );
}
