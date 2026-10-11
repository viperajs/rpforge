/**
 * When everything happens (frames at 30 fps) and where the camera goes.
 *
 *   0.0s  Hook         "1 credit = 1 script."
 *   1.5s  dive         the camera dives through the gap beside "="
 *   2.3s  Composer     prompt typed → price tag lands → click → file streams
 *   6.0s  whip right   to the price list
 *   6.7s  Price list   what a credit buys
 *   9.3s  rack focus   the list falls out of focus; the promise comes in
 *  11.2s  pull back    the promise shrinks into the end card's fine print
 *  12.0s  End card     Builder pack, logo, URL — held to 15.0s
 *
 * Each transition moves the camera on a different axis (in, across, focus,
 * out), but nothing ever cuts: it is one camera in one space throughout.
 */
import {SAFE_CENTER_Y} from './brand';
import {L} from './layout';
import {ANCHOR, aim, buildMoves, type Cam, type CamKey, FOCAL, PUSH, type Vec3} from './lib/camera';
import {EASE} from './lib/motion';
import {T} from './beats';

export {T};

// The promise fills the frame because the camera sits 2.7× closer to the end
// card than it will at rest; the pull back to 1× shrinks it into place.
export const PROMISE_ZOOM = 2.7;
export const PROMISE_SCREEN = {
  size: 138, // headline size as seen on screen
  tops: [612, 750, 930, 1068], // screen y of each headline line
  sy: SAFE_CENTER_Y,
  planeV: L.end.sublineY + 20, // the plane point the promise shot is aimed at
};

// Inverse of aim(): where a plane must sit so that `cam` frames it as `shot`.
const placeFor = (
  cam: Cam,
  frame: number,
  shot: {u: number; v: number; sx?: number; sy: number; zoom: number},
): Vec3 => ({
  x: cam.x - (shot.u - ANCHOR.x) + ((shot.sx ?? ANCHOR.x) - ANCHOR.x) / shot.zoom,
  y: cam.y - (shot.v - ANCHOR.y) + (shot.sy - ANCHOR.y) / shot.zoom,
  z: cam.z + FOCAL / shot.zoom + PUSH * frame,
});

// The hook's empty pocket beside the equals sign. The composer sits right
// behind it, so the camera dives through the gap: the words part around the
// lens instead of fading in front of it.
const GAP = {u: 650, v: L.hook.eqY + L.hook.eqBar.h + L.hook.eqBar.gap / 2};
const COMPOSER_CENTRE_V = L.ui.card.y + L.ui.card.h / 2;
const UI: Vec3 = {x: GAP.u - ANCHOR.x, y: GAP.v - COMPOSER_CENTRE_V, z: 2050};
const LIST: Vec3 = {x: UI.x + 1750, y: UI.y + 760, z: 2500};

// Camera framing for each held shot.
const uiTop = {u: ANCHOR.x, v: COMPOSER_CENTRE_V + 22, sy: SAFE_CENTER_Y};
// Lean in on the button so the price tag reads big as it lands (the card
// still fits the frame at this zoom).
const uiLean = {u: ANCHOR.x, v: L.ui.button.y - 60, sy: SAFE_CENTER_Y, zoom: 1.12};
const uiFile = {u: ANCHOR.x, v: L.ui.file.y + 330, sy: SAFE_CENTER_Y + 20};
const listShot = {u: ANCHOR.x, v: 912, sy: SAFE_CENTER_Y};
const promiseShot = {u: ANCHOR.x, v: PROMISE_SCREEN.planeV, sy: PROMISE_SCREEN.sy, zoom: PROMISE_ZOOM};
const endShot = {u: ANCHOR.x, v: 892, sy: SAFE_CENTER_Y};

// The end card is placed in front of the list, on the same line of sight, so
// the rack focus needs no sideways move — only a small push and a defocus.
const RACK_PUSH = 60;
const listCam = aim(LIST, T.drop[1], listShot);
const END = placeFor({...listCam, z: listCam.z + RACK_PUSH}, T.drop[1], promiseShot);

export const PLANES = {hook: {x: 0, y: 0, z: 0}, ui: UI, list: LIST, end: END} satisfies Record<string, Vec3>;

export const CAM_START: Cam = {...aim(PLANES.hook, 0, {zoom: 0.93}), x: -26, roll: -1.4};

const KEYS: CamKey[] = [
  // Opening settle: the shot rights itself while the hook lands.
  {from: 0, to: 30, target: aim(PLANES.hook, 30), ease: EASE.out},
  // Dive through the gap into the app.
  {from: T.fly[0], to: T.fly[1], target: aim(PLANES.ui, T.fly[1] + 8, uiTop), ease: EASE.dive},
  // Lean in on the button as the price lands.
  {from: 96, to: 126, target: aim(PLANES.ui, 126, uiLean), ease: EASE.move},
  // Tilt down to the file as it streams.
  {from: T.tilt[0], to: T.tilt[1], target: aim(PLANES.ui, T.tilt[1], uiFile), ease: EASE.move},
  // Whip right to the price list, rolling into the turn and out of it.
  {from: T.whip[0], to: T.whip[0] + 11, target: {roll: -2.2}, ease: EASE.move},
  {from: T.whip[0] + 9, to: T.whip[1] + 6, target: {roll: 0}, ease: EASE.move},
  {from: T.whip[0], to: T.whip[1], target: aim(PLANES.list, T.whip[1] + 10, listShot), ease: EASE.whip},
  // Rack focus: a small push while the list defocuses and the promise rises.
  {from: T.drop[0], to: T.drop[1], target: aim(PLANES.end, T.drop[1], promiseShot), ease: EASE.move},
  // Pull back: the promise shrinks into the end card.
  {from: T.pull[0], to: T.pull[1], target: aim(PLANES.end, T.pull[1] + 30, endShot), ease: EASE.glide},
];

export const CAM_MOVES = buildMoves(CAM_START, KEYS);
