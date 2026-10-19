// Offline "camera": every frame is the average of N sub-frame renders, each
// at its own instant inside a 180° shutter, its own point on the lens
// aperture and its own sub-pixel offset. That gives real motion blur, real
// depth of field and anti-aliasing in one pass — the reason to render frame by
// frame rather than in real time. The average is then developed like film:
// bloom, a faint anamorphic streak, tone curve, grade, grain.
import * as THREE from 'three';
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js';

// The shots' exposures were graded against half the averaged scene radiance;
// this keeps that scale (it is a plain exposure factor on the average).
const FILM_SPEED = .5;

const VERT = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

function rt(w, h, depth = false) {
  return new THREE.WebGLRenderTarget(w, h, {
    type: THREE.HalfFloatType, depthBuffer: depth, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter,
    wrapS: THREE.ClampToEdgeWrapping, wrapT: THREE.ClampToEdgeWrapping,
  });
}
const mat = (frag, uniforms, extra = {}) => new THREE.ShaderMaterial({
  vertexShader: VERT, fragmentShader: frag, uniforms, depthTest: false, depthWrite: false, ...extra });

export class Film {
  constructor(renderer, W, H) {
    this.r = renderer; this.W = W; this.H = H;
    this.sample = rt(W, H, true);
    this.accum = rt(W, H);
    this.quad = new FullScreenQuad();
    this.copy = mat(`uniform sampler2D tex; uniform float w; varying vec2 vUv;
      void main(){ gl_FragColor = vec4(texture2D(tex, vUv).rgb * w, 1.0); }`,
      { tex: { value: null }, w: { value: 1 } },
      { blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor });

    // Bloom: soft-threshold prefilter, then a dual-filter mip chain.
    this.levels = [];
    let w = W >> 1, h = H >> 1;
    for (let i = 0; i < 6; i++) { this.levels.push(rt(w, h)); w = Math.max(1, w >> 1); h = Math.max(1, h >> 1); }
    this.ups = this.levels.slice(0, -1).map(l => rt(l.width, l.height));
    this.pre = mat(`uniform sampler2D tex; uniform vec2 px; uniform float thr; varying vec2 vUv;
      void main(){
        vec3 c = vec3(0.0);
        c += texture2D(tex, vUv + px * vec2(-1.0,-1.0)).rgb; c += texture2D(tex, vUv + px * vec2(1.0,-1.0)).rgb;
        c += texture2D(tex, vUv + px * vec2(-1.0, 1.0)).rgb; c += texture2D(tex, vUv + px * vec2(1.0, 1.0)).rgb;
        c *= 0.25;
        c = min(c, vec3(400.0));
        float l = max(c.r, max(c.g, c.b));
        float k = thr * 0.6, s = clamp(l - thr + k, 0.0, 2.0 * k); s = s * s / (4.0 * k + 1e-4);
        gl_FragColor = vec4(c * max(s, l - thr) / max(l, 1e-4), 1.0);
      }`, { tex: { value: null }, px: { value: new THREE.Vector2() }, thr: { value: 1.2 } });
    this.down = mat(`uniform sampler2D tex; uniform vec2 px; varying vec2 vUv;
      void main(){
        vec3 a = texture2D(tex, vUv + px * vec2(-2.0, 2.0)).rgb, b = texture2D(tex, vUv + px * vec2(0.0, 2.0)).rgb, c = texture2D(tex, vUv + px * vec2(2.0, 2.0)).rgb;
        vec3 d = texture2D(tex, vUv + px * vec2(-2.0, 0.0)).rgb, e = texture2D(tex, vUv).rgb, f = texture2D(tex, vUv + px * vec2(2.0, 0.0)).rgb;
        vec3 g = texture2D(tex, vUv + px * vec2(-2.0,-2.0)).rgb, h = texture2D(tex, vUv + px * vec2(0.0,-2.0)).rgb, i = texture2D(tex, vUv + px * vec2(2.0,-2.0)).rgb;
        vec3 j = texture2D(tex, vUv + px * vec2(-1.0, 1.0)).rgb, k = texture2D(tex, vUv + px * vec2(1.0, 1.0)).rgb;
        vec3 l = texture2D(tex, vUv + px * vec2(-1.0,-1.0)).rgb, m = texture2D(tex, vUv + px * vec2(1.0,-1.0)).rgb;
        vec3 o = e * 0.125 + (a + c + g + i) * 0.03125 + (b + d + f + h) * 0.0625 + (j + k + l + m) * 0.125;
        gl_FragColor = vec4(o, 1.0);
      }`, { tex: { value: null }, px: { value: new THREE.Vector2() } });
    this.up = mat(`uniform sampler2D tex; uniform sampler2D base; uniform vec2 px; uniform float spread; varying vec2 vUv;
      void main(){
        vec2 o = px * spread;
        vec3 s = texture2D(tex, vUv + vec2(-o.x, o.y)).rgb + texture2D(tex, vUv + vec2(0.0, o.y)).rgb * 2.0 + texture2D(tex, vUv + o).rgb
               + texture2D(tex, vUv + vec2(-o.x, 0.0)).rgb * 2.0 + texture2D(tex, vUv).rgb * 4.0 + texture2D(tex, vUv + vec2(o.x, 0.0)).rgb * 2.0
               + texture2D(tex, vUv - o).rgb + texture2D(tex, vUv + vec2(0.0, -o.y)).rgb * 2.0 + texture2D(tex, vUv + vec2(o.x, -o.y)).rgb;
        gl_FragColor = vec4(texture2D(base, vUv).rgb + s / 16.0, 1.0);
      }`, { tex: { value: null }, base: { value: null }, px: { value: new THREE.Vector2() }, spread: { value: 1 } });

    // Anamorphic streak: a long horizontal blur of the brightest parts only.
    const sw = W >> 2, sh = H >> 4;
    this.streakA = rt(sw, sh); this.streakB = rt(sw, sh);
    this.hblur = mat(`uniform sampler2D tex; uniform float step; uniform float gain; varying vec2 vUv;
      void main(){
        vec3 s = vec3(0.0); float n = 0.0;
        for (int i = -6; i <= 6; i++) { float w = exp(-float(i*i) / 18.0); s += texture2D(tex, vUv + vec2(float(i) * step, 0.0)).rgb * w; n += w; }
        gl_FragColor = vec4(s / n * gain, 1.0);
      }`, { tex: { value: null }, step: { value: 0 }, gain: { value: 1 } });

    this.final = mat(`
      uniform sampler2D tex, bloom, streak; uniform vec2 res; uniform float exposure, bloomAmt, streakAmt, frame, grain, vignette, ca, fade, sat, warm;
      uniform vec3 lift, gain, tint;
      varying vec2 vUv;
      vec3 RRTAndODTFit(vec3 v){ vec3 a = v * (v + 0.0245786) - 0.000090537; vec3 b = v * (0.983729 * v + 0.4329510) + 0.238081; return a / b; }
      vec3 aces(vec3 c){
        const mat3 i = mat3(0.59719,0.07600,0.02840, 0.35458,0.90834,0.13383, 0.04823,0.01566,0.83777);
        const mat3 o = mat3(1.60475,-0.10208,-0.00327, -0.53108,1.10813,-0.07276, -0.07367,-0.00605,1.07602);
        return clamp(o * RRTAndODTFit(i * c), 0.0, 1.0);
      }
      float h(vec2 p){ vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
      vec3 srgb(vec3 c){ return mix(c * 12.92, 1.055 * pow(c, vec3(1.0/2.4)) - 0.055, step(0.0031308, c)); }
      void main(){
        vec2 d = vUv - 0.5; float r2 = dot(d * vec2(res.x / res.y, 1.0), d * vec2(res.x / res.y, 1.0));
        // Lateral chromatic aberration grows toward the frame edge, like a real lens.
        vec2 off = d * ca * r2;
        vec3 c = vec3(texture2D(tex, vUv - off).r, texture2D(tex, vUv).g, texture2D(tex, vUv + off).b);
        c += texture2D(bloom, vUv).rgb * bloomAmt;
        c += texture2D(streak, vUv).rgb * streakAmt * vec3(0.75, 0.85, 1.15);
        c *= exposure * tint;
        c *= mix(1.0, smoothstep(1.25, 0.15, r2 * 2.2), vignette);
        c = aces(c);
        // Grade: lift/gain, gentle saturation, warm highlights / cool shadows.
        float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
        c = mix(vec3(l), c, sat);
        c = mix(c * mix(vec3(0.97, 1.0, 1.04), vec3(1.04, 1.0, 0.95), smoothstep(0.1, 0.8, l)), c, 1.0 - warm);
        c = lift + c * (gain - lift);
        c = srgb(clamp(c, 0.0, 1.0));
        // Grain in display space, strongest in the mids; plus dither.
        float g = h(gl_FragCoord.xy + frame * 17.31) + h(gl_FragCoord.xy * 1.7 + frame * 9.13) - 1.0;
        c += g * grain * (0.35 + 0.65 * (1.0 - abs(l * 2.0 - 1.0)));
        c *= fade;
        gl_FragColor = vec4(c, 1.0);
      }`, {
      tex: { value: null }, bloom: { value: null }, streak: { value: null }, res: { value: new THREE.Vector2(W, H) },
      exposure: { value: 1 }, bloomAmt: { value: .06 }, streakAmt: { value: .03 }, frame: { value: 0 }, grain: { value: .035 },
      vignette: { value: .55 }, ca: { value: .004 }, fade: { value: 1 }, sat: { value: 1 }, warm: { value: .5 },
      lift: { value: new THREE.Vector3(.004, .006, .01) }, gain: { value: new THREE.Vector3(1, 1, 1) }, tint: { value: new THREE.Vector3(1, 1, 1) },
    });
  }

  pass(material, target) { this.quad.material = material; this.r.setRenderTarget(target); this.quad.render(this.r); }

  // drawSample(i) renders sub-frame i into the bound target.
  frame(n, drawSample, look = {}) {
    const r = this.r;
    r.setRenderTarget(this.accum); r.setClearColor(0x000000, 1); r.clear();
    for (let i = 0; i < n; i++) {
      r.setRenderTarget(this.sample); r.setClearColor(0x000000, 1); r.clear();
      drawSample(i, this.sample);
      // Additive copy into the average. autoClear must be off here, or the
      // renderer wipes the accumulator before each sample lands in it.
      this.copy.uniforms.tex.value = this.sample.texture; this.copy.uniforms.w.value = FILM_SPEED / n;
      const ac = r.autoClear; r.autoClear = false;
      this.pass(this.copy, this.accum);
      r.autoClear = ac;
    }
    // The look comes from the shot, which the samples just evaluated.
    this.develop(typeof look === 'function' ? look() : look);
  }

  develop(look) {
    const L = this.levels;
    this.pre.uniforms.tex.value = this.accum.texture; this.pre.uniforms.px.value.set(.5 / this.W, .5 / this.H);
    this.pre.uniforms.thr.value = look.threshold ?? 1.2;
    this.pass(this.pre, L[0]);
    for (let i = 1; i < L.length; i++) {
      this.down.uniforms.tex.value = L[i - 1].texture; this.down.uniforms.px.value.set(1 / L[i - 1].width, 1 / L[i - 1].height);
      this.pass(this.down, L[i]);
    }
    let src = L[L.length - 1];
    for (let i = L.length - 2; i >= 0; i--) {
      this.up.uniforms.tex.value = src.texture; this.up.uniforms.base.value = L[i].texture;
      this.up.uniforms.px.value.set(1 / src.width, 1 / src.height); this.up.uniforms.spread.value = 1;
      this.pass(this.up, this.ups[i]); src = this.ups[i];
    }
    // Streak from the half-res bright pass.
    const sw = this.streakA.width;
    this.hblur.uniforms.tex.value = L[1].texture; this.hblur.uniforms.step.value = 1 / sw; this.hblur.uniforms.gain.value = 1;
    this.pass(this.hblur, this.streakA);
    let a = this.streakA, b = this.streakB;
    for (const s of [4, 14, 40]) {
      this.hblur.uniforms.tex.value = a.texture; this.hblur.uniforms.step.value = s / sw;
      this.pass(this.hblur, b); [a, b] = [b, a];
    }
    const f = this.final.uniforms;
    f.tex.value = this.accum.texture; f.bloom.value = src.texture; f.streak.value = a.texture;
    for (const k of ['exposure', 'bloomAmt', 'streakAmt', 'frame', 'grain', 'vignette', 'ca', 'fade', 'sat', 'warm'])
      if (look[k] !== undefined) f[k].value = look[k];
    f.lift.value.set(...(look.lift || [.004, .006, .01]));
    f.gain.value.set(...(look.gain || [1, 1, 1]));
    f.tint.value.set(...(look.tint || [1, 1, 1]));
    this.pass(this.final, null);
  }
}

// Physical lens: focal length in mm on a 36 mm (vertical) gate, focus in
// metres, f-number. `eye` is the aperture sample in [-1,1]², `px` the
// sub-pixel offset. Moves the eye on the aperture and skews the frustum so
// the focus plane stays put — exactly what a real lens does.
export function lens(cam, { focal = 50, focus = 10, fstop = 2.8, eye = [0, 0], px = [0, 0], W, H }) {
  const vfov = 2 * Math.atan(18 / focal);
  const aperture = (focal / 1000) / (2 * fstop);
  const ex = eye[0] * aperture, ey = eye[1] * aperture;
  const right = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 0);
  const up = new THREE.Vector3().setFromMatrixColumn(cam.matrixWorld, 1);
  cam.position.addScaledVector(right, ex).addScaledVector(up, ey);
  cam.updateMatrixWorld(true);
  const n = cam.near, top0 = n * Math.tan(vfov / 2), right0 = top0 * (W / H);
  const sx = -ex * n / focus + px[0] * 2 * right0 / W, sy = -ey * n / focus + px[1] * 2 * top0 / H;
  cam.projectionMatrix.makePerspective(-right0 + sx, right0 + sx, top0 + sy, -top0 + sy, n, cam.far);
  cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert();
  cam.fov = THREE.MathUtils.radToDeg(vfov);
}

// Concentric map from the unit square to the unit disc (uniform, low distortion).
export function disc(u, v) {
  const a = 2 * u - 1, b = 2 * v - 1;
  if (a === 0 && b === 0) return [0, 0];
  let r, phi;
  if (Math.abs(a) > Math.abs(b)) { r = a; phi = (Math.PI / 4) * (b / a); } else { r = b; phi = Math.PI / 2 - (Math.PI / 4) * (a / b); }
  return [r * Math.cos(phi), r * Math.sin(phi)];
}
