import { Music } from "lucide-react";
import { cn } from "@/lib/utils";

const sizes = {
  sm: "size-12",
  md: "size-16",
  lg: "size-28 sm:size-36",
  xl: "size-48 sm:size-52",
  fill: "aspect-square w-full",
};

export default function AlbumArt({ src, alt = "", size = "md", className }) {
  const classes = cn("shrink-0 rounded-md bg-secondary ring-1 ring-foreground/10", sizes[size], className);
  if (!src) {
    return (
      <div className={cn(classes, "grid place-items-center text-primary")} aria-hidden="true">
        <Music className="size-1/3" />
      </div>
    );
  }
  return <img className={cn(classes, "object-cover")} src={src} alt={alt} loading="lazy" />;
}
