// RPForge — "Beyond the road". Entry point: renderer, worlds, shot list and
// window.render(t) for ../../frames.js.
import * as THREE from 'three';
import { Film, lens, disc } from './post.js';
import { createCar } from './car.js';
import { Studio, studioEnv } from './studio.js';
import { Mirror } from './mirror.js';
import { bakeSky, skyDome, sunMesh, SUN_DIR } from './sky.js';
import { oceanMaterial, Spray, TRAIL_N } from './ocean.js';
import { SHOTS as FILM_SHOTS, DEBUG_SHOTS, DURATION, FPS, overlay, soundCues } from './shots.js';
import { r2, hash, clamp } from './util.js';

const W = 1080, H = 1920;
const q = new URLSearchParams(location.search);
const SAMPLES = Number(q.get('samples') || 10);
const SHOTS = q.get('debug') ? DEBUG_SHOTS : FILM_SHOTS;

window.SCENE = { width: W, height: H, duration: DURATION, fps: FPS };
window.SFX = soundCues();

const canvas = document.getElementById('c');
const renderer = new THREE.WebGLRenderer({ canvas, antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' });
renderer.setPixelRatio(1); renderer.setSize(W, H, false);
renderer.toneMapping = THREE.NoToneMapping;
renderer.outputColorSpace = THREE.LinearSRGBColorSpace;
renderer.shadowMap.enabled = false;

const film = new Film(renderer, W, H);
const camera = new THREE.PerspectiveCamera(40, W / H, .05, 6000);

async function texture(url, srgb = true) {
  const t = await new THREE.TextureLoader().loadAsync(url);
  if (srgb) t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  return t;
}

const worlds = {};
let car;

window.sceneReady = (async () => {
  const badge = await texture('../../../promo/logo/mark.png');
  const envStudio = studioEnv(renderer);
  car = createCar(envStudio, badge);

  const studioScene = new THREE.Scene();
  studioScene.background = new THREE.Color(0, 0, 0);
  const studio = new Studio(renderer, envStudio);
  studioScene.add(studio.group);
  studio.doorGroup.position.set(20, 0, 0); studio.doorGroup.rotation.y = -Math.PI / 2;
  studio.doorLight.rotation.y = Math.PI;
  studio.haze.position.set(-14, 4, 0); studio.haze.rotation.y = Math.PI / 2;
  // Dust the downwash lifts off the floor at take-off, backlit by the haze.
  const dust = new Spray(1800, { y0: .04, vh: [2.5, 7.5], vv: [.05, .8], drag: 1.25, grav: .04, life: 2.6, falloff: 1.3, spread: [.1, .5], keep: 0 });
  dust.mat.uniforms.uSun.value.set(-1, .22, .25).normalize();
  dust.mat.uniforms.uBase.value.setRGB(.012, .012, .015);
  dust.mat.uniforms.uGlow.value.setRGB(.4, .41, .46);
  dust.mat.uniforms.uSize.value.set(.12, 1.5);
  dust.mat.uniforms.uAlpha.value = .055;
  dust.mat.uniforms.uScale.value = H;
  studioScene.add(dust.points);
  const studioMirror = new Mirror(W >> 1, H >> 1);
  studio.floorU.uRefl.value = studioMirror.target.texture;
  worlds.studio = {
    scene: studioScene, env: envStudio, studio, mirror: studioMirror, dust,
    enter() { studioScene.add(car.group); this.setEnv(envStudio); },
    setEnv(e) { for (const m of Object.values(car.materials)) m.envMap = e; },
    setEnvIntensity(k) { for (const m of Object.values(car.materials)) m.envMapIntensity = k; },
    beforeSample(cam, st) {
      studio.floorU.uCarInv.value.copy(car.group.matrixWorld).invert();
      studio.floorU.uLift.value = Math.max(0, car.group.position.y);
      studioMirror.render(renderer, studioScene, cam, [studio.floor]);
      studio.floorU.uReflMat.value.copy(studioMirror.matrix);
    },
  };
  renderer.compile(studioScene, camera);

  // ---- open water at sunset
  const { cube, env: envSky } = bakeSky(renderer, 2048);
  const oceanScene = new THREE.Scene();
  oceanScene.background = cube;
  const dome = skyDome(); oceanScene.add(dome);
  const sun = sunMesh(); oceanScene.add(sun);
  const sunLight = new THREE.DirectionalLight(new THREE.Color(1, .6, .34), 3.2);
  sunLight.position.copy(SUN_DIR).multiplyScalar(100); oceanScene.add(sunLight, sunLight.target);
  const oceanMat = oceanMaterial(cube);
  oceanMat.uniforms.uSun.value.copy(SUN_DIR);
  const ocean = new THREE.Mesh(new THREE.PlaneGeometry(80000, 80000), oceanMat);
  ocean.rotation.x = -Math.PI / 2; oceanScene.add(ocean);
  const spray = new Spray();
  spray.mat.uniforms.uSun.value.copy(SUN_DIR);
  spray.mat.uniforms.uScale.value = H;
  oceanScene.add(spray.points);
  const oceanMirror = new Mirror(W >> 1, H >> 1);
  oceanMat.uniforms.uMirror.value = oceanMirror.target.texture;
  worlds.ocean = {
    scene: oceanScene, ocean, spray, sun, dome, oceanMat, sunLight,
    enter() { oceanScene.add(car.group); this.setEnv(envSky); this.setEnvIntensity(1.45); },
    setEnv(e) { for (const m of Object.values(car.materials)) m.envMap = e; },
    setEnvIntensity(k) { for (const m of Object.values(car.materials)) m.envMapIntensity = k; },
    beforeSample(cam, st) {
      const cp = new THREE.Vector3().setFromMatrixPosition(cam.matrixWorld);
      ocean.position.set(cp.x, 0, cp.z);
      dome.position.copy(cp);
      sun.position.copy(cp).addScaledVector(SUN_DIR, 4000);
      sun.lookAt(cp); sun.scale.setScalar(2 * 4000 * Math.tan(THREE.MathUtils.degToRad(.29)));
      oceanMat.uniforms.uTime.value = st.time;
      if (st.trail) st.trail.forEach((v, j) => oceanMat.uniforms.uTrail.value[j].set(v[0], v[1], v[2], v[3]));
      // The mirror image holds only the craft, on transparent black.
      const bg = oceanScene.background; oceanScene.background = null;
      renderer.setClearColor(0x000000, 0);
      oceanMirror.render(renderer, oceanScene, cam, [ocean, sun, dome, spray.points]);
      renderer.setClearColor(0x000000, 1);
      oceanScene.background = bg;
      oceanMat.uniforms.uMirrorMat.value.copy(oceanMirror.matrix);
      dome.visible = !!st.dome;
    },
  };
  renderer.compile(oceanScene, camera);
  // ---- end card: the light bar alone on the dark ground, in screen space
  const cardScene = new THREE.Scene();
  const cardMat = new THREE.ShaderMaterial({
    depthTest: false, depthWrite: false,
    uniforms: { uReveal: { value: 0 }, uK: { value: 0 }, uGlow: { value: 0 }, uAspect: { value: W / H } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy * 2.0, 0.0, 1.0); }',
    fragmentShader: `uniform float uReveal, uK, uGlow, uAspect; varying vec2 vUv;
      void main(){
        vec2 p = vec2((vUv.x - 0.5) * uAspect, vUv.y - (1.0 - 1095.0 / 1920.0));
        vec3 ground = vec3(0.0035, 0.0035, 0.005);
        // Warm glow behind the mark, rising with the reveal.
        vec2 g = vec2(p.x, (vUv.y - (1.0 - 900.0 / 1920.0)) * 1.4);
        ground += vec3(0.05, 0.02, 0.006) * exp(-dot(g, g) * 9.0) * uGlow;
        float hw = uReveal * 0.33;
        float along = 1.0 - smoothstep(hw - 0.02, hw + 0.002, abs(p.x));
        float core = exp(-pow(p.y / 0.0011, 2.0)) * along;
        float halo = exp(-pow(p.y / 0.006, 2.0)) * along * 0.12;
        vec3 c = ground + vec3(1.0, 0.5, 0.16) * (core * 26.0 + halo * 8.0) * uK;
        gl_FragColor = vec4(c, 1.0);
      }`,
  });
  cardScene.add(new THREE.Mesh(new THREE.PlaneGeometry(1, 1), cardMat));
  worlds.card = { scene: cardScene, card: cardMat, enter() {}, beforeSample() {} };

  // WebGL runs asynchronously: read a pixel so the bakes are finished before
  // frames.js starts its clock.
  const px = new Uint16Array(4);
  renderer.readRenderTargetPixels(film.accum, 0, 0, 1, 1, px);
})();

let current = null;
function shotAt(t) {
  for (const s of SHOTS) if (t >= s.t0 && t < s.t1) return s;
  return SHOTS[SHOTS.length - 1];
}

window.render = t => {
  const shot = shotAt(t);
  const world = worlds[shot.world];
  // Clip planes per world: close-ups in the studio, the horizon at sea.
  camera.near = shot.world === 'ocean' ? .3 : .05; camera.far = shot.world === 'ocean' ? 45000 : 600;
  if (current !== shot.world) { world.enter(); current = shot.world; }
  const frameIdx = Math.round(t * FPS);
  const shutter = (shot.shutter ?? .5) / FPS;
  const n = shot.samples ? Math.min(shot.samples, SAMPLES) : SAMPLES;
  let look = {};
  film.frame(n, i => {
    // Stratified time across the shutter, kept inside the shot (no blur across a cut).
    const [u, v] = r2(i, frameIdx * 7);
    const ts = clamp(t + ((i + hash(frameIdx * 3.1 + i)) / n - .5) * shutter, shot.t0, shot.t1 - 1e-4);
    const st = shot.at(ts, { car, world });
    look = st.look || {};
    // Camera body
    camera.position.copy(st.cam.pos);
    camera.up.set(0, 1, 0);
    camera.lookAt(st.cam.look);
    if (st.cam.roll) camera.rotateZ(st.cam.roll);
    camera.updateMatrixWorld(true);
    const [ax, ay] = disc(u, v);
    const [jx, jy] = r2(i + 31, frameIdx * 13);
    lens(camera, { focal: st.cam.focal, focus: st.cam.focus, fstop: st.cam.fstop ?? 2.8,
      eye: [ax, ay], px: [(jx - .5) * 1.2, (jy - .5) * 1.2], W, H });
    world.beforeSample(camera, st);
    renderer.setRenderTarget(film.sample);
    renderer.render(world.scene, camera);
  }, () => ({ ...look, frame: frameIdx }));
  overlay(t);
};
