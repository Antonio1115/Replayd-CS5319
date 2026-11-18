import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { api } from "@/api.js";
import { useAuth } from "@/auth.jsx";

/*
 * App-wide preview player. It plays the 30-second iTunes previews with a plain <audio> element and
 * keeps playing while you move between pages. The audio streams straight from Apple to the browser.
 * For full songs, the UI links out to Spotify and Apple Music instead.
 */

const PlayerContext = createContext(null);

export function PlayerProvider({ children }) {
  const { user } = useAuth();
  const audio = useMemo(() => new Audio(), []);
  const [queue, setQueue] = useState([]);
  const [index, setIndex] = useState(0);
  const [playToken, setPlayToken] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [loading, setLoading] = useState(false);
  const [position, setPosition] = useState(0);
  const [duration, setDuration] = useState(0);
  const [notice, setNotice] = useState("");
  const [loadingItemId, setLoadingItemId] = useState(null);
  // The album or song the current queue came from, so its play buttons can show "pause".
  const [sourceId, setSourceId] = useState(null);
  const tracksCache = useRef(new Map());

  // Listeners are registered once, so they read the latest queue through refs.
  const live = useRef({});
  live.current = { queue, index };
  const nextRef = useRef(() => {});

  const canPlay = useCallback((track) => Boolean(track?.preview_url), []);

  useEffect(() => {
    const onTime = () => setPosition(audio.currentTime * 1000);
    const onMeta = () => setDuration(audio.duration * 1000);
    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    const onEnded = () => nextRef.current();
    audio.addEventListener("timeupdate", onTime);
    audio.addEventListener("loadedmetadata", onMeta);
    audio.addEventListener("play", onPlay);
    audio.addEventListener("pause", onPause);
    audio.addEventListener("ended", onEnded);
    return () => {
      audio.removeEventListener("timeupdate", onTime);
      audio.removeEventListener("loadedmetadata", onMeta);
      audio.removeEventListener("play", onPlay);
      audio.removeEventListener("pause", onPause);
      audio.removeEventListener("ended", onEnded);
    };
  }, [audio]);

  // Start the requested track whenever playToken changes.
  useEffect(() => {
    const track = queue[index];
    if (!track) return;
    let cancelled = false;
    setPosition(0);
    setDuration(30000);
    setLoading(true);
    audio.src = track.preview_url;
    audio
      .play()
      .then(() => {
        // Friends see what you listen to (best effort; playback doesn't depend on it).
        if (user && !cancelled) api.recordListen(track).catch(() => {});
      })
      .catch((err) => {
        if (cancelled) return;
        // Autoplay can be blocked until the user clicks something; the play button still works.
        if (err.name !== "NotAllowedError") setNotice("Couldn't play this preview.");
        setPlaying(false);
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playToken]);

  const findPlayable = (tracks, from, step) => {
    for (let i = from; i >= 0 && i < tracks.length; i += step) if (tracks[i]?.preview_url) return i;
    return -1;
  };

  const playQueue = useCallback((tracks, startIndex = 0, source = null) => {
    const start = findPlayable(tracks, startIndex, 1);
    if (start === -1) {
      setNotice("No previews are available for this. Try Open in Spotify or Apple Music.");
      return;
    }
    setNotice("");
    setSourceId(source);
    setQueue(tracks);
    setIndex(start);
    setPlayToken((t) => t + 1);
  }, []);

  const loadTracks = useCallback(async (itemId) => {
    if (!tracksCache.current.has(itemId)) tracksCache.current.set(itemId, await api.tracks(itemId));
    return tracksCache.current.get(itemId);
  }, []);

  const playItem = useCallback(
    async (item) => {
      setLoadingItemId(item.item_id);
      try {
        const data = await loadTracks(item.item_id);
        playQueue(
          data.tracks.map((t) => ({ ...t, artwork_url: t.artwork_url || item.artwork_url })),
          0,
          item.item_id
        );
      } catch (err) {
        setNotice(err.message);
      } finally {
        setLoadingItemId(null);
      }
    },
    [loadTracks, playQueue]
  );

  function step(direction) {
    const { queue: q, index: i } = live.current;
    const target = findPlayable(q, i + direction, direction);
    if (target === -1) {
      if (direction > 0) audio.pause();
      return;
    }
    setIndex(target);
    setPlayToken((t) => t + 1);
  }
  const next = () => step(1);
  nextRef.current = next;

  function prev() {
    // Like most players: "previous" restarts the song unless you're near its start.
    if (audio.currentTime > 3) return seek(0);
    step(-1);
  }

  function toggle() {
    if (audio.paused) audio.play().catch(() => {});
    else audio.pause();
  }

  function seek(ms) {
    audio.currentTime = ms / 1000;
    setPosition(ms);
  }

  function close() {
    audio.pause();
    setQueue([]);
    setSourceId(null);
    setNotice("");
  }

  const current = queue[index] || null;
  const value = {
    current,
    queue,
    index,
    playing,
    loading,
    position,
    duration,
    notice,
    loadingItemId,
    sourceId,
    isActive: (itemId) => Boolean(current) && (sourceId === itemId || current.item_id === itemId),
    hasNext: findPlayable(queue, index + 1, 1) !== -1,
    canPlay,
    loadTracks,
    playQueue,
    playItem,
    toggle,
    next,
    prev,
    seek,
    close,
    dismissNotice: () => setNotice(""),
  };
  return <PlayerContext.Provider value={value}>{children}</PlayerContext.Provider>;
}

export function usePlayer() {
  return useContext(PlayerContext);
}

export function formatTime(ms) {
  if (!ms || !Number.isFinite(ms)) return "0:00";
  const total = Math.floor(ms / 1000);
  return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
}
