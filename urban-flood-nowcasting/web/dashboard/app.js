/**
 * FLOOD PULSE — Urban Flood Nowcasting & Decision Support System
 *
 * Dashboard Application Engine:
 * - Real OpenStreetMap Basemap (Salt Lake Sector V, Kolkata)
 * - Spatial Flood Depth & Risk Overlays
 * - Interactive Risk Location Popups
 * - Real API Integration via GET /api/flood/current
 * - Timeline Animation & Scrubbing
 * - Robust Defensive Number Formatting (Zero NaN Guarantee)
 */

// ---------------------------------------------------------------------------
// 1. Map Initialization — centered on Salt Lake Sector V, Kolkata
// ---------------------------------------------------------------------------
const MAP_CENTER = [22.575, 88.432];
const MAP_ZOOM   = 15;

const map = L.map("map", {
    center: MAP_CENTER,
    zoom: MAP_ZOOM,
    zoomControl: true,
});

// Standard OpenStreetMap base tiles
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors | FLOOD PULSE (SIH 2026)',
}).addTo(map);

// Global layers and GIS info state
let gisInfo = null;
let roadsLayer = null;
let drainageLayer = null;
let zoneLayerGroup = L.layerGroup().addTo(map);

// ---------------------------------------------------------------------------
// 2. Synthetic Flood-Risk Zone Definitions (Sector V) - Fallback ONLY
// ---------------------------------------------------------------------------
const SYNTHETIC_ZONES = [
    {
        id: 1,
        name: "CK Market Underpass",
        lat: 22.5780,
        lng: 88.4310,
        radius: 80,
        baseDepthCm: 18,
        riskLevel: "Watch",
    },
    {
        id: 2,
        name: "Karunamoyee Bus Stand & Concourse",
        lat: 22.5735,
        lng: 88.4285,
        radius: 100,
        baseDepthCm: 22,
        riskLevel: "Severe Flood Risk",
    },
    {
        id: 3,
        name: "Sector V Roundabout Junction",
        lat: 22.5720,
        lng: 88.4340,
        radius: 65,
        baseDepthCm: 8,
        riskLevel: "Watch",
    },
    {
        id: 4,
        name: "Webel Bhavan Junction",
        lat: 22.5770,
        lng: 88.4350,
        radius: 55,
        baseDepthCm: 4,
        riskLevel: "Safe",
    },
    {
        id: 5,
        name: "SDF Power Substation Area",
        lat: 22.5695,
        lng: 88.4300,
        radius: 70,
        baseDepthCm: 11,
        riskLevel: "Watch",
    },
    {
        id: 6,
        name: "EP Block Park Low Point",
        lat: 22.5755,
        lng: 88.4380,
        radius: 85,
        baseDepthCm: 16,
        riskLevel: "Flood Risk",
    },
    {
        id: 7,
        name: "Technopolis Crossing Underpass",
        lat: 22.5710,
        lng: 88.4270,
        radius: 90,
        baseDepthCm: 26,
        riskLevel: "Severe Flood Risk",
    },
    {
        id: 8,
        name: "Module Plaza Lane",
        lat: 22.5740,
        lng: 88.4360,
        radius: 50,
        baseDepthCm: 5,
        riskLevel: "Safe",
    },
    {
        id: 9,
        name: "Salt Lake Stadium Road Crossing",
        lat: 22.5685,
        lng: 88.4330,
        radius: 95,
        baseDepthCm: 15,
        riskLevel: "Flood Risk",
    },
    {
        id: 10,
        name: "Unitech Infospace Entry Gate",
        lat: 22.5760,
        lng: 88.4260,
        radius: 60,
        baseDepthCm: 9,
        riskLevel: "Watch",
    },
    {
        id: 11,
        name: "Kestopur Canal Bridge Outfall",
        lat: 22.5800,
        lng: 88.4320,
        radius: 110,
        baseDepthCm: 32,
        riskLevel: "Severe Flood Risk",
    },
];

// ---------------------------------------------------------------------------
// 3. Helper Functions & Risk Colors
// ---------------------------------------------------------------------------
function riskColor(level) {
    switch (level) {
        case "Safe":               return "#10b981";
        case "Watch":              return "#f59e0b";
        case "Flood Risk":         return "#f97316";
        case "Severe Flood Risk":  return "#ef4444";
        default:                   return "#64748b";
    }
}

function classifyDepth(depthCm) {
    if (depthCm <= 2.0)  return "Safe";
    if (depthCm <= 10.0) return "Watch";
    if (depthCm <= 25.0) return "Flood Risk";
    return "Severe Flood Risk";
}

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

// ---------------------------------------------------------------------------
// 4. Timeline Slider & Mapping
// ---------------------------------------------------------------------------
const TIMELINE_MINUTES = [0, 30, 60, 90, 120, 180];

function getTimelineMinutes() {
    const slider = document.getElementById("timeline-slider");
    return TIMELINE_MINUTES[parseInt(slider.value, 10)] ?? 60;
}

function getSelectedRainfall() {
    const checked = document.querySelector('input[name="rainfall-intensity"]:checked');
    return checked ? parseFloat(checked.value) : 45.0;
}

// ---------------------------------------------------------------------------
// 5. Zone & Map Rendering
// ---------------------------------------------------------------------------
function scaledDepth(zone, rainfallMmHr, forecastMin) {
    const rainfallFactor  = rainfallMmHr / 45.0;
    const timelineFactor  = Math.max(forecastMin / 60.0, 0.2);
    return Math.round(zone.baseDepthCm * rainfallFactor * timelineFactor * 10) / 10;
}

function renderZones(rainfallMmHr, forecastMin) {
    zoneLayerGroup.clearLayers();

    // Skip synthetic circles if Real GIS Mode is active
    if (gisInfo && gisInfo.gis_status === "REAL DATA") {
        return;
    }

    SYNTHETIC_ZONES.forEach((zone) => {
        const depth = scaledDepth(zone, rainfallMmHr, forecastMin);
        const level = classifyDepth(depth);
        const color = riskColor(level);

        const circle = L.circle([zone.lat, zone.lng], {
            radius: zone.radius,
            color: color,
            fillColor: color,
            fillOpacity: 0.38,
            weight: 2,
        });

        circle.bindPopup(
            `<h4>${zone.name}</h4>
             <p><strong>Risk Level:</strong> <span style="color:${color};font-weight:700;">${level}</span></p>
             <p><strong>Predicted Water Depth:</strong> ${depth} cm</p>
             <p><strong>Forecast Horizon:</strong> T + ${forecastMin} min</p>
             <p><strong>Rainfall Rate:</strong> ${rainfallMmHr} mm/hr</p>
             <p style="color:#fbbf24;font-size:10px;margin-top:6px;">
               DEMO / SYNTHETIC GIS DATA
             </p>`
        );

        zoneLayerGroup.addLayer(circle);
    });
}

/**
 * Colors the real street network and drainage network dynamically from simulated depths.
 */
function renderRealGisFlood(roadDepths, nodeDepths) {
    if (!roadDepths || !nodeDepths) return;

    // Color streets (roads) based on depth
    if (roadsLayer) {
        roadsLayer.eachLayer(function(layer) {
            const segId = layer.feature.properties.id;
            const depth = roadDepths[segId] !== undefined ? roadDepths[segId] : 0.0;
            const level = classifyDepth(depth);
            const color = riskColor(level);

            layer.setStyle({
                color: color,
                weight: depth > 10.0 ? 5 : 3,
                opacity: 0.9
            });

            layer.bindPopup(
                `<h4>Road Segment: ${layer.feature.properties.name}</h4>
                 <p><strong>osm_id:</strong> ${segId}</p>
                 <p><strong>Simulated Depth:</strong> <span style="font-weight:700;">${depth} cm</span></p>
                 <p><strong>Risk Classification:</strong> <span style="color:${color};font-weight:700;">${level}</span></p>
                 <p><strong>Length:</strong> ${layer.feature.properties.length_m.toFixed(1)} m</p>`
            );
        });
    }

    // Color drainage conduits and nodes (manholes)
    if (drainageLayer) {
        drainageLayer.eachLayer(function(layer) {
            const feat = layer.feature;
            if (feat.properties.type === "node") {
                const nodeId = feat.properties.id;
                const depth = nodeDepths[nodeId] !== undefined ? nodeDepths[nodeId] : 0.0;
                const level = classifyDepth(depth);
                const color = riskColor(level);

                layer.setStyle({
                    fillColor: color,
                    color: color === "#10b981" ? "#0284c7" : color,
                    radius: depth > 15.0 ? 7 : 4,
                    fillOpacity: 0.9
                });

                layer.bindPopup(
                    `<h4>Drainage Node: ${nodeId}</h4>
                     <p><strong>Simulated Surface Depth:</strong> <span style="font-weight:700;">${depth} cm</span></p>
                     <p><strong>Invert Elevation:</strong> ${feat.properties.elevation_m} m</p>
                     <p><strong>Intake Capacity:</strong> ${feat.properties.capacity_m3_s} m³/s</p>
                     <p><strong>Risk Classification:</strong> <span style="color:${color};font-weight:700;">${level}</span></p>`
                );
            } else if (feat.properties.type === "conduit") {
                // conduits use edge depths which we approximate by averaging connected nodes or default
                const fromNode = feat.properties.from_node;
                const toNode = feat.properties.to_node;
                const fromDepth = nodeDepths[fromNode] || 0.0;
                const toDepth = nodeDepths[toNode] || 0.0;
                const meanDepth = (fromDepth + toDepth) / 2.0;
                const level = classifyDepth(meanDepth);
                const color = riskColor(level);

                layer.setStyle({
                    color: color === "#10b981" ? "#0284c7" : color, // conduits highlight in blue if safe
                    weight: 3,
                    opacity: 0.8
                });
            }
        });
    }
}

// ---------------------------------------------------------------------------
// 6. Update KPI Cards (Defensive: Zero NaN Guarantee)
// ---------------------------------------------------------------------------
function updateKPIs(rainfallMmHr, forecastMin, apiData) {
    const rain = safeNumber(rainfallMmHr) ?? 45.0;
    document.getElementById("kpi-rainfall").textContent = `${rain} mm/hr`;
    document.getElementById("kpi-forecast").textContent = `0–3 hours`;

    if (apiData) {
        document.getElementById("kpi-max-depth").textContent = formatValue(apiData.max_depth_cm, 1, " cm");
        document.getElementById("kpi-high-risk").textContent = formatInt(apiData.high_risk_locations ?? apiData.high_risk_count ?? 0);
        document.getElementById("kpi-runoff").textContent = formatValue(apiData.runoff_depth_mm, 1, " mm");
        document.getElementById("kpi-mean-depth").textContent = formatValue(apiData.mean_depth_cm, 1, " cm");
    } else {
        // Local calculation fallback
        let maxDepth = 0;
        let highRisk = 0;
        SYNTHETIC_ZONES.forEach((z) => {
            const d = scaledDepth(z, rain, forecastMin);
            if (d > maxDepth) maxDepth = d;
            const lvl = classifyDepth(d);
            if (lvl === "Flood Risk" || lvl === "Severe Flood Risk") highRisk++;
        });
        document.getElementById("kpi-max-depth").textContent = formatValue(maxDepth, 1, " cm");
        document.getElementById("kpi-high-risk").textContent = formatInt(highRisk);
        document.getElementById("kpi-runoff").textContent = formatValue(rain * (forecastMin / 60.0) * 0.72, 1, " mm");
        document.getElementById("kpi-mean-depth").textContent = formatValue(maxDepth * 0.35, 1, " cm");
    }
}

// ---------------------------------------------------------------------------
// 7. Timeline slider & Play/Pause Interactivity
// ---------------------------------------------------------------------------
const timelineSlider = document.getElementById("timeline-slider");
const timelineLabels = document.querySelectorAll(".timeline-label");
const playBtn = document.getElementById("play-pause-btn");
let playbackInterval = null;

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
    renderZones(rain, mins);
    updateKPIs(rain, mins, null);
}

timelineSlider.addEventListener("input", () => {
    const idx = parseInt(timelineSlider.value, 10);
    updateTimelineView(idx);
});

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
                updateTimelineView(cur);
            }, 1300);
        }
    });
}

// ---------------------------------------------------------------------------
// 8. Rainfall scenario radio button interactivity
// ---------------------------------------------------------------------------
document.querySelectorAll('input[name="rainfall-intensity"]').forEach((radio) => {
    radio.addEventListener("change", () => {
        const rain = getSelectedRainfall();
        const mins = getTimelineMinutes();
        renderZones(rain, mins);
        updateKPIs(rain, mins, null);
    });
});

// ---------------------------------------------------------------------------
// 9. Run Flood Simulation — calls GET /api/flood/current
// ---------------------------------------------------------------------------
const simBtn    = document.getElementById("run-simulation-btn");
const simStatus = document.getElementById("sim-status");

simBtn.addEventListener("click", async () => {
    const rain = getSelectedRainfall();
    const mins = getTimelineMinutes();

    simStatus.textContent = "RUNNING SIMULATION...";
    simStatus.className = "simulation-status loading";
    simBtn.disabled = true;

    try {
        const url = `/api/flood/current?rainfall_mm_hr=${rain}&forecast_minutes=${mins}`;
        const response = await fetch(url);
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const data = await response.json();

        // Re-render zones and update KPIs from API response
        renderZones(rain, mins);
        updateKPIs(rain, mins, data);

        // Render real GIS flood colors if available
        if (gisInfo && gisInfo.gis_status === "REAL DATA") {
            renderRealGisFlood(data.road_depths, data.node_depths);
        }

        simStatus.textContent = `SIMULATION COMPLETE — ${data.data_status}`;
        simStatus.className = "simulation-status success";
    } catch (err) {
        simStatus.textContent = `ERROR: ${err.message}`;
        simStatus.className = "simulation-status loading";
    } finally {
        simBtn.disabled = false;
    }
});

// ---------------------------------------------------------------------------
// 10. Load Real GIS Layers and Info
// ---------------------------------------------------------------------------
async function loadGisLayers() {
    try {
        // Load roads GeoJSON
        const roadsRes = await fetch("/api/gis/roads");
        if (roadsRes.ok) {
            const roadsGeojson = await roadsRes.json();
            if (roadsLayer) map.removeLayer(roadsLayer);
            roadsLayer = L.geoJSON(roadsGeojson, {
                style: {
                    color: "#475569",
                    weight: 3,
                    opacity: 0.7
                }
            }).addTo(map);
        }

        // Load drainage GeoJSON (nodes and conduits)
        const drainageRes = await fetch("/api/gis/drainage");
        if (drainageRes.ok) {
            const drainageGeojson = await drainageRes.json();
            if (drainageLayer) map.removeLayer(drainageLayer);
            
            drainageLayer = L.geoJSON(drainageGeojson, {
                style: function(feature) {
                    if (feature.properties.type === "conduit") {
                        return {
                            color: "#0284c7",
                            weight: 2,
                            opacity: 0.6,
                            dashArray: "4, 4"
                        };
                    }
                },
                pointToLayer: function(feature, latlng) {
                    if (feature.properties.type === "node") {
                        return L.circleMarker(latlng, {
                            radius: 4,
                            fillColor: "#0284c7",
                            color: "#38bdf8",
                            weight: 1,
                            fillOpacity: 0.7
                        });
                    }
                },
                onEachFeature: function(feature, layer) {
                    if (feature.properties.type === "conduit") {
                        layer.bindPopup(
                            `<strong>Pipe: ${feature.properties.id}</strong><br>` +
                            `From Node: ${feature.properties.from_node}<br>` +
                            `To Node: ${feature.properties.to_node}<br>` +
                            `Diameter: ${(feature.properties.diameter_m * 1000).toFixed(0)} mm<br>` +
                            `Length: ${feature.properties.length_m.toFixed(1)} m<br>` +
                            `Conveyance Cap: ${feature.properties.capacity_m3_s.toFixed(2)} m³/s`
                        );
                    } else if (feature.properties.type === "node") {
                        layer.bindPopup(
                            `<strong>Manhole: ${feature.properties.id}</strong><br>` +
                            `Elevation: ${feature.properties.elevation_m} m<br>` +
                            `Intake Cap: ${feature.properties.capacity_m3_s} m³/s`
                        );
                    }
                }
            }).addTo(map);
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

    try {
        const response = await fetch("/api/gis/info");
        if (!response.ok) throw new Error("Info endpoint offline");
        gisInfo = await response.json();

        // Populate panel values
        labelOverall.textContent = gisInfo.gis_status;
        labelDem.textContent = gisInfo.data_sources.dem;
        labelRoads.textContent = gisInfo.data_sources.roads;
        labelDrainage.textContent = gisInfo.data_sources.drainage;
        labelLanduse.textContent = gisInfo.data_sources.curve_number;
        labelCrs.textContent = gisInfo.crs;
        labelRes.textContent = `${gisInfo.dem_resolution_m.toFixed(1)} m`;

        if (gisInfo.gis_status === "REAL DATA") {
            labelOverall.style.color = "#10b981"; // Green
            disclaimer.style.backgroundColor = "rgba(16, 185, 129, 0.15)";
            disclaimer.style.borderColor = "#10b981";
            disclaimer.innerHTML = `<strong>REAL GIS DATA ACTIVE</strong><br>Using Copernicus DEM &amp; OSM layers`;

            // Adjust extent to real GIS bounds
            const bounds = gisInfo.bounds;
            map.fitBounds([
                [bounds.min_lat, bounds.min_lon],
                [bounds.max_lat, bounds.max_lon]
            ]);

            // Load OSM and Drainage vectors
            await loadGisLayers();
        } else if (gisInfo.gis_status === "SYNTHETIC FALLBACK") {
            labelOverall.style.color = "#f97316"; // Orange
            disclaimer.style.backgroundColor = "rgba(249, 115, 22, 0.15)";
            disclaimer.style.borderColor = "#f97316";
            disclaimer.innerHTML = `<strong>SYNTHETIC FALLBACK ACTIVE</strong><br>Reason: ${gisInfo.gis_fallback_reason}`;
        } else {
            labelOverall.style.color = "#94a3b8"; // Gray
        }
    } catch (err) {
        console.error("Failed to load GIS Info metadata:", err);
        labelOverall.textContent = "SYNTHETIC DEV MODE";
        labelOverall.style.color = "#f59e0b"; // Yellow
    }
}

// ---------------------------------------------------------------------------
// 11. Initial Render
// ---------------------------------------------------------------------------
(async function init() {
    const rain = getSelectedRainfall();
    const mins = getTimelineMinutes();
    highlightTimelineLabel(parseInt(timelineSlider.value, 10));
    
    // Fetch and check real GIS data
    await loadGisInfo();

    renderZones(rain, mins);
    updateKPIs(rain, mins, null);
})();
