import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef } from "react";
import "./map.css";

export type MapStop = {
  id?: number | string;
  lat: number;
  lng: number;
  label: string;
  title?: string;
  category?: string;
};

export type RouteMapProps = {
  center: [number, number];
  zoom?: number;
  route?: [number, number][] | null;
  stops?: MapStop[];
  userLocation?: [number, number] | null;
  /** A point the user picked on the map (route starts here). */
  selectedPoint?: [number, number] | null;
  /** Fly the map to this point whenever it changes. */
  focus?: [number, number] | null;
  radiusMeters?: number | null;
  interactive?: boolean;
  onMapClick?: (lat: number, lng: number) => void;
  onStopClick?: (stop: MapStop) => void;
  className?: string;
  fitToContent?: boolean;
  showZoomControl?: boolean;
};

const DEFAULT_TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png";
const DEFAULT_ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';

function tileUrl(): string {
  return (import.meta.env.VITE_MAP_TILE_URL as string | undefined) || DEFAULT_TILE_URL;
}

function tileAttribution(): string {
  return (import.meta.env.VITE_MAP_TILE_ATTRIBUTION as string | undefined) || DEFAULT_ATTRIBUTION;
}

function stopIcon(index: number, label: string, category?: string) {
  return L.divIcon({
    className: "route-map__marker",
    html: `<span class="route-map__pin route-map__pin--${category || "sight"}${
      index === 0 ? " is-first" : ""
    }"><span class="route-map__pin-num">${label}</span></span>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });
}

export default function RouteMap({
  center,
  zoom = 14,
  route = null,
  stops = [],
  userLocation = null,
  selectedPoint = null,
  focus = null,
  radiusMeters = null,
  interactive = true,
  onMapClick,
  onStopClick,
  className = "",
  fitToContent = true,
  showZoomControl = true,
}: RouteMapProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<L.Map | null>(null);
  const casingRef = useRef<L.Polyline | null>(null);
  const routeRef = useRef<L.Polyline | null>(null);
  const stopsLayerRef = useRef<L.LayerGroup | null>(null);
  const radiusRef = useRef<L.Circle | null>(null);
  const userRef = useRef<L.Marker | null>(null);
  const selectedRef = useRef<L.Marker | null>(null);
  const clickRef = useRef(onMapClick);
  const stopClickRef = useRef(onStopClick);

  clickRef.current = onMapClick;
  stopClickRef.current = onStopClick;

  // --- create the map once -------------------------------------------------
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;
    const map = L.map(containerRef.current, {
      center,
      zoom,
      zoomControl: false,
      attributionControl: true,
      dragging: interactive,
      scrollWheelZoom: interactive,
      doubleClickZoom: interactive,
      boxZoom: interactive,
      keyboard: interactive,
      touchZoom: interactive,
      zoomSnap: 0.5,
    });
    mapRef.current = map;

    L.tileLayer(tileUrl(), {
      subdomains: ["a", "b", "c"],
      maxZoom: 19,
      detectRetina: false,
      attribution: tileAttribution(),
      className: "route-map__tiles",
    }).addTo(map);

    if (showZoomControl) {
      L.control.zoom({ position: "bottomright" }).addTo(map);
    }

    stopsLayerRef.current = L.layerGroup().addTo(map);
    map.on("click", (event: L.LeafletMouseEvent) => {
      clickRef.current?.(event.latlng.lat, event.latlng.lng);
    });

    const observer = new ResizeObserver(() => {
      // The map can be torn down while an observer callback is still queued
      // (drawer close, tab switch, React StrictMode re-mount).
      if (mapRef.current !== map || !containerRef.current?.isConnected) return;
      try {
        map.invalidateSize();
      } catch {
        /* the container is gone */
      }
    });
    observer.observe(containerRef.current);
    const initialResize = window.setTimeout(() => {
      if (mapRef.current !== map) return;
      try {
        map.invalidateSize();
      } catch {
        /* ignore */
      }
    }, 120);

    return () => {
      window.clearTimeout(initialResize);
      observer.disconnect();
      map.off();
      map.remove();
      mapRef.current = null;
      casingRef.current = null;
      routeRef.current = null;
      stopsLayerRef.current = null;
      radiusRef.current = null;
      userRef.current = null;
      selectedRef.current = null;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // --- interactive flag ----------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const toggle = (name: string, enabled: boolean) => {
      const handler = (map as unknown as Record<string, { enable?: () => void; disable?: () => void }>)[name];
      if (enabled) handler?.enable?.();
      else handler?.disable?.();
    };
    toggle("dragging", interactive);
    toggle("scrollWheelZoom", interactive);
    toggle("doubleClickZoom", interactive);
    toggle("boxZoom", interactive);
    toggle("keyboard", interactive);
    toggle("touchZoom", interactive);
  }, [interactive]);

  // --- centre / zoom -------------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const current = map.getCenter();
    const distance = Math.abs(current.lat - center[0]) + Math.abs(current.lng - center[1]);
    if (distance > 1e-6 || map.getZoom() !== zoom) {
      map.setView(center, zoom, { animate: true });
    }
    // centre changes are only imperative when the caller asks for a specific point
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [center[0], center[1], zoom]);

  // --- route line ----------------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (routeRef.current) {
      map.removeLayer(routeRef.current);
      routeRef.current = null;
    }
    if (casingRef.current) {
      map.removeLayer(casingRef.current);
      casingRef.current = null;
    }
    if (!route || route.length < 2) return;
    casingRef.current = L.polyline(route, {
      color: "#EFE7DA",
      weight: 11,
      opacity: 0.95,
      lineCap: "round",
      lineJoin: "round",
      interactive: false,
    }).addTo(map);
    routeRef.current = L.polyline(route, {
      color: "#C8543A",
      weight: 4,
      opacity: 0.95,
      lineCap: "round",
      lineJoin: "round",
      className: "route-map__line",
      interactive: false,
    }).addTo(map);
    if (fitToContent) {
      map.fitBounds(routeRef.current.getBounds(), { padding: [38, 38], maxZoom: 16 });
    }
  }, [route, fitToContent]);

  // --- stops ---------------------------------------------------------------
  useEffect(() => {
    const layer = stopsLayerRef.current;
    if (!layer) return;
    layer.clearLayers();
    stops.forEach((stop, index) => {
      const marker = L.marker([stop.lat, stop.lng], {
        icon: stopIcon(index, stop.label, stop.category),
        keyboard: false,
        title: stop.title,
      });
      if (stop.title) {
        marker.bindTooltip(stop.title, {
          direction: "top",
          offset: [0, -12],
          className: "route-map__tooltip",
        });
      }
      marker.on("click", (event) => {
        L.DomEvent.stopPropagation(event);
        stopClickRef.current?.(stop);
      });
      layer.addLayer(marker);
    });
    if (fitToContent && stops.length > 0 && (!route || route.length < 2)) {
      const map = mapRef.current;
      if (map) {
        const bounds = L.latLngBounds(stops.map((stop) => [stop.lat, stop.lng] as [number, number]));
        map.fitBounds(bounds, { padding: [48, 48], maxZoom: 16 });
      }
    }
  }, [stops, route, fitToContent]);

  // --- user location + radius ---------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (radiusRef.current) {
      map.removeLayer(radiusRef.current);
      radiusRef.current = null;
    }
    if (userRef.current) {
      map.removeLayer(userRef.current);
      userRef.current = null;
    }
    if (!userLocation) return;
    if (radiusMeters) {
      radiusRef.current = L.circle(userLocation, {
        radius: radiusMeters,
        color: "#B8924A",
        weight: 1,
        opacity: 0.9,
        dashArray: "4 7",
        fillColor: "#B8924A",
        fillOpacity: 0.05,
        interactive: false,
      }).addTo(map);
    }
    userRef.current = L.marker(userLocation, {
      icon: L.divIcon({
        className: "route-map__marker",
        html: '<span class="route-map__me"><span class="route-map__me-pulse"></span><span class="route-map__me-dot"></span></span>',
        iconSize: [22, 22],
        iconAnchor: [11, 11],
      }),
      keyboard: false,
      zIndexOffset: 500,
      interactive: false,
    }).addTo(map);
  }, [userLocation?.[0], userLocation?.[1], radiusMeters]); // eslint-disable-line react-hooks/exhaustive-deps

  // --- point picked on the map --------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (selectedRef.current) {
      map.removeLayer(selectedRef.current);
      selectedRef.current = null;
    }
    if (!selectedPoint) return;
    selectedRef.current = L.marker(selectedPoint, {
      icon: L.divIcon({
        className: "route-map__marker",
        html: '<span class="route-map__selected"><span class="route-map__selected-dot"></span></span>',
        iconSize: [30, 30],
        iconAnchor: [15, 15],
      }),
      keyboard: false,
      zIndexOffset: 400,
      interactive: false,
    }).addTo(map);
  }, [selectedPoint?.[0], selectedPoint?.[1]]); // eslint-disable-line react-hooks/exhaustive-deps

  // --- fly to a point ------------------------------------------------------
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !focus) return;
    map.flyTo(focus, Math.max(map.getZoom(), 16), { duration: 0.7 });
  }, [focus?.[0], focus?.[1]]); // eslint-disable-line react-hooks/exhaustive-deps

  return <div className={`route-map ${className}`.trim()} ref={containerRef} />;
}
