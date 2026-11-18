import { cn } from "@/lib/utils";

/** Pill-shaped filters, like the All / Music / Podcasts chips at the top of Spotify's Home. */
export default function FilterChips({ options, value, onChange, label = "Filter" }) {
  return (
    <div role="radiogroup" aria-label={label} className="flex flex-wrap gap-2">
      {options.map((option) => {
        const active = option.value === value;
        return (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={active}
            onClick={() => onChange(option.value)}
            className={cn(
              "rounded-full px-3.5 py-1.5 text-sm font-medium transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
              active
                ? "bg-brand text-primary-foreground shadow-sm shadow-primary/25"
                : "bg-secondary text-secondary-foreground hover:bg-secondary/70"
            )}
          >
            {option.label}
          </button>
        );
      })}
    </div>
  );
}
