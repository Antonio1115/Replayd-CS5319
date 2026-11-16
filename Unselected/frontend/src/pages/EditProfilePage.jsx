import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Loader2, X } from "lucide-react";
import { api } from "@/api.js";
import { useAuth } from "@/auth.jsx";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import AlbumArt from "@/components/AlbumArt.jsx";
import { ErrorAlert, ListSkeleton } from "@/components/PageStates.jsx";

export default function EditProfilePage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState(null);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    api
      .getProfile(user.username)
      .then((p) => setForm({ display_name: p.display_name, bio: p.bio, favorite_albums: p.favorite_albums }))
      .catch((err) => setError(err.message));
  }, [user.username]);

  async function save(event) {
    event.preventDefault();
    setSaving(true);
    setError("");
    try {
      await api.updateProfile(form);
      navigate(`/u/${user.username}`);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  if (!form) return error ? <ErrorAlert>{error}</ErrorAlert> : <ListSkeleton rows={2} />;

  return (
    <form className="grid gap-4" onSubmit={save}>
      <h1 className="text-xl font-bold">Edit Profile</h1>

      <Card>
        <CardContent className="grid gap-4">
          <div className="grid gap-2">
            <Label htmlFor="display-name">Display name</Label>
            <Input
              id="display-name"
              value={form.display_name}
              maxLength={40}
              onChange={(e) => setForm({ ...form, display_name: e.target.value })}
            />
          </div>
          <div className="grid gap-2">
            <Label htmlFor="bio">Bio</Label>
            <Textarea
              id="bio"
              value={form.bio}
              maxLength={280}
              rows={3}
              onChange={(e) => setForm({ ...form, bio: e.target.value })}
            />
            <span className="justify-self-end text-xs text-muted-foreground">{form.bio.length}/280</span>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Top 4 Albums</CardTitle>
          <CardDescription>
            Open any album and press “Add to My Top 4”.{" "}
            <Link to="/search?type=album" className="font-medium text-primary hover:underline">
              Search albums
            </Link>
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-2">
          {form.favorite_albums.length === 0 && (
            <p className="text-muted-foreground">No favorite albums yet.</p>
          )}
          {form.favorite_albums.map((album) => (
            <div key={album.item_id} className="flex items-center gap-3 rounded-lg border p-2">
              <AlbumArt src={album.artwork_url} alt={album.title} size="sm" />
              <div className="grid min-w-0 flex-1">
                <span className="truncate font-medium">{album.title}</span>
                <span className="truncate text-xs text-muted-foreground">{album.artist}</span>
              </div>
              <Button
                type="button"
                variant="ghost"
                size="icon-sm"
                aria-label={`Remove ${album.title}`}
                onClick={() =>
                  setForm({ ...form, favorite_albums: form.favorite_albums.filter((f) => f.item_id !== album.item_id) })
                }
              >
                <X />
              </Button>
            </div>
          ))}
        </CardContent>
      </Card>

      {error && <ErrorAlert>{error}</ErrorAlert>}
      <div className="grid grid-cols-2 gap-2">
        <Button type="button" variant="outline" size="lg" onClick={() => navigate(-1)}>
          Cancel
        </Button>
        <Button type="submit" size="lg" disabled={saving}>
          {saving && <Loader2 data-icon="inline-start" className="animate-spin" />}
          {saving ? "Saving…" : "Save Profile"}
        </Button>
      </div>
    </form>
  );
}
