import { useCallback, useEffect, useMemo, useRef } from "react";
import Globe, { type GlobeMethods } from "react-globe.gl";
import * as THREE from "three";

import type { ApproachRing, Debris, FocusTarget, GlobePoint, TrajectoryPoint } from "../types";
import type { LivePositions } from "../hooks/useLivePositions";
import { useGlobeSize } from "../hooks/useGlobeSize";
import { useGlobeDebris } from "../hooks/useGlobeDebris";
import { DebrisTooltip } from "./DebrisTooltip";

interface Props {
  debris: Debris[];
  markers: GlobePoint[];
  trajectory: TrajectoryPoint[];
  focus: FocusTarget | null;
  live: LivePositions | null;
  /** Launch vehicle position during mission playback, or null. */
  vehicle: TrajectoryPoint | null;
  rings: ApproachRing[];
  /** Keep the camera on the vehicle (used while the mission is playing). */
  followVehicle: boolean;
}

/** How often the follow camera re-targets, and how long each glide takes. */
const FOLLOW_INTERVAL_MS = 1200;

const VEHICLE_GEO = new THREE.SphereGeometry(1.1, 16, 16);
const VEHICLE_MAT = new THREE.MeshBasicMaterial({ color: 0xffffff });
const VEHICLE_GLOW_GEO = new THREE.SphereGeometry(2.6, 16, 16);
const VEHICLE_GLOW_MAT = new THREE.MeshBasicMaterial({
  color: 0x34d399,
  transparent: true,
  opacity: 0.3,
  depthWrite: false,
});

const EARTH_TEXTURE = "https://unpkg.com/three-globe/example/img/earth-blue-marble.jpg";

/**
 * Everything that depends on Three.js lives in this component so it can be
 * lazy-loaded: the control panel renders immediately while the ~2 MB WebGL
 * bundle downloads in the background.
 */
export default function GlobeView({ debris, markers, trajectory, focus, live, vehicle, rings, followVehicle }: Props) {
  const globeRef = useRef<GlobeMethods>(undefined);
  const { containerRef, globeSize } = useGlobeSize();
  const { hoveredDebris } = useGlobeDebris(globeRef, debris, live);
  const vehicleRef = useRef<THREE.Group | null>(null);

  // One persistent mesh for the vehicle, moved as the mission clock advances.
  useEffect(() => {
    const globe = globeRef.current;
    if (!globe) return;
    const group = new THREE.Group();
    group.add(new THREE.Mesh(VEHICLE_GEO, VEHICLE_MAT));
    group.add(new THREE.Mesh(VEHICLE_GLOW_GEO, VEHICLE_GLOW_MAT));
    group.visible = false;
    globe.scene().add(group);
    vehicleRef.current = group;
    return () => {
      globe.scene().remove(group);
      vehicleRef.current = null;
    };
  }, []);

  useEffect(() => {
    const group = vehicleRef.current;
    const globe = globeRef.current;
    if (!group || !globe) return;
    group.visible = vehicle !== null;
    if (vehicle) Object.assign(group.position, globe.getCoords(vehicle.lat, vehicle.lng, vehicle.alt));
  }, [vehicle]);

  // Follow camera: glide toward the vehicle at a fixed cadence rather than
  // every frame, so it stays smooth and the user can still see the scene turn.
  const vehicleForCamera = useRef(vehicle);
  useEffect(() => {
    vehicleForCamera.current = vehicle;
  }, [vehicle]);
  useEffect(() => {
    if (!followVehicle) return;
    const glide = () => {
      const v = vehicleForCamera.current;
      if (v && globeRef.current) {
        globeRef.current.pointOfView({ lat: v.lat, lng: v.lng, altitude: 1.8 }, FOLLOW_INTERVAL_MS);
      }
    };
    glide();
    const timer = setInterval(glide, FOLLOW_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [followVehicle]);

  const ringColor = useCallback(
    (d: object) => {
      const intensity = (d as ApproachRing).intensity;
      return (t: number) => `rgba(248, 113, 113, ${(1 - t) * (0.35 + 0.65 * intensity)})`;
    },
    [],
  );
  const ringMaxRadius = useCallback((d: object) => 2 + 4 * (d as ApproachRing).intensity, []);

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
        ringsData={rings}
        ringLat="lat"
        ringLng="lng"
        ringAltitude="alt"
        ringColor={ringColor}
        ringMaxRadius={ringMaxRadius}
        ringPropagationSpeed={3}
        ringRepeatPeriod={700}
        animateIn={true}
      />
      {hoveredDebris && <DebrisTooltip hoveredDebris={hoveredDebris} />}
    </div>
  );
}
