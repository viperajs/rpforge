import { useEffect, useRef, useState } from 'react';
import Icon from '../Icon';

/** The hero's clip: real in-game footage of a heist built with RP Forge
 * (public/showcase/heist-ingame.mp4 — the owner's recording, cut to its
 * gameplay and re-encoded without sound; the "Real in-game footage" label is
 * in the picture itself). Muted and looping, it plays while it is on screen
 * and can be paused; with reduced motion it stays on its poster until the
 * visitor presses play. */
export default function GameClip() {
  const video = useRef<HTMLVideoElement>(null);
  const [playing, setPlaying] = useState(false);
  // Paused by the visitor: scrolling it back into view must not restart it.
  const held = useRef(false);

  useEffect(() => {
    const el = video.current;
    if (!el || typeof IntersectionObserver === 'undefined') return;
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) { held.current = true; return; }
    const io = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting && !held.current) el.play().catch(() => { /* autoplay refused: the poster stays */ });
      else el.pause();
    }, { threshold: 0.25 });
    io.observe(el);
    return () => io.disconnect();
  }, []);

  function toggle() {
    const el = video.current;
    if (!el) return;
    if (el.paused) {
      held.current = false;
      el.play().catch(() => { /* the poster stays */ });
    } else {
      held.current = true;
      el.pause();
    }
  }

  return (
    <figure className="frame frame-lit">
      <div className="clip-screen">
        <video
          ref={video}
          muted
          loop
          playsInline
          preload="metadata"
          poster="/showcase/heist-ingame.jpg"
          width={1280}
          height={720}
          onPlay={() => setPlaying(true)}
          onPause={() => setPlaying(false)}
          aria-label="In-game footage: a vault heist with a lockpick, a thermite and a cash-grab minigame, and the server's HUD"
        >
          <source src="/showcase/heist-ingame.mp4" type="video/mp4" />
        </video>
        <button
          type="button"
          className="clip-toggle"
          onClick={toggle}
          aria-pressed={!playing}
          aria-label={playing ? 'Pause the clip' : 'Play the clip'}
        >
          <Icon name={playing ? 'pause' : 'play'} />
        </button>
      </div>
      <figcaption className="frame-bar">
        <span className="live-dot" aria-hidden="true" />
        <span className="truncate"><b>Vault heist</b> for QBCore</span>
        <span className="ml-auto whitespace-nowrap">Built with RP Forge</span>
      </figcaption>
    </figure>
  );
}
