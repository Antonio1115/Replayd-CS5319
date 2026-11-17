import { useState } from "react";
import { Star } from "lucide-react";
import { cn } from "@/lib/utils";

const sizes = { xs: "size-3", sm: "size-4", md: "size-5" };

export function Stars({ value, size = "md", className }) {
  const rounded = Math.round((value ?? 0) * 2) / 2;
  const icon = sizes[size];
  return (
    <span
      className={cn("inline-flex items-center gap-0.5", className)}
      role="img"
      aria-label={`${value ?? 0} out of 5 stars`}
    >
      {[1, 2, 3, 4, 5].map((i) => {
        const fill = rounded >= i ? "100%" : rounded >= i - 0.5 ? "50%" : null;
        return (
          <span key={i} className="relative inline-flex">
            <Star className={cn(icon, "fill-muted text-muted-foreground/30")} />
            {fill && (
              <span className="absolute inset-y-0 left-0 overflow-hidden" style={{ width: fill }}>
                <Star className={cn(icon, "fill-star text-star")} />
              </span>
            )}
          </span>
        );
      })}
    </span>
  );
}

export function StarInput({ value, onChange }) {
  const [hover, setHover] = useState(0);
  const shown = hover || value;
  return (
    <div className="flex gap-1" onMouseLeave={() => setHover(0)}>
      {[1, 2, 3, 4, 5].map((i) => (
        <button
          key={i}
          type="button"
          className="rounded-md p-0.5 transition-transform outline-none hover:scale-110 focus-visible:ring-3 focus-visible:ring-ring/50"
          onMouseEnter={() => setHover(i)}
          onClick={() => onChange(i)}
          aria-label={`${i} star${i > 1 ? "s" : ""}`}
          aria-pressed={value === i}
        >
          <Star
            className={cn(
              "size-8 transition-colors",
              shown >= i ? "fill-star text-star" : "fill-muted text-muted-foreground/30"
            )}
          />
        </button>
      ))}
    </div>
  );
}
