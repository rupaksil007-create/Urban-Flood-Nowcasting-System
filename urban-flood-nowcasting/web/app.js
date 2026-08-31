/**
 * FLOOD PULSE — Urban Flood Nowcasting & Decision Support System
 *
 * Dashboard Application Engine:
 * - Real OpenStreetMap Basemap (Salt Lake Sector V, Kolkata)
 * - 2D Surface Water Depth Grid (Calculated from DEM overland flow routing)
 * - Interactive Grid Cell Popups with depth, classification, and horizon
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
let floodGridLayerGroup = L.layerGroup().addTo(map);
let currentSimulationData = null;

// Clearly visible map badge indicator for 2D DEM Surface Flow
const surfaceFlowControl = L.control({ position: "topright" });
surfaceFlowControl.onAdd = function () {
    const div = L.DomUtil.create("div", "surface-flow-badge");
    div.id = "surface-flow-map-badge";
    div.innerHTML = `
        <div style="background: rgba(15, 23, 42, 0.92); color: #f8fafc; padding: 8px 12px; border-radius: 6px; font-size: 11px; border: 1px solid #38bdf8; box-shadow: 0 4px 12px rgba(0,0,0,0.4); line-height: 1.4;">
            <div style="font-weight: 800; color: #38bdf8; letter-spacing: 0.5px; display:flex; align-items:center; gap:5px;">
                <span>🌊 2D SURFACE FLOW — CALCULATED FROM DEM</span>
            </div>
            <div id="badge-data-status" style="font-size: 10px; font-weight: 600; color: #fbbf24; margin-top: 3px;">
                SYNTHETIC DEMO DATA — NOT REAL GIS DATA
            </div>
        </div>
    `;
    return div;
};
surfaceFlowControl.addTo(map);

// ---------------------------------------------------------------------------
// 2. Helper Functions & Risk Colors
// ---------------------------------------------------------------------------
function riskColor(level) {
    switch (level) {
        case "Safe":
            return "#10b981";
        case "Moderate / Watch":
        case "Watch":
            return "#f59e0b";
        case "High Flood Risk":
        case "Flood Risk":
            return "#f97316";
        case "Severe Flood Risk":
            return "#ef4444";
        default:
            return "#64748b";
    }
}

function classifyDepth(depthCm) {
    if (depthCm <= 5.0)  return "Safe";
    if (depthCm <= 15.0) return "Moderate / Watch";
    if (depthCm <= 30.0) return "High Flood Risk";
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
// 3. Timeline Slider & Mapping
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
// 4. 2D Surface Flow Depth Grid Rendering (Calculated from DEM)
// ---------------------------------------------------------------------------
function renderSurfaceGrid(apiData, rainfallMmHr, forecastMin) {
    floodGridLayerGroup.clearLayers();

    if (!apiData) return;

    const grid = apiData.depth_grid_cm || apiData.depth_grid;
    const bounds = apiData.bounds;

    if (!grid || !Array.isArray(grid) || grid.length === 0 || !bounds) {
        return;
    }

    const nRows = apiData.n_rows || grid.length;
    const nCols = apiData.n_cols || (grid[0] ? grid[0].length : 0);

    if (nRows === 0 || nCols === 0) return;

    const latStep = (bounds.max_lat - bounds.min_lat) / nRows;
    const lonStep = (bounds.max_lon - bounds.min_lon) / nCols;
    const isSynthetic = !gisInfo || gisInfo.gis_status !== "REAL DATA";
    const provenanceTag = isSynthetic
        ? "SYNTHETIC DEMO DATA — NOT REAL GIS DATA"
        : "REAL GIS DEM DATA";

    for (let r = 0; r < nRows; r++) {
        const rowDepths = grid[r];
        if (!rowDepths) continue;

        const north = bounds.max_lat - r * latStep;
        const south = bounds.max_lat - (r + 1) * latStep;

        for (let c = 0; c < nCols; c++) {
            const depth = typeof rowDepths[c] === "number" ? rowDepths[c] : 0.0;
            const level = classifyDepth(depth);
            const color = riskColor(level);

            const west = bounds.min_lon + c * lonStep;
            const east = bounds.min_lon + (c + 1) * lonStep;

            // Opacity scaling based on depth category
            let fillOpacity = 0.30;
            let weight = 0.3;
            if (depth > 30.0) {
                fillOpacity = 0.85;
                weight = 0.8;
            } else if (depth > 15.0) {
                fillOpacity = 0.70;
                weight = 0.6;
            } else if (depth > 5.0) {
                fillOpacity = 0.52;
                weight = 0.4;
            } else if (depth <= 0.0) {
                fillOpacity = 0.12;
            }

            const rect = L.rectangle([[south, west], [north, east]], {
                color: color,
                fillColor: color,
                fillOpacity: fillOpacity,
                weight: weight,
                opacity: 0.5,
            });

            rect.bindPopup(`
                <div style="font-family: inherit; font-size: 12px; color: #1e293b; min-width: 200px; line-height: 1.45;">
                    <h4 style="margin: 0 0 6px 0; font-size: 13px; font-weight: 700; color: #0f172a; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px;">
                        Surface Water Depth
                    </h4>
                    <div style="font-size: 10px; font-weight: 700; color: #0284c7; margin-bottom: 6px; letter-spacing: 0.3px;">
                        2D SURFACE FLOW — CALCULATED FROM DEM
                    </div>
                    <p style="margin: 3px 0;"><strong>Predicted Water Depth:</strong> ${depth.toFixed(1)} cm</p>
                    <p style="margin: 3px 0;"><strong>Risk Classification:</strong> <span style="color:${color};font-weight:700;">${level}</span></p>
                    <p style="margin: 3px 0;"><strong>Forecast Horizon:</strong> T + ${forecastMin} min</p>
                    <p style="margin: 3px 0; color: #64748b; font-size: 11px;"><strong>Grid Cell:</strong> Row ${r}, Col ${c}</p>
                    <div style="margin-top: 6px; padding-top: 4px; border-top: 1px dashed #cbd5e1; font-size: 10px; font-weight: 600; color: ${isSynthetic ? '#d97706' : '#059669'};">
                        ${provenanceTag}
                    </div>
                </div>
            `);

            floodGridLayerGroup.addLayer(rect);
        }
    }
}

/**
 * Colors the real street network and drainage network dynamically from simulated depths.
 */
function renderRealGisFlood(roadDepths, nodeDepths) {
    if (!roadDepths || !nodeDepths) return;

    // Color streets (roads) based on depth
    if (roadsLayer) {
        roadsLayer.eachLayer(function (layer) {
            const segId = layer.feature.properties.id;
            const depth = roadDepths[segId] !== undefined ? roadDepths[segId] : 0.0;
            const level = classifyDepth(depth);
            const color = riskColor(level);

            layer.setStyle({
                color: color,
                weight: depth > 10.0 ? 5 : 3,
                opacity: 0.9,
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
        drainageLayer.eachLayer(function (layer) {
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
                    fillOpacity: 0.9,
                });

                layer.bindPopup(
                    `<h4>Drainage Node: ${nodeId}</h4>
                     <p><strong>Simulated Surface Depth:</strong> <span style="font-weight:700;">${depth} cm</span></p>
                     <p><strong>Invert Elevation:</strong> ${feat.properties.elevation_m} m</p>
                     <p><strong>Intake Capacity:</strong> ${feat.properties.capacity_m3_s} m³/s</p>
                     <p><strong>Risk Classification:</strong> <span style="color:${color};font-weight:700;">${level}</span></p>`
                );
            } else if (feat.properties.type === "conduit") {
                const fromNode = feat.properties.from_node;
                const toNode = feat.properties.to_node;
                const fromDepth = nodeDepths[fromNode] || 0.0;
                const toDepth = nodeDepths[toNode] || 0.0;
                const meanDepth = (fromDepth + toDepth) / 2.0;
                const level = classifyDepth(meanDepth);
                const color = riskColor(level);

                layer.setStyle({
                    color: color === "#10b981" ? "#0284c7" : color,
                    weight: 3,
                    opacity: 0.8,
                });
            }
        });
    }
}

// ---------------------------------------------------------------------------
// 5. Update KPI Cards (Defensive: Zero NaN Guarantee)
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
    }
}

// ---------------------------------------------------------------------------
// 6. Simulation Executor — calls GET /api/flood/current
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

        // Render calculated 2D DEM Surface Depth Grid
        renderSurfaceGrid(data, rain, mins);
        updateKPIs(rain, mins, data);

        // Render real GIS flood colors on vector layers if active
        if (gisInfo && gisInfo.gis_status === "REAL DATA") {
            renderRealGisFlood(data.road_depths, data.node_depths);
        }

        if (simStatus) {
            simStatus.textContent = `SIMULATION COMPLETE — ${data.data_status}`;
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
    runSimulation(rain, mins);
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
            }, 1500);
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
        runSimulation(rain, mins);
    });
});

// ---------------------------------------------------------------------------
// 9. Run Flood Simulation button action
// ---------------------------------------------------------------------------
const simBtn = document.getElementById("run-simulation-btn");
if (simBtn) {
    simBtn.addEventListener("click", async () => {
        const rain = getSelectedRainfall();
        const mins = getTimelineMinutes();
        await runSimulation(rain, mins);
    });
}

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
                    opacity: 0.7,
                },
            }).addTo(map);
        }

        // Load drainage GeoJSON (nodes and conduits)
        const drainageRes = await fetch("/api/gis/drainage");
        if (drainageRes.ok) {
            const drainageGeojson = await drainageRes.json();
            if (drainageLayer) map.removeLayer(drainageLayer);

            drainageLayer = L.geoJSON(drainageGeojson, {
                style: function (feature) {
                    if (feature.properties.type === "conduit") {
                        return {
                            color: "#0284c7",
                            weight: 2,
                            opacity: 0.6,
                            dashArray: "4, 4",
                        };
                    }
                },
                pointToLayer: function (feature, latlng) {
                    if (feature.properties.type === "node") {
                        return L.circleMarker(latlng, {
                            radius: 4,
                            fillColor: "#0284c7",
                            color: "#38bdf8",
                            weight: 1,
                            fillOpacity: 0.7,
                        });
                    }
                },
                onEachFeature: function (feature, layer) {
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
                },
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

            // Adjust extent to real GIS bounds
            const bounds = gisInfo.bounds;
            map.fitBounds([
                [bounds.min_lat, bounds.min_lon],
                [bounds.max_lat, bounds.max_lon],
            ]);

            // Load OSM and Drainage vectors
            await loadGisLayers();
        } else if (gisInfo.gis_status === "SYNTHETIC FALLBACK") {
            if (labelOverall) labelOverall.style.color = "#f97316"; // Orange
            if (disclaimer) {
                disclaimer.style.backgroundColor = "rgba(249, 115, 22, 0.15)";
                disclaimer.style.borderColor = "#f97316";
                disclaimer.innerHTML = `<strong>2D SURFACE FLOW — CALCULATED FROM DEM</strong><br><span style="color:#fbbf24;">SYNTHETIC DEMO DATA — NOT REAL GIS DATA</span>`;
            }
            if (badgeStatus) {
                badgeStatus.textContent = "SYNTHETIC DEMO DATA — NOT REAL GIS DATA";
                badgeStatus.style.color = "#fbbf24";
            }
        } else {
            if (labelOverall) labelOverall.style.color = "#94a3b8"; // Gray
            if (badgeStatus) {
                badgeStatus.textContent = "SYNTHETIC DEMO DATA — NOT REAL GIS DATA";
                badgeStatus.style.color = "#fbbf24";
            }
        }
    } catch (err) {
        console.error("Failed to load GIS Info metadata:", err);
        if (labelOverall) {
            labelOverall.textContent = "SYNTHETIC DEV MODE";
            labelOverall.style.color = "#f59e0b"; // Yellow
        }
        if (badgeStatus) {
            badgeStatus.textContent = "SYNTHETIC DEMO DATA — NOT REAL GIS DATA";
            badgeStatus.style.color = "#fbbf24";
        }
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

    // Run initial simulation and render 2D depth grid
    await runSimulation(rain, mins);
})();
