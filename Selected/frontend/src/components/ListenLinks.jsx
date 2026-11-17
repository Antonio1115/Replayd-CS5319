import { ExternalLink } from "lucide-react";
import { cn } from "@/lib/utils";
import { spotifySearchUrl } from "@/lib/spotify.js";
import { Button } from "@/components/ui/button";

/** Links out to listen to the full album or song on Spotify or Apple Music. */
export default function ListenLinks({ title, artist, appleUrl, size = "sm", className }) {
  return (
    <div className={cn("flex flex-wrap gap-2", className)}>
      <Button asChild variant="outline" size={size}>
        <a href={spotifySearchUrl(title, artist)} target="_blank" rel="noreferrer">
          <ExternalLink data-icon="inline-start" />
          Open in Spotify
        </a>
      </Button>
      {appleUrl && (
        <Button asChild variant="outline" size={size}>
          <a href={appleUrl} target="_blank" rel="noreferrer">
            <ExternalLink data-icon="inline-start" />
            Apple Music
          </a>
        </Button>
      )}
    </div>
  );
}
