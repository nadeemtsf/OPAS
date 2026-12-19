import { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import type { GlobeMethods } from "react-globe.gl";
import type { Debris, DebrisInstance, HoveredDebris } from "../types";
import { EARTH_RADIUS_KM } from "../constants";
import type { LivePositions } from "./useLivePositions";

const DEBRIS_GEO = new THREE.SphereGeometry(0.5, 6, 6);
const DEBRIS_MAT = new THREE.MeshBasicMaterial({
  color: 0x64b4ff,
  transparent: true,
  opacity: 0.7,
});

const HIDDEN = new THREE.Matrix4().makeScale(0, 0, 0);

/**
 * Render the debris catalog as a single InstancedMesh (one draw call for
 * tens of thousands of objects) and provide hover picking via raycasting.
 *
 * Initial positions come from the catalogue snapshot; when `live` positions
 * arrive from the propagation worker the instance matrices are updated in
 * place. Objects that fail to propagate (e.g. decayed) are hidden.
 */
export function useGlobeDebris(
  globeRef: React.RefObject<GlobeMethods | undefined>,
  debris: Debris[],
  live: LivePositions | null,
) {
  const instancedRef = useRef<THREE.InstancedMesh | null>(null);
  const liveRef = useRef<LivePositions | null>(null);
  const [hoveredDebris, setHoveredDebris] = useState<HoveredDebris | null>(null);

  const instances = useMemo<DebrisInstance[]>(
    () =>
      debris.map((d) => ({
        lat: d.location.coordinates[1],
        lng: d.location.coordinates[0],
        alt: d.altitude_km / EARTH_RADIUS_KM,
        name: d.name,
        norad_id: d.norad_id,
        altitude_km: d.altitude_km,
      })),
    [debris],
  );
  const debrisReady = instances.length > 0;

  useEffect(() => {
    if (!debrisReady || !globeRef.current) return;

    const globe = globeRef.current;
    const scene = globe.scene();

    const pts = instances;

    const mesh = new THREE.InstancedMesh(DEBRIS_GEO, DEBRIS_MAT, pts.length);
    const dummy = new THREE.Object3D();

    for (let i = 0; i < pts.length; i++) {
      const coords = globe.getCoords(pts[i].lat, pts[i].lng, pts[i].alt);
      if (coords) {
        dummy.position.set(coords.x, coords.y, coords.z);
        dummy.updateMatrix();
        mesh.setMatrixAt(i, dummy.matrix);
      }
    }
    mesh.instanceMatrix.needsUpdate = true;
    scene.add(mesh);
    instancedRef.current = mesh;

    return () => {
      scene.remove(mesh);
      mesh.dispose();
      if (instancedRef.current === mesh) instancedRef.current = null;
    };
  }, [debrisReady, instances, globeRef]);

  useEffect(() => {
    liveRef.current = live;
    const mesh = instancedRef.current;
    const globe = globeRef.current;
    if (!live || !mesh || !globe || live.positions.length !== mesh.count * 3) return;

    const p = live.positions;
    const dummy = new THREE.Object3D();
    for (let i = 0; i < mesh.count; i++) {
      const lat = p[i * 3];
      if (Number.isNaN(lat)) {
        mesh.setMatrixAt(i, HIDDEN);
        continue;
      }
      const coords = globe.getCoords(lat, p[i * 3 + 1], p[i * 3 + 2] / EARTH_RADIUS_KM);
      dummy.position.set(coords.x, coords.y, coords.z);
      dummy.updateMatrix();
      mesh.setMatrixAt(i, dummy.matrix);
    }
    mesh.instanceMatrix.needsUpdate = true;
    // Raycasting culls against the bounding sphere, which must follow the objects.
    mesh.computeBoundingSphere();
  }, [live, globeRef]);

  useEffect(() => {
    if (!debrisReady || !globeRef.current) return;

    const globe = globeRef.current;
    const renderer = globe.renderer();
    const camera = globe.camera();
    const canvas: HTMLCanvasElement = renderer.domElement;

    const raycaster = new THREE.Raycaster();
    const mouse = new THREE.Vector2();
    let rafId: number | null = null;
    let lastEvent: MouseEvent | null = null;

    function setAutoRotate(enabled: boolean) {
      const controls = globeRef.current?.controls?.();
      if (controls) controls.autoRotate = enabled;
    }

    function tick() {
      rafId = null;
      if (!lastEvent || !instancedRef.current) return;

      const rect = canvas.getBoundingClientRect();
      mouse.x = ((lastEvent.clientX - rect.left) / rect.width) * 2 - 1;
      mouse.y = -((lastEvent.clientY - rect.top) / rect.height) * 2 + 1;

      raycaster.setFromCamera(mouse, camera);
      const intersects = raycaster.intersectObject(instancedRef.current);

      if (intersects.length > 0 && intersects[0].instanceId !== undefined) {
        const id = intersects[0].instanceId;
        const hit = instances[id];
        if (hit) {
          const p = liveRef.current?.positions;
          const data = p && !Number.isNaN(p[id * 3])
            ? { ...hit, lat: p[id * 3], lng: p[id * 3 + 1], altitude_km: p[id * 3 + 2] }
            : hit;
          setHoveredDebris({ x: lastEvent.clientX, y: lastEvent.clientY, data });
          setAutoRotate(false);
          return;
        }
      }
      setHoveredDebris(null);
      setAutoRotate(true);
    }

    function onMouseMove(e: MouseEvent) {
      lastEvent = e;
      if (rafId === null) {
        rafId = requestAnimationFrame(tick);
      }
    }

    function onMouseLeave() {
      setHoveredDebris(null);
      setAutoRotate(true);
    }

    canvas.addEventListener("mousemove", onMouseMove);
    canvas.addEventListener("mouseleave", onMouseLeave);

    return () => {
      canvas.removeEventListener("mousemove", onMouseMove);
      canvas.removeEventListener("mouseleave", onMouseLeave);
      if (rafId !== null) cancelAnimationFrame(rafId);
    };
  }, [debrisReady, instances, globeRef]);

  useEffect(() => {
    function enable() {
      const controls = globeRef.current?.controls?.();
      if (controls) {
        controls.autoRotate = true;
        controls.autoRotateSpeed = 0.25;
      }
    }
    enable();
    const timer = setTimeout(enable, 200);
    return () => clearTimeout(timer);
  }, [globeRef]);

  return { hoveredDebris };
}
