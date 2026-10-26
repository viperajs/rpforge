/**
 * The compositor: the 2D scene canvas goes in, the finished frame comes out
 * on the WebGL canvas.
 *
 *   accumulate  each motion-blur sub-frame is linearised and added into a
 *               float buffer (so blur averages light, not sRGB values)
 *   bloom       soft-threshold bright pass → dual-Kawase down/up chain
 *   streak      a horizontal-only blur of the bright pass — the anamorphic
 *               flare neon signs throw on a night lens
 *   composite   chromatic aberration, glitch slices, bloom + streak, a
 *               highlight shoulder, vignette, sRGB encode, grain + dither
 */
const Post = (() => {
  let gl, w, h, prog = {}, tex, accum, levels = [], streakA, streakB;

  const VS = `#version 300 es
  in vec2 p; out vec2 uv;
  void main(){ uv = p * .5 + .5; gl_Position = vec4(p, 0., 1.); }`;
  const HDR = `#version 300 es
  precision highp float; in vec2 uv; out vec4 o;`;
  const FS = {
    accum: `${HDR} uniform sampler2D src; uniform float wgt;
      void main(){ vec3 c = texture(src, uv).rgb; o = vec4(pow(c, vec3(2.2)) * wgt, wgt); }`,
    bright: `${HDR} uniform sampler2D src; uniform vec2 px; uniform float thr;
      void main(){
        vec3 c = texture(src, uv + px * vec2(-.5,-.5)).rgb + texture(src, uv + px * vec2(.5,-.5)).rgb
               + texture(src, uv + px * vec2(-.5,.5)).rgb + texture(src, uv + px * vec2(.5,.5)).rgb;
        c *= .25;
        float l = max(c.r, max(c.g, c.b));
        float k = thr * .5; float s = clamp(l - thr + k, 0., 2. * k); s = s * s / (4. * k + 1e-4);
        o = vec4(c * max(s, l - thr) / max(l, 1e-4), 1.); }`,
    down: `${HDR} uniform sampler2D src; uniform vec2 px;
      void main(){ vec3 s = texture(src, uv).rgb * 4.;
        s += texture(src, uv - px).rgb + texture(src, uv + px).rgb
           + texture(src, uv + vec2(px.x, -px.y)).rgb + texture(src, uv - vec2(px.x, -px.y)).rgb;
        o = vec4(s / 8., 1.); }`,
    up: `${HDR} uniform sampler2D src; uniform vec2 px;
      void main(){ vec3 s = texture(src, uv + vec2(-px.x * 2., 0.)).rgb + texture(src, uv + vec2(px.x * 2., 0.)).rgb
           + texture(src, uv + vec2(0., px.y * 2.)).rgb + texture(src, uv + vec2(0., -px.y * 2.)).rgb
           + (texture(src, uv + vec2(-px.x, px.y)).rgb + texture(src, uv + vec2(px.x, px.y)).rgb
            + texture(src, uv + vec2(px.x, -px.y)).rgb + texture(src, uv + vec2(-px.x, -px.y)).rgb) * 2.;
        o = vec4(s / 12., 1.); }`,
    hblur: `${HDR} uniform sampler2D src; uniform vec2 px; uniform float step;
      void main(){ vec3 s = vec3(0.); float n = 0.;
        for (int i = -4; i <= 4; i++) { float wt = 1. - abs(float(i)) / 5.;
          s += texture(src, uv + vec2(px.x * float(i) * step, 0.)).rgb * wt; n += wt; }
        o = vec4(s / n, 1.); }`,
    comp: `${HDR} uniform sampler2D scene, bloom, streak; uniform vec2 res;
      uniform float bloomAmt, streakAmt, ca, grain, vig, time, flash, exposure, glitch, sat;
      uniform vec3 tint;
      float h1(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
      void main(){
        vec2 q = uv;
        if (glitch > 0.) {
          float band = floor(q.y * 34. + floor(time * 30.) * 7.);
          float r = h1(vec2(band, floor(time * 30.)));
          if (r > 1. - glitch * .55) q.x += (h1(vec2(band, 3.1)) - .5) * glitch * .09;
        }
        vec2 d = q - .5; float r2 = dot(d, d);
        vec2 off = d * (ca + glitch * .012) * (1. + r2 * 3.);
        vec3 c = vec3(texture(scene, q + off).r, texture(scene, q).g, texture(scene, q - off).b);
        c += texture(bloom, uv).rgb * bloomAmt + texture(streak, uv).rgb * streakAmt * vec3(.9, .95, 1.1);
        c = c * exposure * tint + flash;
        float l = dot(c, vec3(.2126, .7152, .0722)); c = max(mix(vec3(l), c, sat), 0.);
        // Shoulder: values over .8 roll off towards 1 instead of clipping hard.
        c = mix(c, .8 + .2 * (1. - exp(-(c - .8) / .2)), step(.8, c));
        c *= mix(1., smoothstep(1.15, .25, length(d * vec2(1.2, 1.))), vig);
        c = pow(clamp(c, 0., 1.), vec3(1. / 2.2));
        float g = h1(gl_FragCoord.xy + fract(time * 13.37) * 919.) - .5;
        float g2 = h1(gl_FragCoord.xy * 1.37 + fract(time * 7.1) * 311.) - .5;
        c += (g * grain * (1.2 - l) + g2 / 255.);
        o = vec4(c, 1.); }`,
  };

  function compile(fs) {
    const mk = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; };
    const p = gl.createProgram();
    gl.attachShader(p, mk(gl.VERTEX_SHADER, VS)); gl.attachShader(p, mk(gl.FRAGMENT_SHADER, fs));
    gl.bindAttribLocation(p, 0, 'p'); gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    const u = {}; const n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS);
    for (let i = 0; i < n; i++) { const name = gl.getActiveUniform(p, i).name; u[name] = gl.getUniformLocation(p, name); }
    return { p, u };
  }
  function target(tw, th) {
    const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA32F, tw, th, 0, gl.RGBA, gl.FLOAT, null);
    for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR);
    for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
    const fb = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0);
    return { t, fb, w: tw, h: th };
  }
  function pass(name, dst, src, uni = {}) {
    const { p, u } = prog[name]; gl.useProgram(p);
    gl.bindFramebuffer(gl.FRAMEBUFFER, dst ? dst.fb : null);
    gl.viewport(0, 0, dst ? dst.w : w, dst ? dst.h : h);
    let unit = 0;
    for (const [k, v] of Object.entries({ src, ...uni })) {
      if (!(k in u) || v === undefined) continue;
      if (v && v.t) { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, v.t); gl.uniform1i(u[k], unit++); }
      else if (Array.isArray(v)) (v.length === 2 ? gl.uniform2fv : gl.uniform3fv).call(gl, u[k], v);
      else gl.uniform1f(u[k], v);
    }
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  function init(canvasEl, width, height) {
    w = width; h = height;
    gl = canvasEl.getContext('webgl2', { preserveDrawingBuffer: true, antialias: false, alpha: false });
    // RGBA32F, not 16F: SwiftShader filters half floats ~3x slower than full ones.
    for (const ext of ['EXT_color_buffer_float', 'OES_texture_float_linear', 'EXT_float_blend'])
      if (!gl.getExtension(ext)) throw new Error('WebGL extension missing: ' + ext);
    for (const k of Object.keys(FS)) prog[k] = compile(FS[k]);
    const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    tex = { t: gl.createTexture() }; gl.bindTexture(gl.TEXTURE_2D, tex.t);
    for (const k of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, k, gl.LINEAR);
    for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    accum = target(w, h);
    let lw = w >> 1, lh = h >> 1;
    for (let i = 0; i < 6; i++) { levels.push(target(lw, lh)); lw = Math.max(1, lw >> 1); lh = Math.max(1, lh >> 1); }
    streakA = target(w >> 2, h >> 3); streakB = target(w >> 2, h >> 3);
  }

  // Sub-frame: upload the 2D canvas and add it to the accumulation buffer.
  function begin() { gl.bindFramebuffer(gl.FRAMEBUFFER, accum.fb); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT); }
  function add(src2d, weight) {
    gl.bindTexture(gl.TEXTURE_2D, tex.t);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, src2d);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
    pass('accum', accum, tex, { wgt: weight });
    gl.disable(gl.BLEND);
  }
  function finish(o) {
    const px = l => [1 / l.w, 1 / l.h];
    pass('bright', levels[0], accum, { px: [1 / w, 1 / h], thr: o.threshold });
    for (let i = 1; i < levels.length; i++) pass('down', levels[i], levels[i - 1], { px: px(levels[i - 1]) });
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
    for (let i = levels.length - 1; i > 0; i--) pass('up', levels[i - 1], levels[i], { px: px(levels[i]) });
    gl.disable(gl.BLEND);
    // Streak: bright pass squashed vertically, then blurred wider and wider in x.
    pass('down', streakA, levels[1], { px: px(levels[1]) });
    let a = streakA, b = streakB;
    for (const s of [1, 3, 9, 27]) { pass('hblur', b, a, { px: px(a), step: s }); [a, b] = [b, a]; }
    pass('comp', null, accum, {
      scene: accum, bloom: levels[0], streak: a, res: [w, h],
      bloomAmt: o.bloom, streakAmt: o.streak, ca: o.ca, grain: o.grain, vig: o.vignette,
      time: o.time, flash: o.flash, exposure: o.exposure, glitch: o.glitch, sat: o.sat, tint: o.tint,
    });
  }
  return { init, begin, add, finish };
})();
