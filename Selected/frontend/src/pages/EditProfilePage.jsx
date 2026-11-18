import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Camera, Loader2, Trash2, X } from "lucide-react";
import { api } from "@/api.js";
import { useAuth } from "@/auth.jsx";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import AlbumArt from "@/components/AlbumArt.jsx";
import AccountSettings from "@/components/AccountSettings.jsx";
import LastfmSettings from "@/components/LastfmSettings.jsx";
import PrivacySettings from "@/components/PrivacySettings.jsx";
import UserAvatar from "@/components/UserAvatar.jsx";
import { ErrorAlert, ListSkeleton } from "@/components/PageStates.jsx";

const MAX_INPUT_BYTES = 15 * 1024 * 1024;
const AVATAR_SIZE = 256;

/** Center-crop an image file to a square and shrink it, so uploads stay small. */
async function toSquareJpeg(file) {
  const bitmap = await createImageBitmap(file);
  const side = Math.min(bitmap.width, bitmap.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = AVATAR_SIZE;
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff"; // transparent PNGs would otherwise turn black as JPEG
  ctx.fillRect(0, 0, AVATAR_SIZE, AVATAR_SIZE);
  ctx.drawImage(bitmap, (bitmap.width - side) / 2, (bitmap.height - side) / 2, side, side, 0, 0, AVATAR_SIZE, AVATAR_SIZE);
  bitmap.close?.();
  return canvas.toDataURL("image/jpeg", 0.85);
}

function AvatarEditor() {
  const { user, avatarUrl, setAvatarUrl } = useAuth();
  const input = useRef(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function choose(event) {
    const file = event.target.files?.[0];
    event.target.value = ""; // allow picking the same file again
    if (!file) return;
    if (!file.type.startsWith("image/")) return setError("Choose an image file.");
    if (file.size > MAX_INPUT_BYTES) return setError("That image is too large (max 15 MB).");
    setBusy(true);
    setError("");
    try {
      const { avatar_url } = await api.uploadAvatar(await toSquareJpeg(file));
      setAvatarUrl(avatar_url);
    } catch (err) {
      setError(err.message || "Could not read that image.");
    } finally {
      setBusy(false);
    }
  }

  async function remove() {
    setBusy(true);
    setError("");
    try {
      await api.deleteAvatar();
      setAvatarUrl(null);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Profile Picture</CardTitle>
        <CardDescription>Saved as soon as you pick one. It's cropped to a square.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-3">
        <div className="flex items-center gap-4">
          <button
            type="button"
            className="group relative rounded-full outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
            onClick={() => input.current?.click()}
            disabled={busy}
            aria-label="Change profile picture"
          >
            <UserAvatar name={user.username} src={avatarUrl} size="lg" />
            <span className="absolute inset-0 grid place-items-center rounded-full bg-black/45 text-white opacity-0 transition-opacity group-hover:opacity-100 group-focus-visible:opacity-100">
              {busy ? <Loader2 className="size-6 animate-spin" /> : <Camera className="size-6" />}
            </span>
          </button>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="secondary" onClick={() => input.current?.click()} disabled={busy}>
              {busy ? <Loader2 data-icon="inline-start" className="animate-spin" /> : <Camera data-icon="inline-start" />}
              {avatarUrl ? "Change Photo" : "Upload Photo"}
            </Button>
            {avatarUrl && (
              <Button type="button" variant="ghost" onClick={remove} disabled={busy}>
                <Trash2 data-icon="inline-start" />
                Remove
              </Button>
            )}
          </div>
          <input ref={input} type="file" accept="image/png,image/jpeg,image/webp,image/*" className="hidden" onChange={choose} />
        </div>
        {error && <ErrorAlert>{error}</ErrorAlert>}
      </CardContent>
    </Card>
  );
}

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

  if (!form) {
    return (
      <div className="mx-auto w-full max-w-2xl">{error ? <ErrorAlert>{error}</ErrorAlert> : <ListSkeleton rows={2} />}</div>
    );
  }

  return (
    <div className="mx-auto grid w-full max-w-2xl gap-4">
    <form className="grid gap-4" onSubmit={save}>
      <h1 className="text-xl font-bold">Edit Profile</h1>

      <AvatarEditor />
      <LastfmSettings />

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

    {/* These save on their own, separately from the profile form above. */}
    <h2 className="mt-4 text-lg font-bold tracking-tight">Privacy &amp; account</h2>
    <PrivacySettings />
    <AccountSettings />
    </div>
  );
}
