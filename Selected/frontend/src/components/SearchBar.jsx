import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Search } from "lucide-react";
import { Input } from "@/components/ui/input";

export default function SearchBar({ initial = "", onSearch }) {
  const [term, setTerm] = useState(initial);
  const navigate = useNavigate();

  function submit(event) {
    event.preventDefault();
    const trimmed = term.trim();
    if (!trimmed) return;
    if (onSearch) onSearch(trimmed);
    else navigate(`/search?q=${encodeURIComponent(trimmed)}`);
  }

  return (
    <form className="relative" onSubmit={submit} role="search">
      <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted-foreground" />
      <Input
        value={term}
        onChange={(e) => setTerm(e.target.value)}
        placeholder="Search songs, albums, artists…"
        aria-label="Search"
        className="h-10 bg-card pl-9"
      />
    </form>
  );
}
