import { NavLink } from "react-router-dom";
import { House, Search, User } from "lucide-react";
import { cn } from "@/lib/utils";

export const navItems = [
  { to: "/", label: "Home", Icon: House, end: true },
  { to: "/search", label: "Search", Icon: Search },
  { to: "/profile", label: "Profile", Icon: User },
];

/** Nav links shown in the top bar and the phone tab bar. */
export function useNavItems() {
  return navItems;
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
