import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { C } from "../data";
import type { Scene } from "../data";
import { MONO } from "../fonts";
import { useLayout } from "../layout";
import { Icon } from "../components/Icons";
import { Captions } from "../components/Captions";

type Tok = { text: string; color: string; bold?: boolean; italic?: boolean };

const KEYWORDS = new Set([
  "local", "function", "end", "if", "then", "else", "elseif", "return", "not", "and", "or",
  "nil", "true", "false", "for", "in", "do", "while", "repeat", "until", "break",
]);

/** A small Lua highlighter in the brand's oranges. */
const highlight = (line: string): Tok[] => {
  const out: Tok[] = [];
  const re = /(--.*$)|('(?:[^'\\]|\\.)*'?|"(?:[^"\\]|\\.)*"?)|(\b\d+(?:\.\d+)?\b)|([A-Za-z_][A-Za-z0-9_]*)|(\s+)|(.)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(line))) {
    const [all, comment, str, num, ident, space] = m;
    if (comment) out.push({ text: all, color: "#6E6E7A", italic: true });
    else if (str) out.push({ text: all, color: "#FDBA74" });
    else if (num) out.push({ text: all, color: C.accentLight });
    else if (ident) {
      const next = line.slice(re.lastIndex).trimStart()[0];
      if (KEYWORDS.has(all)) out.push({ text: all, color: C.accent, bold: true });
      else if (next === "(" || next === "{") out.push({ text: all, color: "#FFEDD5", bold: true });
      else out.push({ text: all, color: "#E4E4E7" });
    } else if (space) out.push({ text: all, color: "#E4E4E7" });
    else out.push({ text: all, color: "#A1A1AA" });
  }
  return out;
};

/** A ScriptForge-style editor panel with the Lua typing itself in. */
export const CodeScene: React.FC<{ scene: Scene }> = ({ scene }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const { vertical } = useLayout();
  const lines = (scene.code ?? "").split("\n");
  const total = lines.reduce((n, l) => n + l.length + 1, 0);
  const typeStart = 2;
  const typeEnd = scene.durationFrames - 26;
  const typed = Math.floor(interpolate(frame, [typeStart, typeEnd], [0, total], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }));
  const done = typed >= total;
  const panel = spring({ frame, fps, config: { damping: 15, stiffness: 120 } });
  const badge = spring({ frame: frame - typeEnd - 2, fps, config: { damping: 11, stiffness: 180 } });
  const fontSize = vertical ? 28 : 32;
  const lineH = fontSize * (vertical ? 1.75 : 1.6);

  // each row keeps its height from the start, so the panel never grows
  let offset = 0;
  const rows = lines.map((line) => {
    const row = { line, shown: Math.max(0, Math.min(line.length, typed - offset)), started: typed > offset };
    offset += line.length + 1;
    return row;
  });
  const cursorRow = done ? rows.length - 1 : Math.max(0, rows.filter((r) => r.started).length - 1);
  const blink = Math.floor(frame / 8) % 2 === 0;

  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          top: vertical ? 290 : 70,
          left: "50%",
          width: vertical ? 1000 : 1400,
          transform: `translateX(-50%) translateY(${(1 - panel) * 120}px) scale(${interpolate(panel, [0, 1], [0.9, 1])}) perspective(1600px) rotateX(${(1 - panel) * 12}deg)`,
          opacity: Math.min(1, panel * 1.4),
          borderRadius: 26,
          background: C.surface,
          border: "2px solid rgba(255,255,255,0.09)",
          boxShadow: `0 40px 120px rgba(0,0,0,0.7), 0 0 80px ${C.accent}22`,
          overflow: "hidden",
        }}
      >
        {/* title bar */}
        <div
          style={{
            display: "flex",
            alignItems: "center",
            gap: 18,
            padding: vertical ? "22px 28px" : "20px 30px",
            borderBottom: "2px solid rgba(255,255,255,0.07)",
            background: "rgba(255,255,255,0.02)",
            fontSize: vertical ? 28 : 28,
            fontWeight: 700,
          }}
        >
          <div style={{ display: "flex", gap: 10 }}>
            {[C.accent, "#3F3F46", "#3F3F46"].map((c, i) => (
              <div key={i} style={{ width: 16, height: 16, borderRadius: 8, background: c }} />
            ))}
          </div>
          <div style={{ color: C.text, marginLeft: 8 }}>
            Script<span style={{ color: C.accent }}>Forge</span>
          </div>
          <div style={{ fontFamily: MONO, fontWeight: 500, color: C.muted, fontSize: vertical ? 24 : 24 }}>{scene.file}</div>
          <div style={{ flex: 1 }} />
          <div
            style={{
              padding: "6px 16px",
              borderRadius: 999,
              fontSize: vertical ? 22 : 22,
              color: "#34D399",
              border: "2px solid #34D39955",
              background: "#34D39914",
            }}
          >
            {scene.framework}
          </div>
        </div>
        {/* code */}
        <div style={{ padding: vertical ? "26px 26px 34px 10px" : "26px 30px 34px 14px", fontFamily: MONO, fontSize, lineHeight: `${lineH}px` }}>
          {rows.map((r, i) => (
            <div key={i} style={{ display: "flex", whiteSpace: "pre", height: lineH }}>
              <div style={{ width: fontSize * 2.4, textAlign: "right", paddingRight: fontSize * 0.9, color: "#3F3F46", flexShrink: 0 }}>
                {r.started ? i + 1 : ""}
              </div>
              <div>
                {(() => {
                  let budget = r.shown;
                  return highlight(r.line).map((t, k) => {
                    if (budget <= 0) return null;
                    const text = t.text.slice(0, budget);
                    budget -= t.text.length;
                    return (
                      <span key={k} style={{ color: t.color, fontWeight: t.bold ? 700 : 500, fontStyle: t.italic ? "italic" : "normal" }}>
                        {text}
                      </span>
                    );
                  });
                })()}
                {i === cursorRow && (!done || blink) ? (
                  <span style={{ display: "inline-block", width: fontSize * 0.55, height: fontSize * 1.15, background: C.accent, verticalAlign: "middle", marginLeft: 2 }} />
                ) : null}
              </div>
            </div>
          ))}
        </div>
        {/* verified badge */}
        <div
          style={{
            position: "absolute",
            right: 28,
            bottom: 26,
            display: "flex",
            alignItems: "center",
            gap: 10,
            padding: "10px 20px",
            borderRadius: 999,
            background: "#34D399",
            color: C.background,
            fontWeight: 800,
            fontSize: vertical ? 26 : 26,
            transform: `scale(${badge})`,
            opacity: badge,
          }}
        >
          <Icon name="check" size={vertical ? 28 : 28} color={C.background} />
          Verified
        </div>
      </div>
      <Captions words={scene.words} />
    </AbsoluteFill>
  );
};
