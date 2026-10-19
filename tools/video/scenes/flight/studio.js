// The reveal stage: a black studio with long softboxes overhead, a lacquered
// floor that mirrors the car, and a hangar door at the far end that opens on
// the sunset.
import * as THREE from 'three';
import { RectAreaLightUniformsLib } from 'three/addons/lights/RectAreaLightUniformsLib.js';

// Softboxes as an environment map: the car's clearcoat shows them as long
// clean strips, which is most of what makes studio car photography read.
export function studioEnv(renderer) {
  const s = new THREE.Scene();
  const room = new THREE.Mesh(new THREE.BoxGeometry(40, 16, 40), new THREE.MeshBasicMaterial({ color: '#010102', side: THREE.BackSide }));
  room.position.y = 7; s.add(room);
  const panel = (w, h, pos, rot, k, col = [1, 1, 1]) => {
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ side: THREE.DoubleSide }));
    m.material.color.setRGB(col[0] * k, col[1] * k, col[2] * k);
    m.position.set(...pos); m.rotation.set(...rot); s.add(m);
  };
  // A large overhead scrim (brighter in the middle), long strips low at the
  // sides for the flanks, a cool rim strip behind, a warm kicker in front.
  for (let i = 0; i < 7; i++) {
    const k = 3.5 + 6 * Math.exp(-((i - 3) ** 2) / 4);
    panel(10, .62, [0, 6.2, (i - 3) * .64], [Math.PI / 2, 0, 0], k);
  }
  panel(14, .7, [0, 2.2, 7.5], [0, Math.PI, 0], 10);
  panel(14, .7, [0, 1.2, -7.5], [0, 0, 0], 7, [.92, .96, 1.06]);
  panel(.8, 4.5, [-11, 2.6, -2.5], [0, Math.PI / 2, 0], 9, [.9, .95, 1.08]);
  panel(.8, 4.5, [-11, 2.6, 2.5], [0, Math.PI / 2, 0], 9, [.9, .95, 1.08]);
  panel(6, .5, [11, .9, 0], [0, -Math.PI / 2, 0], 5, [1.05, .96, .88]);
  // Faint floor bounce.
  panel(30, 30, [0, .01, 0], [-Math.PI / 2, 0, 0], .02);
  const pm = new THREE.PMREMGenerator(renderer);
  const env = pm.fromScene(s, .015).texture;
  pm.dispose();
  return env;
}

export class Studio {
  constructor(renderer, env) {
    RectAreaLightUniformsLib.init();
    this.group = new THREE.Group();
    this.env = env;

    // Lacquered floor: its own shading plus the mirror image, mixed by
    // Fresnel and blurred more the further the reflected point is from the
    // floor (roughness), plus a soft contact shadow under the craft.
    this.floorU = {
      uRefl: { value: null }, uReflMat: { value: new THREE.Matrix4() }, uCarInv: { value: new THREE.Matrix4() },
      uLift: { value: 0 }, uReflAmt: { value: .9 }, uDoor: { value: 0 }, uStage: { value: 9 },
    };
    const fm = new THREE.MeshPhysicalMaterial({ color: '#0b0b0c', roughness: .42, metalness: 0, envMap: env, envMapIntensity: .6 });
    fm.onBeforeCompile = sh => {
      Object.assign(sh.uniforms, this.floorU);
      sh.vertexShader = sh.vertexShader
        .replace('#include <common>', '#include <common>\nvarying vec3 vW;')
        .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvW = (modelMatrix * vec4(transformed, 1.0)).xyz;');
      sh.fragmentShader = sh.fragmentShader
        .replace('#include <common>', `#include <common>
uniform sampler2D uRefl; uniform mat4 uReflMat, uCarInv; uniform float uLift, uReflAmt, uDoor, uStage; varying vec3 vW;
float hsh(vec2 p){ return fract(sin(dot(p, vec2(41.3, 289.1))) * 45758.5); }
float vn(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f);
  return mix(mix(hsh(i), hsh(i+vec2(1,0)), f.x), mix(hsh(i+vec2(0,1)), hsh(i+vec2(1,1)), f.x), f.y); }
float sdBox(vec2 p, vec2 b, float r){ vec2 d = abs(p) - b + r; return length(max(d, 0.0)) + min(max(d.x, d.y), 0.0) - r; }
float contact(){
  vec3 lp = (uCarInv * vec4(vW, 1.0)).xyz;
  float soft = 0.18 + uLift * 0.9;
  float d = sdBox(lp.xz, vec2(2.25, 0.8), 0.45);
  for (int i = 0; i < 4; i++) {
    vec2 c = vec2(i < 2 ? 1.52 : -1.58, (i == 0 || i == 2) ? 1.27 : -1.27);
    d = min(d, length(lp.xz - c) - 0.42);
  }
  return (1.0 - smoothstep(-soft * 0.6, soft, d)) * mix(0.9, 0.25, clamp(uLift / 1.6, 0.0, 1.0));
}`)
        .replace('#include <roughnessmap_fragment>', `#include <roughnessmap_fragment>
float mott = vn(vW.xz * 1.7) * 0.6 + vn(vW.xz * 7.0) * 0.4;
roughnessFactor = clamp(roughnessFactor + (mott - 0.5) * 0.07, 0.05, 1.0);`)
        .replace('#include <opaque_fragment>', `
vec3 V = normalize(cameraPosition - vW);
float F = 0.045 + 0.955 * pow(1.0 - clamp(V.y, 0.0, 1.0), 5.0);
vec4 pr = uReflMat * vec4(vW + vec3((mott - 0.5) * 0.002, 0.0, (vn(vW.xz * 3.1) - 0.5) * 0.002), 1.0);
vec2 ruv = pr.xy / pr.w;
float dist = length(vW - cameraPosition);
vec3 refl = textureLod(uRefl, ruv, 0.7).rgb;
float sh = contact();
outgoingLight *= 1.0 - sh;
outgoingLight += refl * F * uReflAmt * (1.0 - sh * 0.6);
// The stage falls off into darkness, like a cyclorama — no hard horizon.
outgoingLight *= exp(-max(length(vW.xz) - uStage, 0.0) / uStage);
#include <opaque_fragment>`);
    };
    this.floor = new THREE.Mesh(new THREE.PlaneGeometry(400, 400), fm);
    this.floor.rotation.x = -Math.PI / 2;
    this.group.add(this.floor);

    // Haze behind the car so its silhouette separates from black.
    this.haze = new THREE.Mesh(new THREE.PlaneGeometry(60, 30), new THREE.ShaderMaterial({
      transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
      uniforms: { uAmt: { value: 1 }, uCol: { value: new THREE.Color(.10, .115, .14) } },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: `uniform float uAmt; uniform vec3 uCol; varying vec2 vUv;
        void main(){ vec2 d = (vUv - vec2(0.5, 0.18)) * vec2(1.0, 2.0); float g = exp(-dot(d, d) * 5.0);
          gl_FragColor = vec4(uCol * g * uAmt, 1.0); }`,
    }));
    this.group.add(this.haze);

    // A moving softbox for the light sweep in the opening shot.
    this.sweep = new THREE.RectAreaLight('#ffffff', 0, 7, .5);
    this.group.add(this.sweep);

    // Hangar door: a wall with two leaves; behind them, the evening outside.
    const wallMat = new THREE.MeshStandardMaterial({ color: '#060607', roughness: .8, envMap: env, envMapIntensity: .3 });
    this.doorGroup = new THREE.Group();
    const wall = new THREE.Mesh(new THREE.PlaneGeometry(80, 30), wallMat);
    wall.position.set(0, 15, -.05);
    this.outside = new THREE.Mesh(new THREE.PlaneGeometry(16, 8), new THREE.ShaderMaterial({
      uniforms: { uK: { value: 0 } },
      vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
      fragmentShader: `uniform float uK; varying vec2 vUv;
        void main(){ vec3 sky = mix(vec3(1.0, 0.55, 0.24), vec3(0.55, 0.62, 0.85), smoothstep(0.1, 0.9, vUv.y));
          sky = mix(vec3(1.6, 0.9, 0.45), sky, smoothstep(0.0, 0.22, vUv.y)); gl_FragColor = vec4(sky * uK, 1.0); }`,
    }));
    this.outside.position.set(0, 4, -.2);
    this.leafL = new THREE.Mesh(new THREE.BoxGeometry(8.2, 8.2, .3), wallMat);
    this.leafR = this.leafL.clone();
    this.leafL.position.set(-4.1, 4.1, .1); this.leafR.position.set(4.1, 4.1, .1);
    // The wall has a hole where the door is: four slabs around it.
    const slab = (w, h, x, y) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), wallMat); m.position.set(x, y, 0); this.doorGroup.add(m); };
    slab(40, 30, -28, 15); slab(40, 30, 28, 15); slab(16, 22, 0, 19);
    this.doorGroup.add(this.outside, this.leafL, this.leafR);
    this.doorLight = new THREE.RectAreaLight(new THREE.Color(1, .62, .36), 0, 16, 8);
    this.doorLight.position.set(0, 4, .5);
    this.doorGroup.add(this.doorLight);
    this.group.add(this.doorGroup);
    void wall;
  }

  // open: 0 closed … 1 fully open.
  setDoor(open, k = 1) {
    this.leafL.position.x = -4.1 - open * 8.2;
    this.leafR.position.x = 4.1 + open * 8.2;
    this.outside.material.uniforms.uK.value = 9 * k;
    this.doorLight.intensity = 26 * open * k;
    this.floorU.uDoor.value = open;
  }
}
