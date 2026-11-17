import { NavLink } from "react-router-dom";
import { Activity, House, Search, User } from "lucide-react";
import { useAuth } from "@/auth.jsx";
import { cn } from "@/lib/utils";

export const navItems = [
  { to: "/", label: "Home", Icon: House, end: true },
  { to: "/search", label: "Search", Icon: Search },
  { to: "/profile", label: "Profile", Icon: User },
  { to: "/monitor", label: "Monitor", Icon: Activity, adminOnly: true },
];

/** Nav links the current user may see. The Server Monitor is for admins only. */
export function useNavItems() {
  const { isAdmin } = useAuth();
  return navItems.filter((item) => !item.adminOnly || isAdmin);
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
