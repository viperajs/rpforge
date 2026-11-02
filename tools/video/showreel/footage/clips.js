// The owner's recordings and the pieces of them the casino edits use. The
// recordings live in footage/src/ (not in git — they are the owner's own);
// footage.py cuts each clip into footage/frames/<clip>/00001.jpg… at 30 fps.
// Times are seconds into the source (a source of several files plays them
// back to back); crop is [x, y, w, h] in the source's pixels. Strict JSON
// after the "=", so footage.py can read it.
window.FOOTAGE = {
 "fps": 30,
 "sources": {
  "ingame": {"files": ["1102_part1.mp4", "1102_part2.mp4", "1102_part3.mp4", "1102_part4.mp4"],
             "note": "LuckyBet in game on the owner's QBCore server, 2026-11-02 — one take in four parts (24 s each), 1920x1080"},
  "design": {"files": ["design_2026-11-02.mov"],
             "note": "The owner's ScriptForge chat with the LuckyBet build and its Design mode, 2026-11-02, 2522x1272"}
 },
 "clips": {
  "g_open":      {"src": "ingame", "from": 0.0,  "to": 4.8},
  "g_wide":      {"src": "ingame", "from": 90.0, "to": 95.5},
  "hud":         {"src": "ingame", "from": 12.0, "to": 15.5, "crop": [56, 95, 357, 202]},
  "p_lobby":     {"src": "ingame", "from": 3.0,  "to": 6.2,  "crop": [1418, 70, 480, 940]},
  "p_wallet":    {"src": "ingame", "from": 6.0,  "to": 11.0, "crop": [1418, 70, 480, 940]},
  "p_dice":      {"src": "ingame", "from": 19.0, "to": 25.0, "crop": [1418, 70, 480, 940]},
  "p_mineloss":  {"src": "ingame", "from": 26.6, "to": 31.0, "crop": [1418, 70, 480, 940]},
  "p_mines":     {"src": "ingame", "from": 31.4, "to": 36.0, "crop": [1418, 70, 480, 940]},
  "p_plinko":    {"src": "ingame", "from": 38.0, "to": 42.0, "crop": [1418, 70, 480, 940]},
  "p_blackjack": {"src": "ingame", "from": 48.0, "to": 51.8, "crop": [1418, 70, 480, 940]},
  "p_roulette":  {"src": "ingame", "from": 62.4, "to": 68.4, "crop": [1418, 70, 480, 940]},
  "p_hilo":      {"src": "ingame", "from": 77.4, "to": 82.6, "crop": [1418, 70, 480, 940]},
  "p_wheel":     {"src": "ingame", "from": 84.6, "to": 90.0, "crop": [1418, 70, 480, 940]},
  "p_lobbyend":  {"src": "ingame", "from": 90.0, "to": 95.5, "crop": [1418, 70, 480, 940]},
  "d_card":      {"src": "design", "from": 0.0,  "to": 4.0,  "crop": [990, 14, 780, 990]},
  "d_phone":     {"src": "design", "from": 3.8,  "to": 12.0, "crop": [1156, 104, 516, 1036]},
  "d_edit":      {"src": "design", "from": 15.2, "to": 18.3, "crop": [1156, 104, 516, 1036]}
 }
};
