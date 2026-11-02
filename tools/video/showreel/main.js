/**
 * Frame loop: draw the 2D scene once per motion-blur sub-frame, accumulate
 * the sub-frames in WebGL, then run the post chain once.
 */
window.SCENE = { width: W, height: H, fps: 60, duration: Shots.duration || 15 };

const SC = canvas(W, H);
const sc = SC.getContext('2d', { alpha: false });

window.READY = (async () => {
  const faces = ['900 40px Outfit', '800 40px Outfit', '700 40px Outfit', '400 40px Inter', '500 40px Inter',
    '600 40px Inter', '700 40px Inter', '400 40px "JetBrains Mono"', '600 40px "JetBrains Mono"'];
  await Promise.all(faces.map(f => document.fonts.load(f)));
  const missing = faces.filter(f => !document.fonts.check(f));
  if (missing.length) console.warn('fonts missing: ' + missing.join(', ') + ' — run tools/video/setup.sh');
  const mark = new Image(); mark.src = '../../../promo/logo/mark.png'; await mark.decode();
  const out = document.getElementById('out'); out.width = W; out.height = H;
  Post.init(out, W, H);
  City.init();
  Character.setMark(mark);
  await Shots.init({ mark });             // an episode may load its own images
})();

window.render = async t => {
  const K = Shots.samples(t);
  const shutter = .5 / SCENE.fps;           // 180° shutter
  const times = Array.from({ length: K }, (_, i) => (K === 1 ? t : t - shutter / 2 + shutter * (i + .5) / K));
  if (Shots.prepare) await Shots.prepare(times);   // an episode's footage frames for exactly these sub-frames
  Post.begin();
  for (const ts of times) {
    sc.reset();
    Shots.draw(sc, ts);
    Post.add(SC, 1 / K);
  }
  Post.finish(Shots.post(t));
};
