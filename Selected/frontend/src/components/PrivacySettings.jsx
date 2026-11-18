import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/api.js";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { ErrorAlert } from "@/components/PageStates.jsx";

const OPTIONS = [
  {
    key: "private_profile",
    label: "Private profile",
    help: "Only friends see your reviews, Top 4, bio and followers. Everyone else sees your name and picture. Your ratings still count, anonymously, toward album averages.",
  },
  {
    key: "share_listening",
    label: "Share what I play in Replayd",
    help: "Friends see previews you play. When off, Replayd doesn't record them at all. (Last.fm has its own switch above.)",
  },
  {
    key: "discoverable",
    label: "Show me in people search",
    help: "When off, people can still reach your profile from a link or your reviews, but won't find you by searching.",
  },
];

export default function PrivacySettings() {
  const [settings, setSettings] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .privacy()
      .then(setSettings)
      .catch((err) => setError(err.message));
  }, []);

  async function change(key, value) {
    const next = { ...settings, [key]: value };
    setSettings(next); // update right away; roll back if saving fails
    setError("");
    try {
      setSettings(await api.updatePrivacy(next));
    } catch (err) {
      setSettings(settings);
      setError(err.message);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Privacy</CardTitle>
        <CardDescription>
          Changes save immediately. See the{" "}
          <Link to="/privacy" className="font-medium text-primary hover:underline">
            privacy policy
          </Link>{" "}
          for what Replayd stores.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        {settings &&
          OPTIONS.map((option) => (
            <div key={option.key} className="flex items-start justify-between gap-4">
              <div className="grid gap-0.5">
                <Label htmlFor={option.key}>{option.label}</Label>
                <p className="text-xs text-muted-foreground">{option.help}</p>
              </div>
              <Switch
                id={option.key}
                checked={settings[option.key]}
                onCheckedChange={(value) => change(option.key, value)}
                className="mt-0.5 shrink-0"
              />
            </div>
          ))}
        {error && <ErrorAlert>{error}</ErrorAlert>}
      </CardContent>
    </Card>
  );
}
