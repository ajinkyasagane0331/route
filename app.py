import os
import re
import json
import math
import streamlit as st
import streamlit.components.v1 as components
from typing import List, Optional

# Try to import your optimizer functions (adapt if names differ)
try:
    from optimizer import optimize_with_ors, optimize_offline
except Exception:
    optimize_with_ors = None
    optimize_offline = None

# Page config
st.set_page_config(page_title="Route Optimizer", layout="wide")
st.title("Route Optimizer")
st.write("")  # small spacer

# ---- Sidebar (simple) ----
with st.sidebar:
    st.header("Settings")
    mode = st.selectbox("Mode", ["offline", "ors"], index=0)
    start_index = st.number_input("Start index", min_value=0, value=0, step=1)
    show_geojson = st.checkbox("Show road geometry (ORS)", value=True)
    orsk = st.text_input("ORS API key (optional)", type="password")
    if not orsk or not orsk.strip():
        orsk = os.getenv("ORS_API_KEY") or ""
    st.markdown("---")
    st.caption("Paste coordinates (one per line):\n`lat,lng` or `lat lng` or `lat;lng`")

# default coords
default_coords = """19.0330, 73.0297
19.0473 73.0699
19.0222;73.0159
19.0659,73.0033
19.1089,73.0119"""
coords_text = st.text_area("", value=default_coords, height=220)

# ---------------- utilities ----------------
def parse_coords(text: str) -> Optional[List[List[float]]]:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if len(lines) < 2:
        st.error("Enter at least 2 coordinates.")
        return None

    out = []
    for line in lines:
        parts = re.split(r'[,;|\s]+', line.strip())
        parts = [p for p in parts if p]
        if len(parts) < 2:
            st.error(f"Invalid coordinate line: {line}")
            return None
        try:
            a = float(parts[0]); b = float(parts[1])
        except Exception:
            st.error(f"Could not parse numbers: {line}")
            return None

        # basic lat/lng swap heuristic
        lat, lng = a, b
        if not (-90 <= lat <= 90) and (-90 <= lng <= 90) and (-180 <= lat <= 180):
            lat, lng = b, a
        if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
            st.error(f"Coordinate out of range: {line} -> parsed {lat},{lng}")
            return None
        out.append([lat, lng])
    return out

def simplify_geojson(geojson: dict, max_points: int = 1200) -> dict:
    try:
        if not geojson or 'features' not in geojson:
            return geojson
        for feat in geojson['features']:
            geom = feat.get('geometry', {})
            typ = geom.get('type')
            coords = geom.get('coordinates')
            if not coords:
                continue
            if typ == 'LineString':
                n = len(coords)
                if n > max_points:
                    step = math.ceil(n / max_points)
                    feat['geometry']['coordinates'] = coords[::step]
            elif typ == 'MultiLineString':
                new = []
                for line in coords:
                    n = len(line)
                    if n > max_points:
                        step = math.ceil(n / max_points)
                        new.append(line[::step])
                    else:
                        new.append(line)
                feat['geometry']['coordinates'] = new
        return geojson
    except Exception:
        return geojson

# Leaflet HTML template (minimal, clean)
LEAFLET_HTML = """<!doctype html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"/>
<style>
  html,body,#map { height:100%; margin:0; padding:0; }
  .start { background:#16a34a;color:#fff;border-radius:50%;padding:6px;font-weight:700; }
  .end { background:#ef4444;color:#fff;border-radius:50%;padding:6px;font-weight:700; }
  .mid { background:#3b82f6;color:#fff;border-radius:50%;padding:4px;font-weight:700;font-size:12px; }
</style>
</head>
<body>
<div id="map" style="height:650px;"></div>
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<script>
const payload = __PAYLOAD__;
const map = L.map('map').setView(payload.center || [19.05,72.85], payload.zoom || 12);
L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',{maxZoom:19}).addTo(map);
const routeLayer = L.layerGroup().addTo(map), markerLayer = L.layerGroup().addTo(map);
const coords = payload.coords || [], route = payload.route || [], geojson = payload.geojson || null, showGeo = payload.showGeo || false;
for(let i=0;i<route.length;i++){
  const idx = route[i]; const p = coords[idx]; if(!p) continue;
  let html='';
  if(i===0) html='<div class="start">S</div>'; else if(i===route.length-1) html='<div class="end">E</div>'; else html='<div class="mid">'+i+'</div>';
  const icon = L.divIcon({html:html,className:'',iconSize:[30,30],iconAnchor:[15,15]});
  L.marker([p[0],p[1]],{icon:icon}).addTo(markerLayer).bindPopup((i===0?'Start':(i===route.length-1?'End':'Stop'))+' #'+i+'<br/>'+p[0].toFixed(6)+', '+p[1].toFixed(6));
}
if(showGeo && geojson){
  try{ L.geoJSON(geojson,{style:{color:'#007bff',weight:4,opacity:0.8}}).addTo(routeLayer); }catch(e){ console.error(e); }
} else {
  const ordered = route.map(i=>coords[i]).filter(Boolean);
  if(ordered.length){ L.polyline(ordered,{color:'red',weight:4}).addTo(routeLayer); map.fitBounds(L.latLngBounds(ordered).pad(0.12)); }
}
</script>
</body>
</html>
"""

# ---- layout: two columns for buttons, map renders below ----
col1, col2 = st.columns([1,1])

with col1:
    if st.button("Optimize Route"):
        coords = parse_coords(coords_text)
        if coords is None:
            st.stop()

        # check optimizer functions
        if mode == "ors" and optimize_with_ors is None:
            st.error("ORS optimizer not found in optimizer.py")
            st.stop()
        if mode == "offline" and optimize_offline is None:
            st.error("Offline optimizer not found in optimizer.py")
            st.stop()

        with st.spinner("Optimizing..."):
            try:
                if mode == "ors":
                    result = optimize_with_ors(coords, int(start_index))
                else:
                    result = optimize_offline(coords, int(start_index))
            except Exception as e:
                st.error("Optimizer error: " + str(e))
                st.exception(e)
                st.stop()

        # normalize and simplify geojson
        route_idx = result.get("route") if isinstance(result.get("route"), list) else result.get("ordered") or list(range(len(coords)))
        geojson = result.get("geojson") or result.get("geometry") or None
        if geojson:
            geojson = simplify_geojson(geojson, max_points=1200)

        payload = {
            "coords": coords,
            "route": route_idx,
            "geojson": geojson,
            "showGeo": bool(show_geojson),
            "center": [sum(c[0] for c in coords)/len(coords), sum(c[1] for c in coords)/len(coords)],
            "zoom": 12
        }

        # persist and render map
        st.session_state["last_map_html"] = LEAFLET_HTML.replace("__PAYLOAD__", json.dumps(payload))
        components.html(st.session_state["last_map_html"], height=700)

with col2:
    if st.button("Show last result on map"):
        if "last_map_html" in st.session_state:
            components.html(st.session_state["last_map_html"], height=700)
        else:
            st.info("Run 'Optimize Route' to generate a map.")

# footer / clean
st.markdown("---")
st.caption("Tip: for ORS mode add your ORS API key in the sidebar or set ORS_API_KEY in environment.")
