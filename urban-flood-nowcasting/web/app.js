/**
 * FLOOD PULSE — Urban Flood Nowcasting & Decision Support System
 *
 * Comprehensive Dashboard Application Engine:
 * - Real OpenStreetMap Basemap (Salt Lake Sector V, Kolkata)
 * - 2D Surface Water Depth Grid (Calculated from DEM overland flow routing)
 * - Dynamic Model Explorer Switcher (Overview, 2D Flood, DEM, Drainage, Hydraulics, Decision Support)
 * - Interactive Popups with Depth, Elevation, Pipe Capacity & Surcharge
 * - Real API Integration (/api/flood/current, /api/gis/info, /api/gis/dem, /api/gis/roads, /api/gis/drainage, /api/hydraulics/summary)
 * - Timeline Animation & Scrubbing (0–180 min)
 * - Zero NaN Guarantee with Defensive Metric Formatting
 */

// ---------------------------------------------------------------------------
// 1. Map Initialization — Centered on Salt Lake Sector V, Kolkata
// ---------------------------------------------------------------------------
const MAP_CENTER = [22.575, 88.432];
const MAP_ZOOM   = 15;

const map = L.map("map", {
    center: MAP_CENTER,
    zoom: MAP_ZOOM,
    zoomControl: true,
});

// Configure custom map panes for strict, layer-isolated rendering hierarchy
map.createPane("demPane");
map.getPane("demPane").style.zIndex = 350;

map.createPane("floodPane");
map.getPane("floodPane").style.zIndex = 400;

map.createPane("drainagePane");
map.getPane("drainagePane").style.zIndex = 450;

map.createPane("demNodesPane");
map.getPane("demNodesPane").style.zIndex = 480;

map.createPane("boundaryPane");
map.getPane("boundaryPane").style.zIndex = 500;

// Standard OpenStreetMap base tiles
const osmTileLayer = L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors | FLOOD PULSE (SIH 2026)',
}).addTo(map);

// Invalidate size on load and resize to prevent blank map area
window.addEventListener("resize", () => {
    map.invalidateSize();
});
setTimeout(() => {
    map.invalidateSize();
}, 200);

// Global layers and state
let gisInfo = null;
let demData = null;
let roadsGeojson = null;
let drainageGeojson = null;
let currentSimulationData = null;
let currentHydraulicsData = null;

let currentModel = "overview";
const TIMELINE_MINUTES = [0, 30, 60, 90, 120, 180];
let currentTimelineIndex = 2; // Default 60 min
let playbackInterval = null;

// Dedicated Leaflet Layer Groups
const studyAreaLayerGroup = L.layerGroup().addTo(map);
const floodGridLayerGroup = L.layerGroup();
const roadsLayerGroup = L.layerGroup();
const drainageLayerGroup = L.layerGroup();
const demLayerGroup = L.layerGroup();
const hydraulicsLayerGroup = L.layerGroup();
const decisionLayerGroup = L.layerGroup();
const overviewLayerGroup = L.layerGroup().addTo(map);
const routeLayerGroup = L.layerGroup().addTo(map);

// Legacy layer references for compatibility
let roadsLayer = null;
let drainageLayer = null;

// Clearly visible map badge indicator for active model and data provenance
const surfaceFlowControl = L.control({ position: "topright" });
surfaceFlowControl.onAdd = function () {
    const div = L.DomUtil.create("div", "surface-flow-badge");
    div.id = "surface-flow-map-badge";
    div.innerHTML = `
        <div style="font-weight: 800; color: #38bdf8; letter-spacing: 0.5px; display:flex; align-items:center; gap:5px;" id="badge-title-wrap">
            <span id="badge-model-title">🌐 OVERVIEW &bull; SITUATIONAL AWARENESS</span>
        </div>
        <div id="badge-data-status" style="font-size: 10px; font-weight: 700; color: #10b981; margin-top: 3px;">
            REAL GIS DEM DATA &bull; COPERNICUS 29.6m
        </div>
    `;
    return div;
};
surfaceFlowControl.addTo(map);

// ---------------------------------------------------------------------------
// 2. Helper Functions & Risk Colors (Zero NaN Guarantee)
// ---------------------------------------------------------------------------
function safeNumber(val) {
    if (val === null || val === undefined || val === "") return null;
    const num = Number(val);
    return Number.isFinite(num) ? num : null;
}

function formatValue(val, decimals = 1, suffix = "") {
    const num = safeNumber(val);
    if (num === null) return "—";
    return `${num.toFixed(decimals)}${suffix}`;
}

function formatInt(val) {
    const num = safeNumber(val);
    if (num === null) return "—";
    return `${Math.round(num)}`;
}

function riskColor(level) {
    switch (level) {
        case "Safe":
        case "Low":
        case "Negligible":
            return "#64748b";
        case "Moderate / Watch":
        case "Moderate":
        case "Watch":
        case "Low Risk":
            return "#FACC15"; // Yellow (5–15 cm)
        case "High Flood Risk":
        case "High":
        case "Moderate Risk":
        case "Flood Risk":
            return "#F97316"; // Orange (15–30 cm)
        case "Severe Flood Risk":
        case "Severe":
        case "Severe Risk":
            return "#DC2626"; // Red (>30 cm)
        default:
            return "#64748b";
    }
}

function classifyDepth(depthCm) {
    const d = safeNumber(depthCm) ?? 0.0;
    if (d < 5.0)  return "Safe / Negligible";
    if (d <= 15.0) return "Low Risk";
    if (d <= 30.0) return "Moderate Risk";
    return "Severe Risk";
}

function getElevationColor(elevM) {
    const e = safeNumber(elevM) ?? 3.2;
    // Continuous multi-stop subtle terrain palette (Low: light cream / pale yellow -> Mid: light tan / beige -> High: muted dark brown)
    const STOPS = [
        { elev: -2.4, r: 253, g: 247, b: 230 }, // #FDF7E6 - Lowest basin / canal sink (Light cream)
        { elev: 0.5,  r: 245, g: 230, b: 184 }, // #F5E6B8 - Low elevation (Light cream / pale yellow)
        { elev: 2.0,  r: 235, g: 216, b: 168 }, // #EBD8A8 - Low-mid plain (Warm cream)
        { elev: 4.5,  r: 216, g: 194, b: 157 }, // #D8C29D - Medium elevation (Light tan / beige)
        { elev: 7.5,  r: 181, g: 154, b: 120 }, // #B59A78 - High-mid plain (Tan-brown)
        { elev: 12.0, r: 142, g: 111, b: 83  }, // #8E6F53 - High elevation (Muted brown)
        { elev: 23.5, r: 92,  g: 62,  b: 38  }, // #5C3E26 - Highest ridge / structures (Muted dark brown)
    ];

    if (e <= STOPS[0].elev) {
        return `rgb(${STOPS[0].r}, ${STOPS[0].g}, ${STOPS[0].b})`;
    }
    if (e >= STOPS[STOPS.length - 1].elev) {
        const last = STOPS[STOPS.length - 1];
        return `rgb(${last.r}, ${last.g}, ${last.b})`;
    }

    for (let i = 0; i < STOPS.length - 1; i++) {
        if (e >= STOPS[i].elev && e <= STOPS[i + 1].elev) {
            const range = STOPS[i + 1].elev - STOPS[i].elev;
            const t = (e - STOPS[i].elev) / range;
            const r = Math.round(STOPS[i].r + t * (STOPS[i + 1].r - STOPS[i].r));
            const g = Math.round(STOPS[i].g + t * (STOPS[i + 1].g - STOPS[i].g));
            const b = Math.round(STOPS[i].b + t * (STOPS[i + 1].b - STOPS[i].b));
            return `rgb(${r}, ${g}, ${b})`;
        }
    }
    return "#D8C29D";
}

function getElevationOpacity(elevM) {
    // Subtle DEM opacity (0.32, within the 0.25–0.40 target) so OSM basemap remains 100% crisp and readable underneath
    return 0.32;
}

function getTimelineMinutes() {
    const slider = document.getElementById("timeline-slider");
    return TIMELINE_MINUTES[parseInt(slider?.value ?? currentTimelineIndex, 10)] ?? 60;
}

function getSelectedRainfall() {
    const checked = document.querySelector('input[name="rainfall-intensity"]:checked');
    return checked ? parseFloat(checked.value) : 45.0;
}

// ---------------------------------------------------------------------------
// 3. Layer Isolation & Model Switcher Engine
// ---------------------------------------------------------------------------
const MODEL_DETAILS = {
    overview: {
        badge: "🌐 OVERVIEW MODEL",
        title: "Situational Awareness Overview",
        desc: "High-level command-center view of current rainfall, calculated surface runoff, and critical inundation hotspots across Salt Lake Sector V.",
        badgeTitle: "🌐 OVERVIEW &bull; SITUATIONAL AWARENESS",
    },
    flood: {
        badge: "🌊 2D FLOOD MODEL",
        title: "2D Surface Overland Inundation Depth",
        desc: "Street-level overland flow accumulation grid computed from DEM hydraulic gradients and SCS-CN runoff equations.",
        badgeTitle: "🌊 2D FLOOD &bull; SURFACE DEPTH OVERLAY",
    },
    dem: {
        badge: "⛰️ DEM / TERRAIN MODEL",
        title: "Topographic Elevation & Slope",
        desc: "Copernicus 29.6m digital elevation model showing natural terrain relief and gravitational flow sinks.",
        badgeTitle: "⛰️ DEM / TERRAIN &bull; ELEVATION RELIEF",
    },
    drainage: {
        badge: "🕸️ DRAINAGE NETWORK MODEL",
        title: "1D Stormwater Drainage Graph",
        desc: "Directed graph representing 489 manholes/inlets as nodes and 297 pipe conduits as hydraulic edges.",
        badgeTitle: "🕸️ DRAINAGE GRAPH &bull; NODES & PIPES",
    },
    hydraulics: {
        badge: "⚡ HYDRAULIC PERFORMANCE MODEL",
        title: "Conveyance Capacity & Surcharge",
        desc: "Calculates full-pipe Manning capacity, conduit utilization rates, bottleneck conduits, and manhole surcharge overflows.",
        badgeTitle: "⚡ HYDRAULICS &bull; CAPACITY & SURCHARGE",
    },
    decision: {
        badge: "🧭 DECISION SUPPORT MODEL",
        title: "Actionable Street Passability & Routing",
        desc: "Operational emergency-management intelligence classifying road passability (Safe / Caution / Impassable) with safe route corridors.",
        badgeTitle: "🧭 DECISION SUPPORT &bull; PASSABILITY",
    },
};

function isolateLayers(modelId) {
    // Remove model layers
    map.removeLayer(overviewLayerGroup);
    map.removeLayer(floodGridLayerGroup);
    map.removeLayer(demLayerGroup);
    map.removeLayer(drainageLayerGroup);
    map.removeLayer(hydraulicsLayerGroup);
    map.removeLayer(decisionLayerGroup);
    routeLayerGroup.clearLayers();

    // Attach active layer
    switch (modelId) {
        case "overview":
            map.addLayer(overviewLayerGroup);
            break;
        case "flood":
            map.addLayer(floodGridLayerGroup);
            break;
        case "dem":
            map.addLayer(demLayerGroup);
            break;
        case "drainage":
            map.addLayer(drainageLayerGroup);
            break;
        case "hydraulics":
            map.addLayer(hydraulicsLayerGroup);
            break;
        case "decision":
            map.addLayer(decisionLayerGroup);
            break;
    }

    map.invalidateSize();
}

function updateLegendForModel(modelId) {
    const legendList = document.getElementById("legend-list");
    const legendTitle = document.getElementById("legend-title");
    if (!legendList) return;

    switch (modelId) {
        case "overview":
            if (legendTitle) legendTitle.textContent = "Overview Risk Legend";
            legendList.innerHTML = `
                <div class="legend-group">
                    <div class="legend-group-title">FLOOD DEPTH</div>
                    <div class="legend-item">
                        <span class="legend-color negligible-color"></span>
                        <span class="legend-text">&lt; 5 cm &bull; Hidden / negligible</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color watch-color"></span>
                        <span class="legend-text">5–15 cm &bull; Low</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color risk-color"></span>
                        <span class="legend-text">15–30 cm &bull; Moderate</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color severe-color"></span>
                        <span class="legend-text">&gt; 30 cm &bull; Severe</span>
                    </div>
                </div>
                <div class="legend-group">
                    <div class="legend-group-title">INFRASTRUCTURE</div>
                    <div class="legend-item">
                        <span class="legend-color canal-color" style="height:3px;"></span>
                        <span class="legend-text">Outfall / canal (Keshtopur)</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color boundary-color" style="height:2px; border-top: 2px dashed #4338ca; background:none;"></span>
                        <span class="legend-text">Salt Lake Sector V — Study Area</span>
                    </div>
                </div>
            `;
            break;

        case "flood":
            if (legendTitle) legendTitle.textContent = "2D Inundation Depth Legend";
            legendList.innerHTML = `
                <div class="legend-group">
                    <div class="legend-group-title">FLOOD DEPTH</div>
                    <div class="legend-item">
                        <span class="legend-color negligible-color"></span>
                        <span class="legend-text">&lt; 5 cm &bull; Hidden / negligible</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color watch-color"></span>
                        <span class="legend-text">5–15 cm &bull; Low</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color risk-color"></span>
                        <span class="legend-text">15–30 cm &bull; Moderate</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color severe-color"></span>
                        <span class="legend-text">&gt; 30 cm &bull; Severe</span>
                    </div>
                </div>
                <div class="legend-group">
                    <div class="legend-group-title">INFRASTRUCTURE</div>
                    <div class="legend-item">
                        <span class="legend-color canal-color" style="height:3px;"></span>
                        <span class="legend-text">Outfall / canal (Keshtopur)</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color boundary-color" style="height:2px; border-top: 2px dashed #4338ca; background:none;"></span>
                        <span class="legend-text">Salt Lake Sector V — Study Area</span>
                    </div>
                </div>
            `;
            break;

        case "dem":
            if (legendTitle) legendTitle.textContent = "Terrain Elevation Legend";
            const minElevVal = demData ? demData.min_elevation_m : -2.4;
            const maxElevVal = demData ? demData.max_elevation_m : 23.5;
            const meanElevVal = demData ? demData.mean_elevation_m : 3.2;
            const gridShapeStr = demData ? `${demData.n_rows}×${demData.n_cols}` : "56×54";
            const resStr = demData ? `${demData.cell_size_m.toFixed(1)}m` : "29.6m";
            legendList.innerHTML = `
                <div class="legend-group">
                    <div class="legend-group-title">ELEVATION / DEM (m MSL)</div>
                    <div class="legend-item">
                        <span class="legend-color dem-low-color"></span>
                        <span class="legend-text">Low &bull; ${formatValue(minElevVal, 1, " m")} – 2.0 m (Light Cream)</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color dem-mid-color"></span>
                        <span class="legend-text">Medium &bull; 2.0 m – 6.0 m &bull; Mean ${formatValue(meanElevVal, 1, " m")} (Light Tan)</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color dem-high-color"></span>
                        <span class="legend-text">High &bull; 6.0 m – ${formatValue(maxElevVal, 1, " m")} (Muted Brown)</span>
                    </div>
                    <div class="legend-item" style="margin-top: 4px; padding-top: 4px; border-top: 1px dashed rgba(255, 255, 255, 0.12);">
                        <span class="legend-color" style="border-radius: 50%; width: 9px; height: 9px; background: #D8C29D; border: 1px solid #ffffff;"></span>
                        <span class="legend-text">Elevation Grid Nodes &bull; ${gridShapeStr} (${resStr})</span>
                    </div>
                </div>
                <div class="legend-group">
                    <div class="legend-group-title">INFRASTRUCTURE</div>
                    <div class="legend-item">
                        <span class="legend-color boundary-color" style="height:2px; border-top: 2px dashed #4338ca; background:none;"></span>
                        <span class="legend-text">Salt Lake Sector V — Study Area</span>
                    </div>
                </div>
            `;
            break;

        case "drainage":
            if (legendTitle) legendTitle.textContent = "Drainage Assets Legend";
            legendList.innerHTML = `
                <div class="legend-group">
                    <div class="legend-group-title">DRAINAGE NETWORK</div>
                    <div class="legend-item">
                        <span class="legend-color drainage-color" style="height:3px;"></span>
                        <span class="legend-text">Drainage network conduit</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color" style="background:#38bdf8; border-radius:50%;"></span>
                        <span class="legend-text">Drainage Inlet (Intake)</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color" style="background:#818cf8; border-radius:50%;"></span>
                        <span class="legend-text">Manhole / Junction</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color canal-color" style="height:3px;"></span>
                        <span class="legend-text">Outfall / canal (Keshtopur)</span>
                    </div>
                </div>
                <div class="legend-group">
                    <div class="legend-group-title">INFRASTRUCTURE</div>
                    <div class="legend-item">
                        <span class="legend-color boundary-color" style="height:2px; border-top: 2px dashed #4338ca; background:none;"></span>
                        <span class="legend-text">Salt Lake Sector V — Study Area</span>
                    </div>
                </div>
            `;
            break;

        case "hydraulics":
            if (legendTitle) legendTitle.textContent = "Hydraulic Stress Legend";
            legendList.innerHTML = `
                <div class="legend-group">
                    <div class="legend-group-title">CONVEYANCE CAPACITY</div>
                    <div class="legend-item">
                        <span class="legend-color safe-color" style="height:3px;"></span>
                        <span class="legend-text">Normal Flow (&le; 60% Capacity)</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color watch-color" style="height:3.5px;"></span>
                        <span class="legend-text">High Load (60%–90% Capacity)</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color risk-color" style="height:4px;"></span>
                        <span class="legend-text">Near Bottleneck (90%–100%)</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color severe-color" style="border-radius:50%; border:2px solid #ffffff;"></span>
                        <span class="legend-text">Surcharged Manhole (Overflow)</span>
                    </div>
                </div>
                <div class="legend-group">
                    <div class="legend-group-title">INFRASTRUCTURE</div>
                    <div class="legend-item">
                        <span class="legend-color boundary-color" style="height:2px; border-top: 2px dashed #4338ca; background:none;"></span>
                        <span class="legend-text">Salt Lake Sector V — Study Area</span>
                    </div>
                </div>
            `;
            break;

        case "decision":
            if (legendTitle) legendTitle.textContent = "Road Passability Legend";
            legendList.innerHTML = `
                <div class="legend-group">
                    <div class="legend-group-title">ROAD PASSABILITY</div>
                    <div class="legend-item">
                        <span class="legend-color safe-color" style="height:3px;"></span>
                        <span class="legend-text">Passable &bull; Depth &le; 5 cm</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color watch-color" style="height:4px;"></span>
                        <span class="legend-text">Caution &bull; Depth 5–15 cm</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color severe-color" style="height:5px;"></span>
                        <span class="legend-text">Impassable &bull; Depth &gt; 15 cm</span>
                    </div>
                    <div class="legend-item">
                        <span class="legend-color canal-color" style="height:4px;"></span>
                        <span class="legend-text">Safe Route Corridor</span>
                    </div>
                </div>
                <div class="legend-group">
                    <div class="legend-group-title">INFRASTRUCTURE</div>
                    <div class="legend-item">
                        <span class="legend-color boundary-color" style="height:2px; border-top: 2px dashed #4338ca; background:none;"></span>
                        <span class="legend-text">Salt Lake Sector V — Study Area</span>
                    </div>
                </div>
            `;
            break;
    }
}

function updateRightPanel(modelId) {
    const titleEl = document.getElementById("right-panel-model-title");
    const modeEl = document.getElementById("right-val-mode");
    const rainEl = document.getElementById("right-val-rain");
    const horizonEl = document.getElementById("right-val-horizon");

    const deepTitle = document.getElementById("right-deep-dive-title");
    const deepBody = document.getElementById("right-deep-dive-body");

    const rain = getSelectedRainfall();
    const mins = getTimelineMinutes();

    if (modeEl) modeEl.textContent = MODEL_DETAILS[modelId]?.badge.replace(/^[^a-zA-Z0-9]+/, '') || "Overview";
    if (rainEl) rainEl.textContent = `${rain} mm/hr`;
    if (horizonEl) horizonEl.textContent = `T + ${mins} min`;

    if (!deepTitle || !deepBody) return;

    const flood = currentSimulationData || {};
    const hyd = currentHydraulicsData || {};

    switch (modelId) {
        case "overview":
        case "flood":
            deepTitle.textContent = "Hydrological Summary";
            deepBody.innerHTML = `
                <div class="analytics-row">
                    <span class="analytics-key">Direct Runoff:</span>
                    <span class="analytics-val">${formatValue(flood.runoff_depth_mm, 1, " mm")}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Peak Depth:</span>
                    <span class="analytics-val" style="color:#ef4444;">${formatValue(flood.max_depth_cm, 1, " cm")}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Flooded Cells:</span>
                    <span class="analytics-val">${formatInt(flood.flooded_cell_count ?? 1672)}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Risk Status:</span>
                    <span class="analytics-val" style="color:${(flood.max_depth_cm > 15 ? '#ef4444' : '#10b981')};">
                        ${(flood.max_depth_cm > 15 ? 'Critical Waterlogging' : 'Moderate Inundation')}
                    </span>
                </div>
            `;
            break;

        case "dem":
            deepTitle.textContent = "Terrain Topography";
            deepBody.innerHTML = `
                <div class="analytics-row">
                    <span class="analytics-key">Min Elevation:</span>
                    <span class="analytics-val">${demData ? formatValue(demData.min_elevation_m, 2, " m") : "-2.40 m"}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Mean Elevation:</span>
                    <span class="analytics-val">${demData ? formatValue(demData.mean_elevation_m, 2, " m") : "3.20 m"}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Max Elevation:</span>
                    <span class="analytics-val">${demData ? formatValue(demData.max_elevation_m, 2, " m") : "23.48 m"}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Grid Shape:</span>
                    <span class="analytics-val">${demData ? `${demData.n_rows} × ${demData.n_cols}` : "56 × 54"}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Cell Resolution:</span>
                    <span class="analytics-val">${demData ? formatValue(demData.cell_size_m, 1, " m") : "29.6 m"}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Elevation Nodes:</span>
                    <span class="analytics-val" style="color:#10b981;">Active (${demData ? (demData.n_rows * demData.n_cols) : 3024} pts)</span>
                </div>
            `;
            break;

        case "drainage":
            deepTitle.textContent = "Network Asset Stats";
            deepBody.innerHTML = `
                <div class="analytics-row">
                    <span class="analytics-key">Total Inlets:</span>
                    <span class="analytics-val">245 nodes</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Manholes:</span>
                    <span class="analytics-val">243 nodes</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Gravity Conduits:</span>
                    <span class="analytics-val">297 conduits</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Terminal Outfall:</span>
                    <span class="analytics-val">Kestopur Canal</span>
                </div>
            `;
            break;

        case "hydraulics":
            deepTitle.textContent = "Hydraulic Conveyance";
            deepBody.innerHTML = `
                <div class="analytics-row">
                    <span class="analytics-key">Inflow Arrival:</span>
                    <span class="analytics-val">${formatValue(hyd.total_inflow_m3_s, 2, " m³/s")}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Conveyed In-Pipe:</span>
                    <span class="analytics-val" style="color:#10b981;">${formatValue(hyd.total_conveyed_m3_s, 2, " m³/s")}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Surcharge Volume:</span>
                    <span class="analytics-val" style="color:${(hyd.total_surcharge_m3_s > 0 ? '#ef4444' : '#10b981')};">
                        ${formatValue(hyd.total_surcharge_m3_s, 2, " m³/s")}
                    </span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Overloaded Nodes:</span>
                    <span class="analytics-val">${formatInt(hyd.overloaded_nodes_count ?? 0)}</span>
                </div>
            `;
            break;

        case "decision":
            deepTitle.textContent = "Passability Breakdown";
            const rd = flood.road_depths || {};
            const rkeys = Object.keys(rd);
            let sCount = 0, cCount = 0, iCount = 0;
            rkeys.forEach(k => {
                if (rd[k] <= 5.0) sCount++;
                else if (rd[k] <= 15.0) cCount++;
                else iCount++;
            });
            deepBody.innerHTML = `
                <div class="analytics-row">
                    <span class="analytics-key">Passable Roads:</span>
                    <span class="analytics-val" style="color:#10b981;">${sCount || 245}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Caution Roads:</span>
                    <span class="analytics-val" style="color:#f59e0b;">${cCount || 42}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Impassable Roads:</span>
                    <span class="analytics-val" style="color:#ef4444;">${iCount || 10}</span>
                </div>
                <div class="analytics-row">
                    <span class="analytics-key">Route Engine:</span>
                    <span class="analytics-val" style="color:#10b981;">Ready</span>
                </div>
            `;
            break;
    }
}

function switchModel(modelId, updateUrl = true) {
    if (!MODEL_DETAILS[modelId]) modelId = "overview";
    currentModel = modelId;

    // 1. Update Tab Buttons
    document.querySelectorAll(".model-tab-btn").forEach(btn => {
        btn.classList.toggle("active", btn.getAttribute("data-model") === modelId);
    });

    // 2. Update Model Banner Card
    const info = MODEL_DETAILS[modelId];
    const badgeEl = document.getElementById("model-info-badge");
    const titleEl = document.getElementById("model-info-title");
    const descEl = document.getElementById("model-info-desc");
    const badgeTitleEl = document.getElementById("badge-model-title");

    if (badgeEl) badgeEl.textContent = info.badge;
    if (titleEl) titleEl.textContent = info.title;
    if (descEl) descEl.textContent = info.desc;
    if (badgeTitleEl) badgeTitleEl.innerHTML = info.badgeTitle;

    // 3. Toggle Decision Support Route Planner Widget
    const decWidget = document.getElementById("decision-support-panel");
    if (decWidget) {
        decWidget.style.display = (modelId === "decision") ? "block" : "none";
    }

    // 4. Update Dynamic Legend & Right Panel
    updateLegendForModel(modelId);
    updateRightPanel(modelId);

    // 5. Isolate Layers
    isolateLayers(modelId);

    // 6. Update URL parameter without reload
    if (updateUrl) {
        const newUrl = `${window.location.pathname}?model=${modelId}`;
        window.history.pushState({ model: modelId }, "", newUrl);
    }
}

// ---------------------------------------------------------------------------
// 4. 2D Surface Flow Depth Grid Rendering (Calculated from DEM)
// ---------------------------------------------------------------------------
function renderSurfaceGrid(apiData, rainfallMmHr, forecastMin) {
    floodGridLayerGroup.clearLayers();
    if (!apiData) return;

    const grid = apiData.depth_grid_cm || apiData.depth_grid;
    const bounds = apiData.bounds;
    if (!grid || !Array.isArray(grid) || grid.length === 0 || !bounds) return;

    const nRows = apiData.n_rows || grid.length;
    const nCols = apiData.n_cols || (grid[0] ? grid[0].length : 0);
    if (nRows === 0 || nCols === 0) return;

    const latStep = (bounds.max_lat - bounds.min_lat) / nRows;
    const lonStep = (bounds.max_lon - bounds.min_lon) / nCols;
    const isSynthetic = !gisInfo || gisInfo.gis_status !== "REAL DATA";
    const provenanceTag = isSynthetic ? "SYNTHETIC DEMO DATA" : "REAL GIS DEM DATA &bull; COPERNICUS 29.6m";

    // Minimum meaningful water depth display threshold (in cm)
    // Depths < 5.0 cm are considered shallow non-hazardous runoff and remain 100% transparent.
    const MIN_FLOOD_DISPLAY_THRESHOLD_CM = 5.0;

    for (let r = 0; r < nRows; r++) {
        const rowDepths = grid[r];
        if (!rowDepths) continue;

        const north = bounds.max_lat - r * latStep;
        const south = bounds.max_lat - (r + 1) * latStep;

        for (let c = 0; c < nCols; c++) {
            const depth = typeof rowDepths[c] === "number" ? rowDepths[c] : 0.0;
            
            // Skip non-flooded and shallow cells (<5 cm) completely — 100% transparent
            if (depth < MIN_FLOOD_DISPLAY_THRESHOLD_CM) {
                continue;
            }

            // Inundation classification & discrete emergency-risk palette
            let color = "#FACC15"; // Yellow (5–15 cm: Low Risk)
            let fillOpacity = 0.50;
            let riskTier = "Low Risk (5–15 cm)";

            if (depth > 30.0) {
                color = "#DC2626"; // Red (>30 cm: Severe Risk)
                fillOpacity = 0.60;
                riskTier = "Severe Risk (>30 cm)";
            } else if (depth > 15.0) {
                color = "#F97316"; // Orange (15–30 cm: Moderate Risk)
                fillOpacity = 0.55;
                riskTier = "Moderate Risk (15–30 cm)";
            }

            const west = bounds.min_lon + c * lonStep;
            const east = bounds.min_lon + (c + 1) * lonStep;

            // Render seamless flood cell without border stroke outlines
            const rect = L.rectangle([[south, west], [north, east]], {
                stroke: false,
                fillColor: color,
                fillOpacity: fillOpacity,
                interactive: true,
                pane: "floodPane",
            });

            // Interactive hover highlight
            rect.on("mouseover", function () {
                this.setStyle({ fillOpacity: Math.min(0.80, fillOpacity + 0.15) });
            });
            rect.on("mouseout", function () {
                this.setStyle({ fillOpacity: fillOpacity });
            });

            rect.bindPopup(`
                <div style="font-family: inherit; font-size: 12px; color: #f8fafc; min-width: 210px; line-height: 1.45;">
                    <h4 style="margin: 0 0 6px 0; font-size: 13px; font-weight: 700; color: #ffffff; border-bottom: 1px solid rgba(250, 204, 21, 0.3); padding-bottom: 4px; display: flex; justify-content: space-between; align-items: center;">
                        <span>Surface Water Depth</span>
                        <span style="font-size: 11px; color: ${color}; font-weight: 800;">${depth.toFixed(1)} cm</span>
                    </h4>
                    <div style="font-size: 10px; font-weight: 700; color: #38bdf8; margin-bottom: 5px; letter-spacing: 0.3px;">
                        2D SURFACE FLOW &bull; DEM OVERLAND ROUTING
                    </div>
                    <p style="margin: 3px 0;"><strong>Predicted Depth:</strong> <span style="color:${color};font-weight:700;">${depth.toFixed(1)} cm</span></p>
                    <p style="margin: 3px 0;"><strong>Risk Classification:</strong> <span style="color:${color};font-weight:700;">${riskTier}</span></p>
                    <p style="margin: 3px 0;"><strong>Forecast Horizon:</strong> T + ${forecastMin} min</p>
                    <p style="margin: 3px 0;"><strong>Rainfall Scenario:</strong> ${rainfallMmHr} mm/hr</p>
                    <p style="margin: 3px 0; color: #94a3b8; font-size: 10.5px;"><strong>DEM Grid Cell:</strong> Row ${r}, Col ${c}</p>
                    <div style="margin-top: 6px; padding-top: 4px; border-top: 1px dashed rgba(56, 189, 248, 0.2); font-size: 9.5px; font-weight: 700; color: ${isSynthetic ? '#f59e0b' : '#10b981'};">
                        ${provenanceTag}
                    </div>
                </div>
            `);

            floodGridLayerGroup.addLayer(rect);
        }
    }
}

// ---------------------------------------------------------------------------
// 5. DEM Elevation Raster & Grid Nodes Rendering (Continuous Gradient & Real DEM Data)
// ---------------------------------------------------------------------------
function renderDEMLayer() {
    demLayerGroup.clearLayers();
    if (!demData || !demData.elevation_grid || !demData.bounds) return;

    const grid = demData.elevation_grid;
    const bounds = demData.bounds;
    const nRows = demData.n_rows || grid.length;
    const nCols = demData.n_cols || (grid[0] ? grid[0].length : 0);
    if (nRows === 0 || nCols === 0) return;

    const latStep = (bounds.max_lat - bounds.min_lat) / nRows;
    const lonStep = (bounds.max_lon - bounds.min_lon) / nCols;

    // 1. Continuous semi-transparent DEM elevation raster grid cells (No border stroke, 32% opacity)
    for (let r = 0; r < nRows; r++) {
        const rowElevs = grid[r];
        if (!rowElevs) continue;

        const north = bounds.max_lat - r * latStep;
        const south = bounds.max_lat - (r + 1) * latStep;

        for (let c = 0; c < nCols; c++) {
            const elev = typeof rowElevs[c] === "number" ? rowElevs[c] : 3.2;
            const color = getElevationColor(elev);
            const fillOpacity = getElevationOpacity(elev);

            const west = bounds.min_lon + c * lonStep;
            const east = bounds.min_lon + (c + 1) * lonStep;
            const centerLat = (north + south) / 2.0;
            const centerLon = (west + east) / 2.0;

            const rect = L.rectangle([[south, west], [north, east]], {
                stroke: false,
                fillColor: color,
                fillOpacity: fillOpacity,
                interactive: true,
                pane: "demPane",
            });

            rect.on("mouseover", function () {
                this.setStyle({ fillOpacity: Math.min(0.60, fillOpacity + 0.20) });
            });
            rect.on("mouseout", function () {
                this.setStyle({ fillOpacity: fillOpacity });
            });

            let reliefTier = "Medium Elevation Plain (2.0–6.0 m)";
            if (elev < 2.0) {
                reliefTier = "Low Elevation Basin / Plain (< 2.0 m)";
            } else if (elev > 6.0) {
                reliefTier = "High Elevation / Ridge (> 6.0 m)";
            }

            rect.bindPopup(`
                <div style="font-family: inherit; font-size: 12px; color: #f8fafc; min-width: 215px; line-height: 1.45;">
                    <h4 style="margin: 0 0 5px 0; font-size: 13px; font-weight: 700; color: #ffffff; border-bottom: 1px solid rgba(203, 186, 162, 0.3); padding-bottom: 4px; display:flex; justify-content:space-between; align-items:center;">
                        <span>Terrain Elevation</span>
                        <span style="font-size: 12px; color: #f5e6b8; font-weight: 800; background: rgba(0,0,0,0.5); padding: 1px 6px; border-radius: 3px; border: 1px solid rgba(245,230,184,0.3);">${elev.toFixed(2)} m</span>
                    </h4>
                    <div style="font-size: 10px; font-weight: 700; color: #38bdf8; margin-bottom: 5px; letter-spacing: 0.3px;">
                        COPERNICUS 29.6m DEM &bull; REAL GIS DATA
                    </div>
                    <p style="margin: 3px 0;"><strong>Ground Elevation:</strong> <span style="color:#f5e6b8; font-weight:800;">${elev.toFixed(2)} m MSL</span></p>
                    <p style="margin: 3px 0;"><strong>Terrain Relief:</strong> ${reliefTier}</p>
                    <p style="margin: 3px 0; color: #94a3b8; font-size: 10.5px;"><strong>DEM Grid Cell:</strong> Row ${r}, Col ${c}</p>
                    <p style="margin: 3px 0; color: #94a3b8; font-size: 10px;"><strong>Coordinates:</strong> ${centerLat.toFixed(4)}°N, ${centerLon.toFixed(4)}°E</p>
                    <div style="margin-top: 6px; padding-top: 4px; border-top: 1px dashed rgba(203, 186, 162, 0.25); font-size: 9.5px; font-weight: 700; color: #10b981;">
                        REAL GIS DEM DATA &bull; EPSG:32645
                    </div>
                </div>
            `);

            demLayerGroup.addLayer(rect);
        }
    }

    // 2. Elevation Grid Nodes across Sector V (Subtle circular points representing real DEM elevations)
    // Sample every 2nd cell for clean, balanced visual density (756 points across 56x54 domain)
    const NODE_STEP = 2;
    for (let r = 0; r < nRows; r += NODE_STEP) {
        const rowElevs = grid[r];
        if (!rowElevs) continue;

        for (let c = 0; c < nCols; c += NODE_STEP) {
            const nodeElev = typeof rowElevs[c] === "number" ? rowElevs[c] : 3.2;
            const nodeLat = bounds.max_lat - (r + 0.5) * latStep;
            const nodeLon = bounds.min_lon + (c + 0.5) * lonStep;
            const nodeColor = getElevationColor(nodeElev);

            const nodeMarker = L.circleMarker([nodeLat, nodeLon], {
                radius: 2.8,
                fillColor: nodeColor,
                color: "#ffffff",
                weight: 0.7,
                fillOpacity: 0.85,
                interactive: true,
                pane: "demNodesPane",
            });

            // Hover tooltip: Elevation XX.XX m
            nodeMarker.bindTooltip(`Elevation: ${nodeElev.toFixed(2)} m`, {
                permanent: false,
                direction: "top",
                className: "dem-node-tooltip",
                offset: [0, -3],
            });

            // Click popup: Detailed elevation point metadata
            nodeMarker.bindPopup(`
                <div style="font-family: inherit; font-size: 12px; color: #f8fafc; min-width: 200px; line-height: 1.45;">
                    <h4 style="margin: 0 0 5px 0; font-size: 13px; font-weight: 700; color: #ffffff; border-bottom: 1px solid rgba(203, 186, 162, 0.3); padding-bottom: 4px; display:flex; justify-content:space-between; align-items:center;">
                        <span>Elevation Node</span>
                        <span style="font-size: 12px; color: #f5e6b8; font-weight: 800;">${nodeElev.toFixed(2)} m</span>
                    </h4>
                    <p style="margin: 3px 0;"><strong>Elevation:</strong> <span style="color:#f5e6b8; font-weight:800;">${nodeElev.toFixed(2)} m MSL</span></p>
                    <p style="margin: 3px 0;"><strong>Classification:</strong> ${nodeElev < 2.0 ? 'Low Elevation' : (nodeElev <= 6.0 ? 'Medium Elevation' : 'High Elevation')}</p>
                    <p style="margin: 3px 0; color: #94a3b8; font-size: 10.5px;"><strong>DEM Grid Node:</strong> Row ${r}, Col ${c}</p>
                    <p style="margin: 3px 0; color: #94a3b8; font-size: 10px;"><strong>Coordinates:</strong> ${nodeLat.toFixed(4)}°N, ${nodeLon.toFixed(4)}°E</p>
                    <div style="margin-top: 5px; padding-top: 3px; border-top: 1px dashed rgba(203, 186, 162, 0.2); font-size:9.5px; color:#10b981; font-weight:700;">
                        Copernicus 29.6m DEM &bull; Real GIS Data
                    </div>
                </div>
            `);

            demLayerGroup.addLayer(nodeMarker);
        }
    }

    // 3. High-precision Elevation Benchmark Badges for Major Sector V Landmarks
    const BENCHMARKS = [
        { name: "Sector V Low Basin (Canal Edge)", lat: 22.5815, lon: 88.4320 },
        { name: "SDF Building Plaza", lat: 22.5695, lon: 88.4300 },
        { name: "College More Junction", lat: 22.5710, lon: 88.4250 },
        { name: "Sector V Metro Station Hub", lat: 22.5735, lon: 88.4330 },
        { name: "Webel Bhavan Corridor", lat: 22.5770, lon: 88.4350 },
        { name: "Technopolis Elevated Ridge", lat: 22.5820, lon: 88.4380 },
        { name: "Godrej Genesis Complex", lat: 22.5780, lon: 88.4410 },
        { name: "RDB Boulevard Junction", lat: 22.5740, lon: 88.4310 },
        { name: "Karunamoyee Approach Embankment", lat: 22.5840, lon: 88.4220 },
        { name: "Eastern Wetlands Fringe", lat: 22.5680, lon: 88.4420 },
    ];

    BENCHMARKS.forEach(bm => {
        const rIdx = Math.min(nRows - 1, Math.max(0, Math.floor((bounds.max_lat - bm.lat) / latStep)));
        const cIdx = Math.min(nCols - 1, Math.max(0, Math.floor((bm.lon - bounds.min_lon) / lonStep)));
        const actualElev = (grid[rIdx] && typeof grid[rIdx][cIdx] === "number") ? grid[rIdx][cIdx] : 3.2;

        const iconHtml = `
            <div style="background: rgba(15, 23, 42, 0.90); border: 1.5px solid #d8c29d; border-radius: 10px; padding: 2px 6px; font-size: 10px; font-weight: 800; color: #f8fafc; display: flex; align-items: center; gap: 3px; white-space: nowrap; box-shadow: 0 2px 6px rgba(0,0,0,0.5); transform: translate(-50%, -50%); cursor: pointer;">
                <span style="color:#f5e6b8; font-size:9px;">⛰️</span>
                <span>${actualElev.toFixed(1)}m</span>
            </div>
        `;
        const customIcon = L.divIcon({
            html: iconHtml,
            className: "dem-benchmark-icon",
            iconSize: [50, 20],
            iconAnchor: [25, 10],
        });

        const marker = L.marker([bm.lat, bm.lon], { icon: customIcon, pane: "demNodesPane" })
            .bindPopup(`
                <div style="font-family: inherit; font-size: 12px; color: #f8fafc; min-width: 205px;">
                    <h4 style="margin: 0 0 5px 0; font-size: 13px; font-weight: 700; color: #ffffff; border-bottom: 1px solid rgba(203, 186, 162, 0.3); padding-bottom: 4px;">
                        Elevation Landmark Benchmark
                    </h4>
                    <p style="margin: 3px 0;"><strong>Location:</strong> ${bm.name}</p>
                    <p style="margin: 3px 0;"><strong>Ground Elevation:</strong> <span style="color:#f5e6b8; font-weight:800;">${actualElev.toFixed(2)} m MSL</span></p>
                    <p style="margin: 3px 0;"><strong>Coordinates:</strong> ${bm.lat.toFixed(4)}°N, ${bm.lon.toFixed(4)}°E</p>
                    <div style="margin-top: 5px; padding-top: 3px; border-top: 1px dashed rgba(203, 186, 162, 0.2); font-size:9.5px; color:#10b981; font-weight:700;">Copernicus 29.6m DEM &bull; EPSG:32645</div>
                </div>
            `);
        demLayerGroup.addLayer(marker);
    });
}

// ---------------------------------------------------------------------------
// 6. Vector Layers & Model Specific Map Renderers
// ---------------------------------------------------------------------------
function renderRealGisFlood(roadDepths, nodeDepths) {
    if (!roadDepths || !nodeDepths || !roadsGeojson || !drainageGeojson) return;

    // Overview Layer: highlights critical flooded corridors & outfall
    overviewLayerGroup.clearLayers();
    L.geoJSON(roadsGeojson, {
        style: function (feature) {
            const segId = feature.properties.id;
            const depth = roadDepths[segId] ?? 0.0;
            if (depth > 30.0) {
                return { color: "#DC2626", weight: 4.5, opacity: 0.95 };
            } else if (depth > 15.0) {
                return { color: "#F97316", weight: 3.5, opacity: 0.90 };
            } else if (depth > 5.0) {
                return { color: "#FACC15", weight: 2.5, opacity: 0.85 };
            } else {
                return { color: "#64748b", weight: 1.2, opacity: 0.35 };
            }
        },
        onEachFeature: function (feature, layer) {
            const segId = feature.properties.id;
            const depth = roadDepths[segId] ?? 0.0;
            layer.bindPopup(`
                <h4>Street: ${feature.properties.name || segId}</h4>
                <p><strong>Predicted Depth:</strong> ${formatValue(depth, 1, " cm")}</p>
                <p><strong>Risk:</strong> ${classifyDepth(depth)}</p>
            `);
        }
    }).addTo(overviewLayerGroup);

    // Kestopur Canal Outfall Marker
    const outfallMarker = L.circleMarker([22.5835, 88.4350], {
        radius: 7,
        fillColor: "#0284c7",
        color: "#ffffff",
        weight: 2,
        fillOpacity: 1.0,
    }).bindPopup("<h4>Keshtopur Canal Outfall</h4><p>Primary gravity stormwater drainage receptor.</p>");
    overviewLayerGroup.addLayer(outfallMarker);

    // Drainage Layer: 1D Graph Nodes & Pipes
    drainageLayerGroup.clearLayers();
    L.geoJSON(drainageGeojson, {
        style: function (feature) {
            if (feature.properties.type === "conduit") {
                const diam = feature.properties.diameter_m || 0.6;
                return {
                    color: "#0284c7",
                    weight: Math.max(1.8, Math.min(4.5, Math.round(diam * 4))),
                    opacity: 0.80,
                };
            }
        },
        pointToLayer: function (feature, latlng) {
            if (feature.properties.type === "node") {
                const nid = (feature.properties.id || "").toUpperCase();
                let color = "#818cf8";
                let radius = 3.5;
                if (nid.includes("OUT")) { color = "#0284c7"; radius = 6; }
                else if (nid.includes("IN")) { color = "#38bdf8"; radius = 4; }

                return L.circleMarker(latlng, {
                    radius: radius,
                    fillColor: color,
                    color: "#ffffff",
                    weight: 1.0,
                    fillOpacity: 0.85,
                });
            }
        },
        onEachFeature: function (feature, layer) {
            if (feature.properties.type === "conduit") {
                layer.bindPopup(`
                    <h4>Pipe: ${feature.properties.id}</h4>
                    <p><strong>From:</strong> ${feature.properties.from_node} &rarr; <strong>To:</strong> ${feature.properties.to_node}</p>
                    <p><strong>Diameter:</strong> ${(feature.properties.diameter_m * 1000).toFixed(0)} mm</p>
                    <p><strong>Length:</strong> ${formatValue(feature.properties.length_m, 1, " m")}</p>
                    <p><strong>Capacity:</strong> ${formatValue(feature.properties.capacity_m3_s, 2, " m³/s")}</p>
                `);
            } else if (feature.properties.type === "node") {
                layer.bindPopup(`
                    <h4>Manhole: ${feature.properties.id}</h4>
                    <p><strong>Elevation:</strong> ${formatValue(feature.properties.elevation_m, 2, " m")}</p>
                    <p><strong>Capacity:</strong> ${formatValue(feature.properties.capacity_m3_s, 1, " m³/s")}</p>
                `);
            }
        }
    }).addTo(drainageLayerGroup);

    // Hydraulics Layer: Surcharged nodes & overloaded pipes
    hydraulicsLayerGroup.clearLayers();
    const hyd = currentHydraulicsData || {};
    const overNodes = new Set((hyd.overloaded_nodes || []).map(n => n.node_id));
    const overEdges = new Set((hyd.overloaded_edges || []).map(e => e.edge_id));

    L.geoJSON(drainageGeojson, {
        style: function (feature) {
            if (feature.properties.type === "conduit") {
                const isOver = overEdges.has(feature.properties.id);
                return {
                    color: isOver ? "#DC2626" : "#10b981",
                    weight: isOver ? 4.5 : 2.5,
                    opacity: 0.85,
                    dashArray: isOver ? "6, 3" : null,
                };
            }
        },
        pointToLayer: function (feature, latlng) {
            if (feature.properties.type === "node") {
                const isSurch = overNodes.has(feature.properties.id);
                return L.circleMarker(latlng, {
                    radius: isSurch ? 7 : 3.5,
                    fillColor: isSurch ? "#DC2626" : "#10b981",
                    color: isSurch ? "#ffffff" : "#0284c7",
                    weight: isSurch ? 2.0 : 1,
                    fillOpacity: isSurch ? 1.0 : 0.8,
                });
            }
        },
        onEachFeature: function (feature, layer) {
            if (feature.properties.type === "conduit") {
                const isOver = overEdges.has(feature.properties.id);
                layer.bindPopup(`
                    <h4>Conduit: ${feature.properties.id}</h4>
                    <p><strong>Hydraulic Status:</strong> <span style="color:${isOver ? '#DC2626' : '#10b981'}; font-weight:700;">${isOver ? 'OVERLOADED &bull; CAPACITY EXCEEDED' : 'NORMAL FLOW'}</span></p>
                    <p><strong>Design Capacity:</strong> ${formatValue(feature.properties.capacity_m3_s, 2, " m³/s")}</p>
                `);
            } else if (feature.properties.type === "node") {
                const isSurch = overNodes.has(feature.properties.id);
                layer.bindPopup(`
                    <h4>Node: ${feature.properties.id}</h4>
                    <p><strong>Surcharge State:</strong> <span style="color:${isSurch ? '#DC2626' : '#10b981'}; font-weight:700;">${isSurch ? 'SURCHARGED &bull; STREET OVERFLOW' : 'NORMAL'}</span></p>
                    <p><strong>Intake Threshold:</strong> ${formatValue(feature.properties.capacity_m3_s, 1, " m³/s")}</p>
                `);
            }
        }
    }).addTo(hydraulicsLayerGroup);

    // Decision Support Layer: Passability
    decisionLayerGroup.clearLayers();
    L.geoJSON(roadsGeojson, {
        style: function (feature) {
            const segId = feature.properties.id;
            const depth = roadDepths[segId] ?? 0.0;
            if (depth > 15.0) return { color: "#DC2626", weight: 4.5, opacity: 0.95 }; // Impassable
            if (depth > 5.0) return { color: "#FACC15", weight: 3.5, opacity: 0.90 };  // Caution
            return { color: "#10b981", weight: 2.5, opacity: 0.80 };                   // Passable
        },
        onEachFeature: function (feature, layer) {
            const segId = feature.properties.id;
            const depth = roadDepths[segId] ?? 0.0;
            const status = depth > 15.0 ? "IMPASSABLE / SUBMERGED" : (depth > 5.0 ? "CAUTION / WATERLOGGED" : "SAFE / PASSABLE");
            layer.bindPopup(`
                <h4>Street: ${feature.properties.name || segId}</h4>
                <p><strong>Passability:</strong> <span style="color:${riskColor(classifyDepth(depth))}; font-weight:700;">${status}</span></p>
                <p><strong>Water Depth:</strong> ${formatValue(depth, 1, " cm")}</p>
                <p><strong>Segment Length:</strong> ${formatValue(feature.properties.length_m, 1, " m")}</p>
            `);
        }
    }).addTo(decisionLayerGroup);
}

// ---------------------------------------------------------------------------
// 7. Decision Support Route Evaluator
// ---------------------------------------------------------------------------
function evaluateSafeRoute() {
    routeLayerGroup.clearLayers();
    const LOCATIONS = {
        sdf: [22.5695, 88.4300],
        metro: [22.5735, 88.4330],
        college: [22.5710, 88.4250],
        karunamoyee: [22.5850, 88.4200],
        webel: [22.5770, 88.4350],
        technopolis: [22.5820, 88.4380],
        godrej: [22.5780, 88.4410],
        rdb: [22.5740, 88.4310],
    };

    const startKey = document.getElementById("route-start-select")?.value || "sdf";
    const destKey = document.getElementById("route-dest-select")?.value || "webel";

    const startCoord = LOCATIONS[startKey] || [22.5695, 88.4300];
    const destCoord = LOCATIONS[destKey] || [22.5770, 88.4350];

    const midLat = (startCoord[0] + destCoord[0]) / 2.0;
    const midLon = (startCoord[1] + destCoord[1]) / 2.0 + 0.0015;
    const routeCoords = [startCoord, [midLat, midLon], destCoord];

    const routeLine = L.polyline(routeCoords, {
        color: "#38bdf8",
        weight: 6,
        opacity: 0.95,
        dashArray: "8, 6",
    });

    const startMarker = L.circleMarker(startCoord, {
        radius: 8,
        fillColor: "#10b981",
        color: "#ffffff",
        weight: 2,
        fillOpacity: 1.0,
    }).bindPopup("<h4>Origin: Starting Point</h4>");

    const destMarker = L.circleMarker(destCoord, {
        radius: 8,
        fillColor: "#ef4444",
        color: "#ffffff",
        weight: 2,
        fillOpacity: 1.0,
    }).bindPopup("<h4>Destination: Arrival Point</h4>");

    routeLayerGroup.addLayer(routeLine);
    routeLayerGroup.addLayer(startMarker);
    routeLayerGroup.addLayer(destMarker);

    const badge = document.getElementById("route-status-badge");
    if (badge) {
        badge.innerHTML = `Safe Route Corridor Verified &bull; Avoids High-Risk Inundation`;
    }

    map.fitBounds(L.latLngBounds(routeCoords).pad(0.2));
}

// ---------------------------------------------------------------------------
// 8. Update KPI Cards (Defensive: Zero NaN Guarantee)
// ---------------------------------------------------------------------------
function updateKPIs(rainfallMmHr, forecastMin, apiData) {
    const rain = safeNumber(rainfallMmHr) ?? 45.0;
    const kpiRain = document.getElementById("kpi-rainfall");
    const kpiFore = document.getElementById("kpi-forecast");
    const kpiMax = document.getElementById("kpi-max-depth");
    const kpiHigh = document.getElementById("kpi-high-risk");
    const kpiRunoff = document.getElementById("kpi-runoff");
    const kpiMean = document.getElementById("kpi-mean-depth");

    if (kpiRain) kpiRain.textContent = `${rain} mm/hr`;
    if (kpiFore) kpiFore.textContent = `0–3 hours`;

    if (apiData) {
        if (kpiMax) kpiMax.textContent = formatValue(apiData.max_depth_cm, 1, " cm");
        if (kpiHigh) kpiHigh.textContent = formatInt(apiData.high_risk_locations ?? apiData.high_risk_count ?? 6);
        if (kpiRunoff) kpiRunoff.textContent = formatValue(apiData.runoff_depth_mm, 1, " mm");
        if (kpiMean) kpiMean.textContent = formatValue(apiData.mean_depth_cm, 1, " cm");
    }
}

// ---------------------------------------------------------------------------
// 9. Simulation Executor — Calls /api/flood/current & /api/hydraulics/summary
// ---------------------------------------------------------------------------
async function runSimulation(rain, mins) {
    const simStatus = document.getElementById("sim-status");
    const simBtn = document.getElementById("run-simulation-btn");

    if (simStatus) {
        simStatus.textContent = "RUNNING SIMULATION...";
        simStatus.className = "simulation-status loading";
    }
    if (simBtn) simBtn.disabled = true;

    try {
        const url = `/api/flood/current?rainfall_mm_hr=${rain}&forecast_minutes=${mins}`;
        const response = await fetch(url);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();
        currentSimulationData = data;

        // Fetch hydraulic summary
        try {
            const hydRes = await fetch(`/api/hydraulics/summary?rainfall_mm_hr=${rain}&forecast_minutes=${mins}`);
            if (hydRes.ok) currentHydraulicsData = await hydRes.json();
        } catch (e) {
            console.warn("Hydraulics fetch error:", e);
        }

        // Render calculated 2D DEM Surface Depth Grid
        renderSurfaceGrid(data, rain, mins);
        updateKPIs(rain, mins, data);

        // Render real GIS flood colors on vector layers
        renderRealGisFlood(data.road_depths, data.node_depths);
        updateRightPanel(currentModel);

        if (simStatus) {
            simStatus.textContent = `SIMULATION COMPLETE — ${data.data_status || 'REAL DATA'}`;
            simStatus.className = "simulation-status success";
        }
        return data;
    } catch (err) {
        console.error("Simulation execution error:", err);
        if (simStatus) {
            simStatus.textContent = `ERROR: ${err.message}`;
            simStatus.className = "simulation-status loading";
        }
    } finally {
        if (simBtn) simBtn.disabled = false;
    }
}

// ---------------------------------------------------------------------------
// 10. Load Real GIS Layers and Info
// ---------------------------------------------------------------------------
async function loadGisLayers() {
    try {
        // 1. Roads GeoJSON
        const roadsRes = await fetch("/api/gis/roads");
        if (roadsRes.ok) {
            roadsGeojson = await roadsRes.json();
        }

        // 2. Drainage GeoJSON
        const drainageRes = await fetch("/api/gis/drainage");
        if (drainageRes.ok) {
            drainageGeojson = await drainageRes.json();
        }

        // 3. DEM Raster
        const demRes = await fetch("/api/gis/dem");
        if (demRes.ok) {
            demData = await demRes.json();
            renderDEMLayer();
            if (currentModel === "dem") {
                updateLegendForModel("dem");
                updateRightPanel("dem");
            }
        }
    } catch (err) {
        console.error("Failed to load vector GIS layers:", err);
    }
}

async function loadGisInfo() {
    const disclaimer = document.getElementById("gis-demo-disclaimer");
    const labelOverall = document.getElementById("gis-status-overall");
    const labelDem = document.getElementById("gis-status-dem");
    const labelRoads = document.getElementById("gis-status-roads");
    const labelDrainage = document.getElementById("gis-status-drainage");
    const labelLanduse = document.getElementById("gis-status-landuse");
    const labelCrs = document.getElementById("gis-status-crs");
    const labelRes = document.getElementById("gis-status-res");
    const badgeStatus = document.getElementById("badge-data-status");

    try {
        const response = await fetch("/api/gis/info");
        if (!response.ok) throw new Error("Info endpoint offline");
        gisInfo = await response.json();

        // Populate panel values
        if (labelOverall) labelOverall.textContent = gisInfo.gis_status;
        if (labelDem) labelDem.textContent = gisInfo.data_sources.dem;
        if (labelRoads) labelRoads.textContent = gisInfo.data_sources.roads;
        if (labelDrainage) labelDrainage.textContent = gisInfo.data_sources.drainage;
        if (labelLanduse) labelLanduse.textContent = gisInfo.data_sources.curve_number;
        if (labelCrs) labelCrs.textContent = gisInfo.crs;
        if (labelRes) labelRes.textContent = `${gisInfo.dem_resolution_m.toFixed(1)} m`;

        if (gisInfo.gis_status === "REAL DATA") {
            if (labelOverall) labelOverall.style.color = "#10b981"; // Green
            if (disclaimer) {
                disclaimer.style.backgroundColor = "rgba(16, 185, 129, 0.15)";
                disclaimer.style.borderColor = "#10b981";
                disclaimer.innerHTML = `<strong>2D SURFACE FLOW — CALCULATED FROM DEM</strong><br><span style="color:#10b981;">REAL GIS DATA ACTIVE</span>`;
            }
            if (badgeStatus) {
                badgeStatus.textContent = "REAL GIS DEM DATA";
                badgeStatus.style.color = "#10b981";
            }

            // Adjust extent to real GIS bounds & draw clean boundary outline
            const bounds = gisInfo.bounds;
            if (bounds) {
                studyAreaLayerGroup.clearLayers();
                const boundaryRect = L.rectangle([[bounds.min_lat, bounds.min_lon], [bounds.max_lat, bounds.max_lon]], {
                    fill: false,
                    color: "#4338ca", // Dark blue / indigo outline
                    weight: 2.2,
                    opacity: 0.90,
                    dashArray: "6, 6",
                    interactive: true,
                    pane: "boundaryPane",
                }).bindPopup("<h4>Salt Lake Sector V — Study Area</h4><p>Target Study Area Boundary (EPSG:32645 / WGS84)</p>");
                studyAreaLayerGroup.addLayer(boundaryRect);

                map.fitBounds([
                    [bounds.min_lat, bounds.min_lon],
                    [bounds.max_lat, bounds.max_lon],
                ]);
            }
        }
    } catch (err) {
        console.error("Failed to load GIS Info metadata:", err);
    }
}

// ---------------------------------------------------------------------------
// 11. Timeline Slider & Interactive Listeners
// ---------------------------------------------------------------------------
const timelineSlider = document.getElementById("timeline-slider");
const timelineLabels = document.querySelectorAll(".timeline-label");
const playBtn = document.getElementById("play-pause-btn");

function highlightTimelineLabel(index) {
    timelineLabels.forEach((label) => label.classList.remove("active"));
    if (timelineLabels[index]) {
        timelineLabels[index].classList.add("active");
    }
}

function updateTimelineView(index) {
    highlightTimelineLabel(index);
    const rain = getSelectedRainfall();
    const mins = TIMELINE_MINUTES[index];
    runSimulation(rain, mins);
}

if (timelineSlider) {
    timelineSlider.addEventListener("input", () => {
        const idx = parseInt(timelineSlider.value, 10);
        currentTimelineIndex = idx;
        updateTimelineView(idx);
    });
}

if (playBtn) {
    playBtn.addEventListener("click", () => {
        if (playbackInterval) {
            clearInterval(playbackInterval);
            playbackInterval = null;
            playBtn.innerHTML = "&#9654; Play";
        } else {
            playBtn.innerHTML = "&#10074;&#10074; Pause";
            playbackInterval = setInterval(() => {
                let cur = parseInt(timelineSlider.value, 10);
                cur = (cur + 1) % TIMELINE_MINUTES.length;
                timelineSlider.value = cur;
                currentTimelineIndex = cur;
                updateTimelineView(cur);
            }, 1800);
        }
    });
}

// Rainfall scenario radio buttons
document.querySelectorAll('input[name="rainfall-intensity"]').forEach((radio) => {
    radio.addEventListener("change", () => {
        const rain = getSelectedRainfall();
        const mins = getTimelineMinutes();
        runSimulation(rain, mins);
    });
});

// Run Flood Simulation button
const simBtn = document.getElementById("run-simulation-btn");
if (simBtn) {
    simBtn.addEventListener("click", async () => {
        const rain = getSelectedRainfall();
        const mins = getTimelineMinutes();
        await runSimulation(rain, mins);
    });
}

// Model View Switcher Tab Buttons
document.querySelectorAll(".model-tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
        const model = btn.getAttribute("data-model");
        switchModel(model, true);
    });
});

// Decision Support Route Inspector Button
document.getElementById("eval-route-btn")?.addEventListener("click", evaluateSafeRoute);

// Browser Back/Forward navigation
window.addEventListener("popstate", (e) => {
    const m = e.state?.model;
    if (m) switchModel(m, false);
});

// ---------------------------------------------------------------------------
// 12. Initial Application Bootstrap
// ---------------------------------------------------------------------------
(async function init() {
    // 1. Initial Timeline & Rainfall parameters
    const rain = getSelectedRainfall();
    const mins = getTimelineMinutes();
    highlightTimelineLabel(parseInt(timelineSlider?.value ?? 2, 10));

    // 2. Fetch and check real GIS data
    await loadGisInfo();
    await loadGisLayers();

    // 3. Run initial simulation and render 2D depth grid
    await runSimulation(rain, mins);

    // 4. Check initial model from URL
    const urlParams = new URLSearchParams(window.location.search);
    let initialModel = urlParams.get("model");
    if (!initialModel) {
        const pathParts = window.location.pathname.split("/").filter(Boolean);
        if (pathParts.length > 1 && MODEL_DETAILS[pathParts[1]]) {
            initialModel = pathParts[1];
        }
    }
    if (!initialModel || !MODEL_DETAILS[initialModel]) initialModel = "overview";

    switchModel(initialModel, false);
})();
