import React, {useEffect, useState} from 'react';
import {cancelRender, continueRender, delayRender} from 'remotion';
import {loadFont} from '@remotion/fonts';
// Bundled from npm (@fontsource-variable), so rendering needs no network.
import outfitUrl from '@fontsource-variable/outfit/files/outfit-latin-wght-normal.woff2';
import interUrl from '@fontsource-variable/inter/files/inter-latin-wght-normal.woff2';
import monoUrl from '@fontsource-variable/jetbrains-mono/files/jetbrains-mono-latin-wght-normal.woff2';

let loading: Promise<unknown> | null = null;

const loadBrandFonts = () => {
  loading ??= Promise.all([
    loadFont({family: 'Outfit', url: outfitUrl, weight: '100 900'}),
    loadFont({family: 'Inter', url: interUrl, weight: '100 900'}),
    loadFont({family: 'JetBrains Mono', url: monoUrl, weight: '100 800'}),
  ]);
  return loading;
};

/**
 * Renders its children only once the brand fonts are in. Headlines measure
 * their text to fit the safe area, and a measurement taken with a fallback
 * font would be cached and wrong for the whole render.
 */
export const FontGate: React.FC<{children: React.ReactNode}> = ({children}) => {
  const [handle] = useState(() => delayRender('Loading brand fonts'));
  const [ready, setReady] = useState(false);

  useEffect(() => {
    loadBrandFonts().then(() => setReady(true), (err) => cancelRender(err));
  }, []);

  // Released after the commit, so the first captured frame has the real layout.
  useEffect(() => {
    if (ready) continueRender(handle);
  }, [ready, handle]);

  return ready ? <>{children}</> : null;
};
