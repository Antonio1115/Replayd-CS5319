import { NavLink } from "react-router-dom";
import { Activity, House, Search, ShieldCheck, User, Users } from "lucide-react";
import { useAuth } from "@/auth.jsx";
import { cn } from "@/lib/utils";

export const navItems = [
  { to: "/", label: "Home", Icon: House, end: true },
  { to: "/search", label: "Search", Icon: Search },
  { to: "/friends", label: "Friends", Icon: Users, authOnly: true },
  { to: "/profile", label: "Profile", Icon: User },
  { to: "/moderation", label: "Moderation", Icon: ShieldCheck, adminOnly: true },
  { to: "/monitor", label: "Monitor", Icon: Activity, adminOnly: true },
];

/** Nav links the current user may see. Friends needs an account; Moderation and the Server Monitor are for admins. */
export function useNavItems() {
  const { user, isAdmin } = useAuth();
  return navItems.filter((item) => (!item.adminOnly || isAdmin) && (!item.authOnly || user));
}

/** Tab bar for phones. On wider screens the same links are in the top bar. */
export default function BottomNav() {
  const items = useNavItems();
  return (
    <nav
      className="fixed inset-x-0 bottom-0 z-20 grid border-t bg-card/95 backdrop-blur md:hidden"
      style={{ gridTemplateColumns: `repeat(${items.length}, minmax(0, 1fr))` }}
    >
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
