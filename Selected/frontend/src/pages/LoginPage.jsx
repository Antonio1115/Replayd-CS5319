import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Disc3 } from "lucide-react";
import { useAuth } from "@/auth.jsx";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Separator } from "@/components/ui/separator";
import { ErrorAlert } from "@/components/PageStates.jsx";

export default function LoginPage() {
  const { login, register } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(action) {
    setError("");
    setBusy(true);
    try {
      await action(username.trim(), password);
      navigate(location.state?.from || "/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="relative isolate grid min-h-[calc(100vh-2rem)] place-items-center">
      {/* Soft purple glow behind the form. */}
      <div
        aria-hidden="true"
        className="pointer-events-none fixed inset-0 -z-10 bg-[radial-gradient(ellipse_at_top,var(--color-primary)_0%,transparent_60%)] opacity-20 dark:opacity-30"
      />
      <div className="grid w-full max-w-sm justify-items-center gap-6">
        <div className="grid justify-items-center gap-3 text-center">
          <div className="grid size-28 place-items-center rounded-full bg-brand text-primary-foreground shadow-xl shadow-primary/30 ring-8 ring-secondary">
            <Disc3 className="size-12 animate-[spin_8s_linear_infinite] motion-reduce:animate-none" />
          </div>
          <div className="grid gap-1">
            <span className="text-brand text-3xl font-black tracking-tight">Replayd</span>
            <span className="text-sm text-muted-foreground">Rate, review and share the music you love.</span>
          </div>
        </div>

        <Card className="w-full">
          <CardHeader>
            <CardTitle className="text-lg">Welcome</CardTitle>
            <CardDescription>Log in or create an account to rate and review music.</CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-4"
              onSubmit={(e) => {
                e.preventDefault();
                run(login);
              }}
            >
              <div className="grid gap-2">
                <Label htmlFor="username">Username</Label>
                <Input
                  id="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  autoComplete="username"
                  required
                />
              </div>
              <div className="grid gap-2">
                <Label htmlFor="password">Password</Label>
                <Input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete="current-password"
                  required
                />
              </div>
              {location.state?.notice && !error && (
                <p className="rounded-md bg-secondary px-3 py-2 text-sm text-secondary-foreground">{location.state.notice}</p>
              )}
              {error && <ErrorAlert>{error}</ErrorAlert>}
              <Button type="submit" size="lg" disabled={busy}>
                Log in
              </Button>
              <div className="flex items-center gap-3 text-xs text-muted-foreground">
                <Separator className="flex-1" />
                new here?
                <Separator className="flex-1" />
              </div>
              <Button
                type="button"
                variant="secondary"
                size="lg"
                disabled={busy || !username || !password}
                onClick={() =>
                  password.length < 8
                    ? setError("Passwords need at least 8 characters.")
                    : password.toLowerCase() === username.trim().toLowerCase()
                      ? setError("Your password can't be the same as your username.")
                      : run(register)
                }
              >
                Create Account
              </Button>
              <p className="text-center text-xs text-muted-foreground">
                New passwords need at least 8 characters. By creating an account you agree to the{" "}
                <Link to="/privacy" className="font-medium text-primary hover:underline">
                  Privacy Policy
                </Link>
                .
              </p>
            </form>
          </CardContent>
        </Card>

        <Button asChild variant="link" size="sm" className="text-muted-foreground">
          <Link to="/">Continue browsing without an account</Link>
        </Button>
      </div>
    </div>
  );
}
