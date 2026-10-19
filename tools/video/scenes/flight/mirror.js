// Planar reflection (the same construction as three's Reflector): render the
// scene from the camera mirrored in a horizontal plane, with an oblique near
// plane so nothing under the surface leaks in. Floors and water sample the
// result through `matrix`, distorted by their own normals.
import * as THREE from 'three';

export class Mirror {
  constructor(w, h, { height = 0, bias = .003 } = {}) {
    this.target = new THREE.WebGLRenderTarget(w, h, {
      type: THREE.HalfFloatType, generateMipmaps: true,
      minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter,
    });
    this.matrix = new THREE.Matrix4();
    this.cam = new THREE.PerspectiveCamera();
    this.height = height; this.bias = bias;
  }

  render(renderer, scene, camera, hide = []) {
    const n = new THREE.Vector3(0, 1, 0), p0 = new THREE.Vector3(0, this.height, 0);
    const camPos = new THREE.Vector3().setFromMatrixPosition(camera.matrixWorld);
    if (camPos.y <= this.height) return;
    const rot = new THREE.Matrix4().extractRotation(camera.matrixWorld);
    const view = p0.clone().sub(camPos).reflect(n).negate().add(p0);
    // Keep the mirror camera under the eye, not under the origin.
    view.x = camPos.x; view.z = camPos.z;
    const look = new THREE.Vector3(0, 0, -1).applyMatrix4(rot).add(camPos);
    const target = p0.clone().sub(look).reflect(n).negate().add(p0);
    target.x = look.x; target.z = look.z;
    const vc = this.cam;
    vc.position.copy(view);
    vc.up.set(0, 1, 0).applyMatrix4(rot).reflect(n);
    vc.lookAt(target);
    vc.far = camera.far; vc.near = camera.near;
    vc.updateMatrixWorld();
    vc.projectionMatrix.copy(camera.projectionMatrix);
    this.matrix.set(.5, 0, 0, .5, 0, .5, 0, .5, 0, 0, .5, .5, 0, 0, 0, 1)
      .multiply(vc.projectionMatrix).multiply(vc.matrixWorldInverse);
    // Oblique clipping (Lengyel).
    const plane = new THREE.Plane().setFromNormalAndCoplanarPoint(n, p0).applyMatrix4(vc.matrixWorldInverse);
    const clip = new THREE.Vector4(plane.normal.x, plane.normal.y, plane.normal.z, plane.constant);
    const e = vc.projectionMatrix.elements, q = new THREE.Vector4(
      (Math.sign(clip.x) + e[8]) / e[0], (Math.sign(clip.y) + e[9]) / e[5], -1, (1 + e[10]) / e[14]);
    clip.multiplyScalar(2 / clip.dot(q));
    e[2] = clip.x; e[6] = clip.y; e[10] = clip.z + 1 - this.bias; e[14] = clip.w;
    vc.projectionMatrixInverse.copy(vc.projectionMatrix).invert();

    const vis = hide.map(o => o.visible); hide.forEach(o => { o.visible = false; });
    const prev = renderer.getRenderTarget();
    renderer.setRenderTarget(this.target); renderer.clear();
    renderer.render(scene, vc);
    renderer.setRenderTarget(prev);
    hide.forEach((o, i) => { o.visible = vis[i]; });
  }
}
