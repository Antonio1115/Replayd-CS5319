import { Link, useNavigate } from "react-router-dom";
import { Disc3, LogOut, Zap } from "lucide-react";
import { useAuth } from "@/auth.jsx";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import UserAvatar from "@/components/UserAvatar.jsx";

export default function TopBar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  return (
    <header className="sticky top-0 z-20 flex items-center gap-2 border-b bg-background/85 px-4 py-2.5 backdrop-blur">
      <Link to="/" className="flex items-center gap-1.5 text-lg font-bold tracking-tight text-primary">
        <Disc3 className="size-6" />
        Replayd
      </Link>
      <Badge
        variant="secondary"
        title="This build routes all service-to-service communication through an event router"
      >
        <Zap data-icon="inline-start" />
        Event-Driven
      </Badge>
      <div className="ml-auto flex items-center gap-1">
        {user ? (
          <>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                logout();
                navigate("/");
              }}
            >
              <LogOut data-icon="inline-start" />
              Log out
            </Button>
            <Link to={`/u/${user.username}`} aria-label="My profile">
              <UserAvatar name={user.username} size="sm" />
            </Link>
          </>
        ) : (
          <Button asChild size="sm">
            <Link to="/login">Log in</Link>
          </Button>
        )}
      </div>
    </header>
  );
}
