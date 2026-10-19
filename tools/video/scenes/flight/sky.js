// Evening sky over open water. Baked once into a cube map (clouds, horizon
// glow, a far headland) — the sky doesn't change within the film — so each
// sub-frame only samples it. The same cube, prefiltered, lights the craft, so
// what the paint reflects is exactly the sky behind it. The sun disc is drawn
// on its own so it stays sharp.
import * as THREE from 'three';

export const SUN_DIR = new THREE.Vector3(Math.cos(.035) * Math.cos(.0), Math.sin(.035), Math.cos(.035) * Math.sin(.0)).normalize();

export const SKY_GLSL = `
uniform vec3 uSun;
float h21(vec2 p){ vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); vec2 u = f*f*(3.0-2.0*f);
  return mix(mix(h21(i), h21(i+vec2(1,0)), u.x), mix(h21(i+vec2(0,1)), h21(i+vec2(1,1)), u.x), u.y); }
float fbm(vec2 p){ float s = 0.0, a = 0.5; mat2 r = mat2(0.8, -0.6, 0.6, 0.8);
  for (int i = 0; i < 6; i++){ s += a * vnoise(p); p = r * p * 2.03 + 11.7; a *= 0.5; } return s; }

vec3 atmosphere(vec3 d){
  float h = d.y, mu = dot(d, uSun);
  float az = dot(normalize(d.xz + 1e-5), normalize(uSun.xz));
  float e = clamp(h, 0.0, 1.0);
  vec3 zen = vec3(0.028, 0.06, 0.17);
  vec3 mid = vec3(0.13, 0.12, 0.22);
  vec3 horAway = vec3(0.40, 0.24, 0.25);
  vec3 horSun = vec3(1.9, 0.72, 0.22);
  vec3 hor = mix(horAway, horSun, pow(az * 0.5 + 0.5, 3.0));
  vec3 c = mix(hor, mid, smoothstep(0.0, 0.16, e));
  c = mix(c, zen, smoothstep(0.1, 0.75, e));
  // Mie aureole around the low sun.
  float m = max(mu, 0.0);
  c += vec3(0.9, 0.34, 0.08) * pow(m, 8.0) * 0.9 + vec3(1.6, 0.6, 0.13) * pow(m, 70.0) * 1.0 + vec3(3.2, 1.3, 0.3) * pow(m, 1100.0) * 1.2;
  // A slightly dimmer, bluer band just above the horizon away from the sun (the Earth's shadow).
  c *= 1.0 - 0.18 * (1.0 - smoothstep(-0.2, 0.4, az)) * smoothstep(0.0, 0.03, e) * (1.0 - smoothstep(0.03, 0.12, e));
  return c;
}

// Stratocumulus deck at 1.9 km and high cirrus at 9 km, lit from below by
// the low sun (bright, warm undersides toward the sun, violet away from it).
vec4 clouds(vec3 d){
  if (d.y < 0.004) return vec4(0.0);
  float mu = dot(d, uSun), m = max(mu, 0.0);
  float az = dot(normalize(d.xz + 1e-5), normalize(uSun.xz));
  vec3 sunCol = mix(vec3(0.62, 0.26, 0.24), vec3(2.0, 0.78, 0.26), pow(az * 0.5 + 0.5, 2.0));
  vec3 amb = vec3(0.06, 0.055, 0.1);
  vec4 acc = vec4(0.0);
  {
    float H = 1900.0, dist = H / d.y; vec2 p = d.xz * dist;
    vec2 q = vec2(p.x * 0.55 + 1300.0, p.y) / 2300.0;
    float n = fbm(q) + 0.12 * fbm(q * 3.7);
    float cov = 0.56;
    float den = smoothstep(cov, cov + 0.22, n);
    float nl = fbm(q + normalize(uSun.xz) * 0.09) + 0.12 * fbm((q + normalize(uSun.xz) * 0.09) * 3.7);
    float lit = 1.0 - 0.75 * smoothstep(cov, cov + 0.35, nl);
    vec3 col = amb + sunCol * lit * (0.55 + 1.6 * pow(m, 6.0));
    col += sunCol * 2.2 * pow(m, 18.0) * (1.0 - den) * smoothstep(cov - 0.05, cov + 0.05, n);   // silver lining
    float a = den * exp(-dist / 60000.0) * smoothstep(0.004, 0.05, d.y);
    acc = vec4(col * a, a);
  }
  {
    float H = 9000.0, dist = H / d.y; vec2 p = d.xz * dist;
    vec2 q = vec2(p.x * 0.18 + 700.0, p.y * 1.0) / 9000.0;
    float n = fbm(q * vec2(1.0, 2.2) + vec2(fbm(q * 3.0), 0.0) * 0.6);
    float den = smoothstep(0.58, 0.88, n) * 0.28;
    vec3 col = vec3(0.9, 0.42, 0.36) * (0.6 + 1.0 * pow(m, 4.0)) + amb;
    float a = den * exp(-dist / 140000.0) * smoothstep(0.01, 0.12, d.y) * (1.0 - acc.a);
    acc.rgb += col * a; acc.a += a;
  }
  return acc;
}

// A low headland far off to one side: depth, and a dark edge against the glow.
float land(vec3 d){
  float az = atan(d.z, d.x);
  float k = smoothstep(0.28, 0.42, az) * (1.0 - smoothstep(0.9, 1.15, az));
  float k2 = smoothstep(-1.5, -1.35, az) * (1.0 - smoothstep(-0.95, -0.8, az));
  float hgt = 0.011 * k * (0.5 + fbm(vec2(az * 22.0, 3.0))) + 0.007 * k2 * (0.4 + fbm(vec2(az * 30.0, 9.0)));
  return step(d.y, hgt - 0.0005) * step(-0.002, d.y);
}

vec3 skyRadiance(vec3 d){
  vec3 c = atmosphere(d);
  if (d.y < 0.0) {
    // Below the horizon (seen only in reflections at grazing angles): the far sea.
    c = mix(atmosphere(vec3(d.x, 0.0, d.z)) * 0.55, vec3(0.012, 0.02, 0.03), smoothstep(0.0, 0.25, -d.y));
  }
  vec4 cl = clouds(d);
  c = c * (1.0 - cl.a) + cl.rgb;
  float l = land(d);
  c = mix(c, mix(vec3(0.03, 0.028, 0.04), atmosphere(vec3(d.x, 0.002, d.z)), 0.55), l);
  return c;
}
`;

export function bakeSky(renderer, size = 2048) {
  const target = new THREE.WebGLCubeRenderTarget(size, { type: THREE.HalfFloatType, generateMipmaps: true, minFilter: THREE.LinearMipmapLinearFilter });
  const scene = new THREE.Scene();
  const mat = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false,
    uniforms: { uSun: { value: SUN_DIR } },
    vertexShader: 'varying vec3 vD; void main(){ vD = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: SKY_GLSL + 'varying vec3 vD; void main(){ gl_FragColor = vec4(skyRadiance(normalize(vD)), 1.0); }',
  });
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(100, 64, 32), mat));
  const cc = new THREE.CubeCamera(.1, 1000, target);
  cc.update(renderer, scene);
  const pm = new THREE.PMREMGenerator(renderer);
  const env = pm.fromCubemap(target.texture).texture;
  pm.dispose();
  return { cube: target.texture, env };
}

// The sky drawn per pixel (for long lenses, where the cube would be soft).
export function skyDome() {
  const m = new THREE.Mesh(new THREE.SphereGeometry(5000, 64, 32), new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false,
    uniforms: { uSun: { value: SUN_DIR } },
    vertexShader: 'varying vec3 vW; void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }',
    fragmentShader: SKY_GLSL + 'varying vec3 vW; void main(){ gl_FragColor = vec4(skyRadiance(normalize(vW - cameraPosition)), 1.0); }',
  }));
  m.renderOrder = -2; m.frustumCulled = false;
  return m;
}

// The sun: a disc with limb darkening, reddened at the horizon.
export function sunMesh() {
  const m = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
    uniforms: { uK: { value: 1 } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: `uniform float uK; varying vec2 vUv;
      void main(){ vec2 d = (vUv - 0.5) * 2.0; d.y *= 1.08; float r = length(d);
        float disc = 1.0 - smoothstep(0.96, 1.0, r);
        float limb = pow(max(1.0 - r * r, 0.0), 0.35);
        vec3 c = mix(vec3(7.0, 1.4, 0.18), vec3(15.0, 4.2, 0.7), limb) * disc * uK;
        gl_FragColor = vec4(c, 1.0); }`,
  }));
  m.renderOrder = -1;
  return m;
}
