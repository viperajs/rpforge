// The craft: a four-fan eVTOL coupe, modelled in code (hull.js) so the film
// needs no third-party model and borrows no carmaker's shape.
//
// Paint, satin underbody, the fan-bore liners, panel seams, the full-width
// light bars and the hood badge are all masks evaluated per pixel from the
// object-space position and normal, so they stay crisp at any distance.
import * as THREE from 'three';
import { hullGeometry, canopyGeometry, DUCTS, DUCT_Y, DUCT_RI } from './hull.js';

export { DUCTS };
const PAINT = { color: new THREE.Color('#c4c8ce'), metalness: .5, roughness: .3 };

function bodyMaterial(env) {
  const m = new THREE.MeshPhysicalMaterial({
    color: PAINT.color, metalness: PAINT.metalness, roughness: PAINT.roughness,
    clearcoat: 1, clearcoatRoughness: .03, envMap: env, envMapIntensity: 1,
  });
  m.userData.u = {
    uBlade: { value: 0 }, uTail: { value: 0 }, uBadge: { value: null }, uBadgeOn: { value: 0 }, uReveal: { value: 1 }, uLip: { value: new THREE.Vector4() },
    uBladeCol: { value: new THREE.Color(1.0, .5, .16) }, uTailCol: { value: new THREE.Color(1.0, .14, .05) },
  };
  const ducts = DUCTS.map(([x, z]) => `vec2(${x.toFixed(3)}, ${z.toFixed(3)})`).join(', ');
  m.onBeforeCompile = sh => {
    Object.assign(sh.uniforms, m.userData.u);
    sh.vertexShader = sh.vertexShader
      .replace('#include <common>', '#include <common>\nvarying vec3 vObjN;\nvarying vec3 vObjP;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvObjN = normal;\nvObjP = position;');
    sh.fragmentShader = sh.fragmentShader
      .replace('#include <common>', `#include <common>
uniform float uBlade, uTail, uBadgeOn, uReveal; uniform vec4 uLip; uniform vec3 uBladeCol, uTailCol; uniform sampler2D uBadge;
varying vec3 vObjN; varying vec3 vObjP;
const vec2 DUCT[4] = vec2[4](${ducts});
float band(float d, float w){ float f = fwidth(d) * 1.2 + 1e-5; return 1.0 - smoothstep(w - f, w + f, abs(d)); }
float boreR(){ float r = 9.0; for (int i = 0; i < 4; i++) r = min(r, length(vObjP.xz - DUCT[i])); return r; }
float cladding(){
  vec3 n = normalize(vObjN);
  float low = 1.0 - smoothstep(0.322, 0.328, vObjP.y);
  float under = smoothstep(-0.45, -0.7, n.y);
  return max(low, under);
}
float liner(){ return 1.0 - smoothstep(${(DUCT_RI + .004).toFixed(3)}, ${(DUCT_RI + .012).toFixed(3)}, boreR()); }
float seams(){
  vec3 p = vObjP; float s = 0.0;
  s += band(p.x - 1.34, 0.0026) * step(0.76, p.y) * step(abs(p.z), 0.62);     // hood shut line
  s += band(p.x + 1.95, 0.0026) * step(0.8, p.y) * step(abs(p.z), 0.6);       // rear deck lid
  s += band(p.y - 0.36, 0.0022) * step(abs(p.x), 1.25) * step(0.5, abs(p.z)) * step(abs(p.z), 0.9); // sill
  return clamp(s, 0.0, 1.0);
}
float blade(){
  vec3 n = normalize(vObjN);
  float rv = 1.0 - smoothstep(uReveal - 0.05, uReveal + 0.05, abs(vObjP.z) / 1.65);
  // Dips to the nose in the middle, runs across both fan pods at the sides.
  float yb = mix(0.505, 0.598, smoothstep(0.32, 0.8, abs(vObjP.z)));
  return band(vObjP.y - yb, 0.0062) * smoothstep(0.2, 0.45, n.x) * step(1.2, vObjP.x) * rv;
}
// Light ring around each fan's lip, and a faint glow down its bore; per fan.
float lipRing(){
  vec3 n = normalize(vObjN); float s = 0.0;
  for (int i = 0; i < 4; i++) s += band(length(vObjP.xz - DUCT[i]) - ${(DUCT_RI + .034).toFixed(3)}, 0.0045) * uLip[i];
  return s * smoothstep(0.55, 0.8, n.y);
}
float boreGlow(){
  float s = 0.0;
  for (int i = 0; i < 4; i++) s += (1.0 - smoothstep(${(DUCT_RI + .004).toFixed(3)}, ${(DUCT_RI + .012).toFixed(3)}, length(vObjP.xz - DUCT[i]))) * uLip[i];
  return s * smoothstep(${(DUCT_Y - .05).toFixed(3)}, ${(DUCT_Y + .22).toFixed(3)}, vObjP.y);
}
float tail(){
  vec3 n = normalize(vObjN);
  return band(vObjP.y - 0.66, 0.0085) * smoothstep(-0.55, -0.8, n.x) * step(vObjP.x, -2.0);
}
vec4 badge(){
  // Straight down onto the hood behind the nose; reads upright from in front.
  vec2 tuv = vec2(0.5 - vObjP.z / 0.17, 0.5 - (vObjP.x - 2.0) / 0.085);
  if (vObjN.y < 0.35 || any(lessThan(tuv, vec2(0.0))) || any(greaterThan(tuv, vec2(1.0)))) return vec4(0.0);
  return texture2D(uBadge, tuv) * uBadgeOn;
}`)
      .replace('#include <color_fragment>', `#include <color_fragment>
float clad = cladding(); float seam = seams(); float lin = liner();
vec4 bdg = badge(); float bl = blade() * (1.0 - clad); float tl = tail() * (1.0 - clad); float lr = min(lipRing(), 40.0); float lrm = clamp(lr, 0.0, 1.0);
diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.016, 0.017, 0.019), max(clad, lin));
diffuseColor.rgb *= 1.0 - 0.8 * seam;
diffuseColor.rgb = mix(diffuseColor.rgb, bdg.rgb, bdg.a);
diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.03), max(max(bl, tl), lrm));`)
      .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
roughnessFactor = mix(roughnessFactor, 0.55, clad); roughnessFactor = mix(roughnessFactor, 0.4, lin);
roughnessFactor = mix(roughnessFactor, 0.8, seam); roughnessFactor = mix(roughnessFactor, 0.2, bdg.a);
roughnessFactor = mix(roughnessFactor, 0.08, max(bl, tl));`)
      .replace('#include <metalnessmap_fragment>', `#include <metalnessmap_fragment>
metalnessFactor = mix(metalnessFactor, 0.15, clad); metalnessFactor = mix(metalnessFactor, 0.7, lin);
metalnessFactor = mix(metalnessFactor, 0.0, max(bl, tl)); metalnessFactor = mix(metalnessFactor, 1.0, bdg.a);`)
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
totalEmissiveRadiance += uBladeCol * bl * uBlade + uTailCol * tl * uTail + uBladeCol * lr;
totalEmissiveRadiance += uBladeCol * boreGlow() * 0.035;`)
      .replace('#include <lights_physical_fragment>', `#include <lights_physical_fragment>
material.clearcoat *= (1.0 - 0.9 * max(clad, lin)) * (1.0 - seam);`);
  };
  m.customProgramCacheKey = () => 'rpf-hull';
  return m;
}

function rotorMaterial() {
  return new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { uSpin: { value: 0 }, uAngle: { value: 0 }, uGlow: { value: 0 } },
    vertexShader: `varying vec2 vP; void main(){ vP = position.xy; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }`,
    fragmentShader: `uniform float uSpin, uAngle, uGlow; varying vec2 vP;
      void main(){
        float r = length(vP) / ${(DUCT_RI - .006).toFixed(3)}; float a = atan(vP.y, vP.x);
        if (r > 0.995) discard;
        // Seven blades. Spinning, the shutter smears them into a faint disc,
        // denser toward the hub where the chord is wider.
        float ph = fract((a + uAngle) / 6.2831853 * 7.0);
        float still = smoothstep(0.14, 0.12, abs(ph - 0.5));
        float blur = 0.16 + 0.12 * (1.0 - r);
        float alpha = mix(still * 0.97, blur, uSpin) * smoothstep(0.17, 0.21, r);
        vec3 col = vec3(0.022, 0.023, 0.026) + vec3(1.0, 0.45, 0.12) * uGlow * 0.12 * smoothstep(0.75, 1.0, r);
        gl_FragColor = vec4(col, alpha);
      }`,
  });
}

export function createCar(env, badgeTex) {
  const group = new THREE.Group();
  const bodyMat = bodyMaterial(env);
  bodyMat.userData.u.uBadge.value = badgeTex; bodyMat.userData.u.uBadgeOn.value = badgeTex ? 1 : 0;
  const body = new THREE.Mesh(hullGeometry(.018), bodyMat);
  group.add(body);

  const glass = new THREE.MeshPhysicalMaterial({
    color: '#040507', metalness: 0, roughness: .025, clearcoat: 1, clearcoatRoughness: .01,
    ior: 1.52, specularIntensity: 1, envMap: env,
  });
  const canopy = new THREE.Mesh(canopyGeometry(.014), glass);
  group.add(canopy);

  const satin = new THREE.MeshPhysicalMaterial({ color: '#0b0c0e', metalness: .6, roughness: .42, envMap: env });
  const ducts = [];
  for (const [dx, dz] of DUCTS) {
    const d = new THREE.Group(); d.position.set(dx, DUCT_Y, dz);
    const ring = new THREE.Mesh(new THREE.TorusGeometry(DUCT_RI - .004, .006, 8, 160), new THREE.MeshBasicMaterial({ color: 0x000000 }));
    ring.rotation.x = Math.PI / 2; ring.position.y = .17; d.add(ring);
    const hub = new THREE.Mesh(new THREE.SphereGeometry(.08, 32, 16), satin); hub.scale.y = .65; hub.position.y = .03; d.add(hub);
    const tailCone = new THREE.Mesh(new THREE.ConeGeometry(.075, .18, 32), satin);
    tailCone.position.y = -.07; tailCone.rotation.x = Math.PI; d.add(tailCone);
    for (let k = 0; k < 5; k++) {
      const vane = new THREE.Mesh(new THREE.BoxGeometry(DUCT_RI * 2 - .01, .045, .01), satin);
      vane.position.y = -.06; vane.rotation.y = k * Math.PI / 5 + .3; d.add(vane);
    }
    const rotor = new THREE.Mesh(new THREE.CircleGeometry(DUCT_RI - .006, 120), rotorMaterial());
    rotor.rotation.x = -Math.PI / 2; rotor.position.y = .06; rotor.renderOrder = 2; d.add(rotor);
    group.add(d);
    ducts.push({ d, ring, rotor, side: Math.sign(dz), x: dx });
  }

  // Landing pads under the floor; they retract once airborne.
  const pads = [];
  for (const [px, pz] of [[1.05, .42], [1.05, -.42], [-1.2, .42], [-1.2, -.42]]) {
    const pad = new THREE.Mesh(new THREE.CylinderGeometry(.05, .065, .26, 24), satin);
    pad.geometry.translate(0, -.13, 0);
    pad.position.set(px, .262, pz); group.add(pad); pads.push(pad);
  }

  return {
    group, body, canopy, ducts, materials: { bodyMat, glass, satin },
    set({ blade = 1, reveal = 1, tail = 1, ductGlow = 1, spin = 1, rpmAngle = 0, gear = 0 } = {}) {
      bodyMat.userData.u.uBlade.value = blade * 34;
      bodyMat.userData.u.uReveal.value = reveal * 1.1;
      bodyMat.userData.u.uTail.value = tail * 20;
      for (const p of pads) p.scale.y = Math.max(.001, 1 - gear);
      const glows = ducts.map((_, i) => Array.isArray(ductGlow) ? ductGlow[i] : ductGlow);
      bodyMat.userData.u.uLip.value.set(...glows.map(g => 12 * g));
      ducts.forEach((d, i) => {
        const gl = Array.isArray(ductGlow) ? ductGlow[i] : ductGlow, g = gl * 9;
        d.ring.material.color.setRGB(g, .42 * g, .1 * g);
        d.rotor.material.uniforms.uSpin.value = Array.isArray(spin) ? spin[i] : spin;
        d.rotor.material.uniforms.uGlow.value = gl;
        d.rotor.material.uniforms.uAngle.value = rpmAngle * d.side + d.x;
      });
    },
  };
}
