/** "Open in Spotify" link: Spotify's own search page for the item. Free, and needs no Spotify account. */
export function spotifySearchUrl(title, artist) {
  const cleaned = title
    .replace(/\s+-\s+(Single|EP)$/i, "")
    .replace(/\s+\([^)]*(Edition|Version|Remaster|Deluxe)[^)]*\)/i, "");
  return `https://open.spotify.com/search/${encodeURIComponent(`${cleaned} ${artist}`)}`;
}
