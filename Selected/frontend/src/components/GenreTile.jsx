import { Link } from "react-router-dom";

/** Colored genre card with a tilted album cover, like Spotify's "Browse all" tiles. */
export default function GenreTile({ genre }) {
  return (
    <Link
      to={`/genre/${genre.slug}`}
      className="group relative block aspect-[16/10] overflow-hidden rounded-lg p-3 text-white shadow-sm outline-none transition-transform hover:scale-[1.02] focus-visible:ring-3 focus-visible:ring-ring/50"
      style={{ background: `linear-gradient(135deg, oklch(0.55 0.17 ${genre.hue}), oklch(0.4 0.15 ${genre.hue + 20}))` }}
    >
      <span className="relative z-10 text-lg font-bold leading-tight drop-shadow-sm sm:text-xl">{genre.name}</span>
      {genre.cover_url && (
        <img
          src={genre.cover_url}
          alt=""
          loading="lazy"
          className="absolute -right-3 -bottom-2 size-[45%] rotate-[25deg] rounded-md shadow-lg transition-transform group-hover:rotate-[20deg]"
        />
      )}
    </Link>
  );
}
