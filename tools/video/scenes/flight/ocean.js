// Open water at sunset. The surface is flat geometry with analytic wave
// normals: sixteen deep-water waves (ω² = gk, so long swells travel faster
// than chop), each faded out once it is smaller than the pixel and its slope
// handed to the sun highlight's roughness instead — near water sparkles, far
// water becomes the broad glitter path a real lens sees. Fresnel mixes the
// sky reflection (the baked cube), the craft's mirror image and the deep
// colour; backlit wave crests let a little green-blue through. The craft's
// downwash leaves a trail of ripples and foam behind it.
import * as THREE from 'three';
import { SKY_GLSL } from './sky.js';
import { hash } from './util.js';

const WAVES = [];
{
  const wind = .35;                                     // radians: the swell's heading
  let lambda = 26;
  for (let i = 0; i < 24; i++) {
    const dir = wind + (hash(i * 3.7) - .5) * (i < 4 ? .8 : 2.0);
    const steep = Math.max(.03, .055 + .035 * Math.min(1, i / 6) - i * .0016);
    WAVES.push([Math.cos(dir), Math.sin(dir), lambda, steep * lambda / (2 * Math.PI), hash(i * 9.1) * 6.283]);
    lambda *= .79;
  }
}
export const TRAIL_N = 32;

export function oceanMaterial(cube) {
  const waves = WAVES.map(w => `vec4(${w[0].toFixed(4)}, ${w[1].toFixed(4)}, ${w[2].toFixed(4)}, ${w[3].toFixed(4)})`).join(',\n');
  const phases = WAVES.map(w => w[4].toFixed(4)).join(', ');
  return new THREE.ShaderMaterial({
    uniforms: {
      uSky: { value: cube }, uSun: { value: new THREE.Vector3() }, uTime: { value: 0 },
      uMirror: { value: null }, uMirrorMat: { value: new THREE.Matrix4() },
      uTrail: { value: Array.from({ length: TRAIL_N }, () => new THREE.Vector4(0, 0, 999, 999)) },
      uTrailVel: { value: Array.from({ length: TRAIL_N }, () => new THREE.Vector2()) },
      uFogCol: { value: new THREE.Color() }, uSunK: { value: 1 },
    },
    vertexShader: `varying vec3 vW; void main(){ vec4 w = modelMatrix * vec4(position, 1.0); vW = w.xyz; gl_Position = projectionMatrix * viewMatrix * w; }`,
    fragmentShader: SKY_GLSL + `
      uniform samplerCube uSky; uniform float uTime, uSunK; uniform sampler2D uMirror; uniform mat4 uMirrorMat;
      uniform vec4 uTrail[${TRAIL_N}]; uniform vec2 uTrailVel[${TRAIL_N}];
      varying vec3 vW;
      const vec4 WV[24] = vec4[24](${waves});
      const float WP[24] = float[24](${phases});
      vec3 skyLookup(vec3 r){ r.y = max(r.y, 0.002); return textureCube(uSky, vec3(r.x, r.y, r.z)).rgb; }
      float gnoise(vec2 p){ return vnoise(p) * 2.0 - 1.0; }
      void main(){
        vec3 V = normalize(cameraPosition - vW);
        float dist = length(cameraPosition - vW);
        float fp = length(fwidth(vW.xz)) + 1e-4;          // pixel footprint in metres
        vec2 sl = vec2(0.0); float var = 0.0; float height = 0.0;
        for (int i = 0; i < 24; i++){
          vec4 w = WV[i]; float k = 6.2831853 / w.z, om = sqrt(9.81 * k);
          float ph = k * dot(w.xy, vW.xz) - om * uTime + WP[i];
          float keep = clamp((w.z - 3.0 * fp) / (5.0 * fp), 0.0, 1.0);
          float s = w.w * k;                                // slope amplitude
          sl += w.xy * s * cos(ph) * keep;
          height += w.w * sin(ph) * keep;
          var += 0.5 * s * s * (1.0 - keep);
        }
        // Capillary detail, also footprint-filtered.
        float kc = clamp((0.25 - 2.5 * fp) / 0.2, 0.0, 1.0);
        vec2 cp = mat2(0.8, -0.6, 0.6, 0.8) * vW.xz * 1.9 + vec2(uTime * 0.6, uTime * 0.25);
        sl += vec2(gnoise(cp) + 0.5 * gnoise(cp * 2.3 + 5.0), gnoise(cp + 17.0) + 0.5 * gnoise(cp * 2.3 + 29.0)) * 0.07 * kc;
        var += 0.004 * (1.0 - kc);

        // Downwash: rings and foam along the craft's recent path.
        float foam = 0.0; vec2 rip = vec2(0.0);
        for (int j = 0; j < ${TRAIL_N}; j++){
          vec4 tr = uTrail[j];                              // x, z, altitude, age
          if (tr.w > 3.5) continue;
          vec2 dlt = vW.xz - tr.xy; float r = length(dlt) + 1e-3;
          float R = 1.6 + tr.w * 5.0;
          float s = exp(-tr.z / 4.5) * exp(-tr.w / 1.3);
          float env = exp(-(r * r) / (R * R));
          foam += s * env * 0.42;
          rip += dlt / r * s * env * 0.45 * sin(r * 2.6 - tr.w * 16.0);
        }
        float fn = vnoise(vW.xz * 1.3 + uTime * 0.4) * 0.6 + vnoise(vW.xz * 4.1) * 0.4;
        foam = clamp(foam * (0.4 + 1.4 * fn), 0.0, 1.0);
        sl += rip;
        vec3 N = normalize(vec3(-sl.x, 1.0, -sl.y));

        float NV = max(dot(N, V), 0.0);
        float F = 0.02 + 0.98 * pow(1.0 - NV, 5.0);
        vec3 R = reflect(-V, N);
        vec3 refl = skyLookup(R);
        // The craft's mirror image (alpha = where it is).
        vec4 pr = uMirrorMat * vec4(vW + vec3(N.x, 0.0, N.z) * 0.9, 1.0);
        vec4 mir = texture2D(uMirror, pr.xy / pr.w);
        refl = mix(refl, mir.rgb, clamp(mir.a, 0.0, 1.0));

        // Sun glitter: GGX with the unresolved wave slopes as roughness.
        vec3 L = uSun, H = normalize(L + V);
        float a2 = 0.0016 + 2.0 * var;
        float NH = max(dot(N, H), 0.0), NL = max(dot(N, L), 0.0);
        float Dg = a2 / (3.14159 * pow(NH * NH * (a2 - 1.0) + 1.0, 2.0));
        float Gv = NV / (NV * (1.0 - 0.5 * sqrt(a2)) + 0.5 * sqrt(a2) + 1e-4), Gl = NL / (NL * (1.0 - 0.5 * sqrt(a2)) + 0.5 * sqrt(a2) + 1e-4);
        float Fs = 0.02 + 0.98 * pow(1.0 - max(dot(H, V), 0.0), 5.0);
        vec3 sunRad = vec3(26.0, 11.0, 3.6) * uSunK;
        vec3 spec = sunRad * Dg * Fs * Gv * Gl / max(4.0 * NV * NL, 1e-3) * NL;

        // Body colour, with light through backlit crests.
        vec3 deep = vec3(0.003, 0.011, 0.019);
        float sss = pow(max(dot(V, -L + N * 0.6), 0.0), 4.0) * clamp(height * 0.6 + 0.4, 0.0, 1.0);
        vec3 body = deep + vec3(0.02, 0.09, 0.075) * sss * 0.9;
        vec3 col = mix(body, refl, F) + spec;
        // Foam: diffuse, lit by the sky and the low sun.
        vec3 foamCol = vec3(0.16, 0.15, 0.19) + vec3(1.5, 0.62, 0.22) * 0.22;
        col = mix(col, foamCol, foam * 0.8);
        // Haze toward the horizon.
        float fog = 1.0 - exp(-dist / 14000.0);
        vec3 fogC = atmosphere(normalize(vec3(-V.x, 0.0015, -V.z)));
        col = mix(col, fogC, fog * 0.7);
        gl_FragColor = vec4(col, 1.0);
      }`,
  });
}

// Spray thrown up by the downwash: a fixed pool of droplets with birth times
// spread over the shot; each follows a drag-damped ballistic path from where
// the craft was when it was born. Lit by the sun from behind (forward
// scattering), so it glows.
export class Spray {
  // Also used for the floor dust at lift-off, with gentler numbers.
  constructor(count = 3600, o = {}) {
    this.count = count;
    this.o = { y0: .2, vh: [6, 15], vv: [2, 7], drag: 1.6, grav: .35, life: 1.7, falloff: 4.5, spread: [.3, 1], keep: .25, ...o };
    this.geo = new THREE.BufferGeometry();
    this.pos = new Float32Array(count * 3); this.attr = new Float32Array(count * 2);
    this.geo.setAttribute('position', new THREE.BufferAttribute(this.pos, 3));
    this.geo.setAttribute('aLife', new THREE.BufferAttribute(this.attr, 2));
    this.mat = new THREE.ShaderMaterial({
      transparent: true, depthWrite: false,
      uniforms: { uSun: { value: new THREE.Vector3() }, uScale: { value: 1 }, uK: { value: 1 },
        uBase: { value: new THREE.Color(.1, .1, .14) }, uGlow: { value: new THREE.Color(7, 2.8, .85) },
        uSize: { value: new THREE.Vector2(.3, 3.2) }, uAlpha: { value: .26 } },
      vertexShader: `attribute vec2 aLife; uniform float uScale, uAlpha; uniform vec2 uSize; uniform vec3 uSun; varying float vA; varying float vPh;
        void main(){ vec4 mv = modelViewMatrix * vec4(position, 1.0); gl_Position = projectionMatrix * mv;
          float age = aLife.x;
          // Per-droplet variety: most puffs small, a few large.
          float rnd = fract(sin(float(gl_VertexID) * 12.9898) * 43758.5453);
          float size = mix(uSize.x, uSize.y, sqrt(age)) * (0.45 + 1.1 * rnd * rnd);
          float px = size * uScale / -mv.z;
          gl_PointSize = min(px, 360.0);
          // Fade puffs that come close to the lens (they would be clamped squares).
          float nearFade = smoothstep(1.5, 6.0, -mv.z) * (px > 360.0 ? 360.0 / px : 1.0);
          vA = aLife.y > 0.0 ? pow(1.0 - age, 1.4) * uAlpha * min(aLife.y * 1.6, 1.0) * nearFade * (0.6 + 0.8 * fract(rnd * 7.31)) : 0.0;
          vec3 vd = normalize((modelMatrix * vec4(position, 1.0)).xyz - cameraPosition);
          float mu = dot(vd, uSun); float g = 0.72;
          vPh = (1.0 - g * g) / pow(1.0 + g * g - 2.0 * g * mu, 1.5) / 12.566;
        }`,
      fragmentShader: `uniform float uK; uniform vec3 uBase, uGlow; varying float vA; varying float vPh;
        void main(){ vec2 d = gl_PointCoord - 0.5; float r = dot(d, d) * 4.0; if (r > 1.0) discard;
          float a = exp(-r * 3.0) * vA * uK;
          vec3 c = uBase + uGlow * vPh;
          gl_FragColor = vec4(c, a); }`,
    });
    this.points = new THREE.Points(this.geo, this.mat);
    this.points.frustumCulled = false;
  }

  // path(t) → craft position; alt(t) → its altitude. Droplets are born
  // between t0 and t1 while the craft is low enough to throw them.
  update(t, t0, t1, path, fans) {
    const n = this.count, o = this.o, life = o.life;
    for (let i = 0; i < n; i++) {
      const b = t0 + (i + hash(i * 1.37)) * (t1 - t0) / n;
      const tau = t - b;
      if (tau < 0 || tau > life) { this.attr[i * 2 + 1] = 0; this.pos[i * 3] = this.pos[i * 3 + 1] = this.pos[i * 3 + 2] = 0; continue; }
      const P = path(b);
      const alt = P.y;
      const strength = Math.exp(-alt / o.falloff);
      if (strength < .05) { this.attr[i * 2 + 1] = 0; continue; }
      const f = fans[i % 4];
      const ang = hash(i * 7.77) * 6.283, rr = o.spread[0] + hash(i * 3.3) * (o.spread[1] - o.spread[0]);
      const sx = P.x + f[0] + Math.cos(ang) * rr, sz = P.z + f[1] + Math.sin(ang) * rr;
      const vh = o.vh[0] + hash(i * 5.1) * (o.vh[1] - o.vh[0]), vv = o.vv[0] + hash(i * 2.9) * (o.vv[1] - o.vv[0]);
      const k = o.drag, e = (1 - Math.exp(-k * tau)) / k;
      // Droplets keep a little of the craft's speed, then the air stops them.
      const vx = Math.cos(ang) * vh + f[2] * o.keep, vz = Math.sin(ang) * vh + f[3] * o.keep;
      const j = i * 3;
      this.pos[j] = sx + vx * e;
      this.pos[j + 2] = sz + vz * e;
      this.pos[j + 1] = Math.max(.03, o.y0 + vv * e - 9.81 * (tau / k - e / k) * o.grav);
      this.attr[i * 2] = tau / life; this.attr[i * 2 + 1] = strength;
    }
    this.geo.attributes.position.needsUpdate = true;
    this.geo.attributes.aLife.needsUpdate = true;
  }
}
