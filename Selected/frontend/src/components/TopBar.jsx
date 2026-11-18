import { Link, NavLink, useNavigate } from "react-router-dom";
import { Disc3, LogOut, Server } from "lucide-react";
import { useAuth } from "@/auth.jsx";
import { cn } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useNavItems } from "@/components/BottomNav.jsx";
import UserAvatar from "@/components/UserAvatar.jsx";
import ThemeToggle from "@/components/ThemeToggle.jsx";

export default function TopBar() {
  const { user, logout, avatarUrl } = useAuth();
  const navigate = useNavigate();
  const navItems = useNavItems();

  return (
    // Mostly see-through, so the page's violet/pink glow carries on behind the bar instead of stopping at it;
    // the blur keeps it readable when content scrolls underneath.
    <header className="sticky top-0 z-20 border-b border-foreground/[0.06] bg-background/45 backdrop-blur-xl backdrop-saturate-150">
      <div className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-2.5 sm:px-6">
        <Link to="/" className="flex items-center gap-1.5 text-lg font-extrabold tracking-tight">
          <span className="grid size-7 place-items-center rounded-full bg-brand text-primary-foreground shadow-sm shadow-primary/30">
            <Disc3 className="size-4.5" />
          </span>
          <span className="text-brand">Replayd</span>
        </Link>
        {user?.is_admin && (
          <Badge variant="outline" className="hidden border-primary/40 text-primary sm:inline-flex">
            Admin
          </Badge>
        )}
        <Badge
          variant="secondary"
          className="hidden sm:inline-flex"
          title="This build handles each request directly: services call each other and respond when all work is done"
        >
          <Server data-icon="inline-start" />
          Client-Server
        </Badge>

        <nav className="ml-6 hidden items-center gap-1 md:flex" aria-label="Main">
          {navItems.map(({ to, label, Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  "flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground",
                  isActive && "bg-secondary text-secondary-foreground"
                )
              }
            >
              <Icon className="size-4" />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="ml-auto flex items-center gap-1">
          <ThemeToggle />
          {user ? (
            <>
              <Button
                variant="ghost"
                size="sm"
                aria-label="Log out"
                className="text-muted-foreground"
                onClick={async () => {
                  await logout();
                  navigate("/");
                }}
              >
                <LogOut data-icon="inline-start" />
                <span className="hidden sm:inline">Log out</span>
              </Button>
              <Link to={`/u/${user.username}`} aria-label="My profile">
                <UserAvatar name={user.username} src={avatarUrl} size="sm" />
              </Link>
            </>
          ) : (
            <Button asChild size="sm">
              <Link to="/login">Log in</Link>
            </Button>
          )}
        </div>
      </div>
    </header>
  );
}
