import { cn } from "@/lib/utils";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";

const sizes = {
  sm: { root: "size-8", text: "text-sm" },
  md: { root: "size-12", text: "text-lg" },
  lg: { root: "size-20", text: "text-3xl" },
};

export default function UserAvatar({ name = "?", size = "md", className }) {
  return (
    <Avatar className={cn(sizes[size].root, className)}>
      <AvatarFallback
        className={cn("bg-secondary font-semibold text-secondary-foreground ring-2 ring-primary/40", sizes[size].text)}
      >
        {name.charAt(0).toUpperCase()}
      </AvatarFallback>
    </Avatar>
  );
}
