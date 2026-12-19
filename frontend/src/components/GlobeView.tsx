import { useCallback, useEffect, useMemo, useRef } from "react";
import Globe, { type GlobeMethods } from "react-globe.gl";
import * as THREE from "three";

import type { Debris, FocusTarget, GlobePoint, TrajectoryPoint } from "../types";
import { useGlobeSize } from "../hooks/useGlobeSize";
import { useGlobeDebris } from "../hooks/useGlobeDebris";
import { DebrisTooltip } from "./DebrisTooltip";

interface Props {
  debris: Debris[];
  markers: GlobePoint[];
  trajectory: TrajectoryPoint[];
  focus: FocusTarget | null;
}

const EARTH_TEXTURE = "https://unpkg.com/three-globe/example/img/earth-blue-marble.jpg";

/**
 * Everything that depends on Three.js lives in this component so it can be
 * lazy-loaded: the control panel renders immediately while the ~2 MB WebGL
 * bundle downloads in the background.
 */
export default function GlobeView({ debris, markers, trajectory, focus }: Props) {
  const globeRef = useRef<GlobeMethods>(undefined);
  const { containerRef, globeSize } = useGlobeSize();
  const { hoveredDebris } = useGlobeDebris(globeRef, debris);

  useEffect(() => {
    if (!focus || !globeRef.current) return;
    globeRef.current.pointOfView(
      { lat: focus.lat, lng: focus.lng, altitude: focus.altitude },
      focus.durationMs,
    );
  }, [focus]);

  const pathsData = useMemo(
    () => (trajectory.length ? [{ points: trajectory }] : []),
    [trajectory],
  );

  const customThreeObject = useCallback((d: object) => {
    const pt = d as GlobePoint;
    const geo = new THREE.SphereGeometry(pt.radius, 8, 8);
    const mat = new THREE.MeshBasicMaterial({
      color: pt.color,
      transparent: true,
      opacity: pt.opacity ?? 1,
      depthWrite: (pt.opacity ?? 1) > 0.5,
    });
    return new THREE.Mesh(geo, mat);
  }, []);

  const customThreeObjectUpdate = useCallback((obj: THREE.Object3D, d: object) => {
    const pt = d as GlobePoint;
    Object.assign(obj.position, globeRef.current?.getCoords(pt.lat, pt.lng, pt.alt));
  }, []);

  const customLayerLabel = useCallback((d: object) => (d as GlobePoint).label, []);
  const pathColor = useCallback(() => "#10b981", []);

  return (
    <div
      ref={containerRef}
      className="absolute inset-0"
      role="img"
      aria-label="3D globe showing tracked orbital objects and the planned launch trajectory"
    >
      <Globe
        ref={globeRef}
        width={globeSize.w}
        height={globeSize.h}
        globeImageUrl={EARTH_TEXTURE}
        backgroundColor="rgba(0,0,0,0)"
        customLayerData={markers}
        customThreeObject={customThreeObject}
        customThreeObjectUpdate={customThreeObjectUpdate}
        customLayerLabel={customLayerLabel}
        pathsData={pathsData}
        pathPoints="points"
        pathPointLat="lat"
        pathPointLng="lng"
        pathPointAlt="alt"
        pathColor={pathColor}
        pathDashLength={0.05}
        pathDashGap={0.008}
        pathDashAnimateTime={15000}
        pathStroke={2}
        animateIn={true}
      />
      {hoveredDebris && <DebrisTooltip hoveredDebris={hoveredDebris} />}
    </div>
  );
}
