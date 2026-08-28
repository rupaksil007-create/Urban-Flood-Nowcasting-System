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

// ---------------------------------------------------------------------------
// 2. Synthetic Flood-Risk Zone Definitions (Sector V)
// ---------------------------------------------------------------------------
const SYNTHETIC_ZONES = [
    {
        id: 1,
        name: "CK Market Underpass",
        lat: 22.5780,
        lng: 88.4310,
        radius: 80,
        baseDepthCm: 18,
        riskLevel: "Flood Risk",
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
    if (depthCm <= 5)  return "Safe";
    if (depthCm <= 15) return "Watch";
    if (depthCm <= 30) return "Flood Risk";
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
let zoneLayerGroup = L.layerGroup().addTo(map);

function scaledDepth(zone, rainfallMmHr, forecastMin) {
    const rainfallFactor  = rainfallMmHr / 45.0;
    const timelineFactor  = Math.max(forecastMin / 60.0, 0.2);
    return Math.round(zone.baseDepthCm * rainfallFactor * timelineFactor * 10) / 10;
}

function renderZones(rainfallMmHr, forecastMin) {
    zoneLayerGroup.clearLayers();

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
// 10. Initial Render
// ---------------------------------------------------------------------------
(function init() {
    const rain = getSelectedRainfall();
    const mins = getTimelineMinutes();
    highlightTimelineLabel(parseInt(timelineSlider.value, 10));
    renderZones(rain, mins);
    updateKPIs(rain, mins, null);
})();
