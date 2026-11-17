import { cn } from "@/lib/utils";
import { Avatar, AvatarFallback, AvatarImage } from "@/components/ui/avatar";

const sizes = {
  xs: { root: "size-6", text: "text-xs" },
  sm: { root: "size-8", text: "text-sm" },
  md: { root: "size-12", text: "text-lg" },
  lg: { root: "size-20", text: "text-3xl" },
  xl: { root: "size-24 sm:size-28", text: "text-4xl" },
};

export default function UserAvatar({ name = "?", src, size = "md", className }) {
  return (
    <Avatar className={cn(sizes[size].root, className)}>
      {src && <AvatarImage src={src} alt={`${name}'s profile picture`} />}
      <AvatarFallback
        className={cn("bg-secondary font-semibold text-secondary-foreground ring-2 ring-primary/40", sizes[size].text)}
      >
        {name.charAt(0).toUpperCase()}
      </AvatarFallback>
    </Avatar>
  );
}
