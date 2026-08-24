/**
 * Urban Flood Nowcasting System — Dashboard Application Logic
 *
 * WARNING: All flood-risk data displayed on this map is SYNTHETIC / DEMO DATA.
 * It does NOT represent real flood observations, real DEM elevations, or real
 * drainage network capacity.  This is a first working prototype dashboard.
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

// OpenStreetMap base tiles
L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 19,
    attribution:
        '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
}).addTo(map);

// ---------------------------------------------------------------------------
// 2. Synthetic Flood-Risk Zone Definitions
// ---------------------------------------------------------------------------
// Each zone has a center (lat/lng), a radius in metres, a risk level, and a
// synthetic water-depth value that scales with rainfall intensity.
const SYNTHETIC_ZONES = [
    {
        id: 1,
        name: "CK Market Underpass",
        lat: 22.5780,
        lng: 88.4310,
        radius: 80,
        baseDepthCm: 8,
        riskLevel: "Flood Risk",
    },
    {
        id: 2,
        name: "Karunamoyee Bus Stand",
        lat: 22.5735,
        lng: 88.4285,
        radius: 100,
        baseDepthCm: 12,
        riskLevel: "Severe Flood Risk",
    },
    {
        id: 3,
        name: "Sector V Roundabout",
        lat: 22.5720,
        lng: 88.4340,
        radius: 65,
        baseDepthCm: 4,
        riskLevel: "Watch",
    },
    {
        id: 4,
        name: "Webel Bhavan Junction",
        lat: 22.5770,
        lng: 88.4350,
        radius: 55,
        baseDepthCm: 2,
        riskLevel: "Safe",
    },
    {
        id: 5,
        name: "SDF Building Area",
        lat: 22.5695,
        lng: 88.4300,
        radius: 70,
        baseDepthCm: 6,
        riskLevel: "Watch",
    },
    {
        id: 6,
        name: "EP Block Park Area",
        lat: 22.5755,
        lng: 88.4380,
        radius: 85,
        baseDepthCm: 10,
        riskLevel: "Flood Risk",
    },
    {
        id: 7,
        name: "Technopolis Crossing",
        lat: 22.5710,
        lng: 88.4270,
        radius: 90,
        baseDepthCm: 14,
        riskLevel: "Severe Flood Risk",
    },
    {
        id: 8,
        name: "Module Plaza Lane",
        lat: 22.5740,
        lng: 88.4360,
        radius: 50,
        baseDepthCm: 3,
        riskLevel: "Safe",
    },
    {
        id: 9,
        name: "Salt Lake Stadium Road",
        lat: 22.5685,
        lng: 88.4330,
        radius: 95,
        baseDepthCm: 9,
        riskLevel: "Flood Risk",
    },
    {
        id: 10,
        name: "Unitech Infospace Entry",
        lat: 22.5760,
        lng: 88.4260,
        radius: 60,
        baseDepthCm: 5,
        riskLevel: "Watch",
    },
    {
        id: 11,
        name: "Kestopur Canal Bridge",
        lat: 22.5800,
        lng: 88.4320,
        radius: 110,
        baseDepthCm: 18,
        riskLevel: "Severe Flood Risk",
    },
];

// ---------------------------------------------------------------------------
// 3. Helper — risk-level → colour mapping
// ---------------------------------------------------------------------------
function riskColor(level) {
    switch (level) {
        case "Safe":               return "#2b8a3e";
        case "Watch":              return "#f59f00";
        case "Flood Risk":         return "#e8590c";
        case "Severe Flood Risk":  return "#c92a2a";
        default:                   return "#888888";
    }
}

function classifyDepth(depthCm) {
    if (depthCm <= 2)  return "Safe";
    if (depthCm <= 10) return "Watch";
    if (depthCm <= 25) return "Flood Risk";
    return "Severe Flood Risk";
}

// ---------------------------------------------------------------------------
// 4. Timeline index → forecast minutes mapping
// ---------------------------------------------------------------------------
const TIMELINE_MINUTES = [0, 30, 60, 90, 120, 180];

function getTimelineMinutes() {
    const slider = document.getElementById("timeline-slider");
    return TIMELINE_MINUTES[parseInt(slider.value, 10)];
}

// ---------------------------------------------------------------------------
// 5. Compute scaled depth based on rainfall intensity & timeline
// ---------------------------------------------------------------------------
function scaledDepth(zone, rainfallMmHr, forecastMin) {
    // Simple linear scaling: depth grows with rainfall and forecast time
    const rainfallFactor  = rainfallMmHr / 45.0;  // normalised to "heavy"
    const timelineFactor  = Math.max(forecastMin / 60.0, 0.2); // at least 0.2
    return Math.round(zone.baseDepthCm * rainfallFactor * timelineFactor * 10) / 10;
}

// ---------------------------------------------------------------------------
// 6. Get currently selected rainfall intensity
// ---------------------------------------------------------------------------
function getSelectedRainfall() {
    const checked = document.querySelector('input[name="rainfall-intensity"]:checked');
    return checked ? parseFloat(checked.value) : 45.0;
}

// ---------------------------------------------------------------------------
// 7. Zone layer management
// ---------------------------------------------------------------------------
let zoneLayerGroup = L.layerGroup().addTo(map);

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
            fillOpacity: 0.35,
            weight: 2,
        });

        circle.bindPopup(
            `<h4>${zone.name}</h4>
             <p><strong>Risk Level:</strong> ${level}</p>
             <p><strong>Est. Water Depth:</strong> ${depth} cm</p>
             <p><strong>Forecast Time:</strong> T + ${forecastMin} min</p>
             <p style="color:#ffc107;font-size:10px;margin-top:8px;">
               SYNTHETIC DEMO DATA
             </p>`
        );

        zoneLayerGroup.addLayer(circle);
    });
}

// ---------------------------------------------------------------------------
// 8. Update KPI cards
// ---------------------------------------------------------------------------
function updateKPIs(rainfallMmHr, forecastMin, apiData) {
    document.getElementById("kpi-rainfall").textContent = `${rainfallMmHr} mm/hr`;

    if (apiData) {
        document.getElementById("kpi-max-depth").textContent =
            `${apiData.max_depth_cm} cm`;
        document.getElementById("kpi-high-risk").textContent =
            `${apiData.high_risk_locations}`;
    } else {
        // Compute from synthetic zones locally
        let maxDepth = 0;
        let highRisk = 0;
        SYNTHETIC_ZONES.forEach((z) => {
            const d = scaledDepth(z, rainfallMmHr, forecastMin);
            if (d > maxDepth) maxDepth = d;
            const lvl = classifyDepth(d);
            if (lvl === "Flood Risk" || lvl === "Severe Flood Risk") highRisk++;
        });
        document.getElementById("kpi-max-depth").textContent = `${maxDepth} cm`;
        document.getElementById("kpi-high-risk").textContent = `${highRisk}`;
    }
}

// ---------------------------------------------------------------------------
// 9. Timeline slider interactivity
// ---------------------------------------------------------------------------
const timelineSlider = document.getElementById("timeline-slider");
const timelineLabels = document.querySelectorAll(".timeline-label");

function highlightTimelineLabel(index) {
    timelineLabels.forEach((label) => label.classList.remove("active"));
    if (timelineLabels[index]) {
        timelineLabels[index].classList.add("active");
    }
}

timelineSlider.addEventListener("input", () => {
    const idx = parseInt(timelineSlider.value, 10);
    highlightTimelineLabel(idx);
    const rain = getSelectedRainfall();
    const mins = TIMELINE_MINUTES[idx];
    renderZones(rain, mins);
    updateKPIs(rain, mins, null);
});

// ---------------------------------------------------------------------------
// 10. Rainfall intensity radio button interactivity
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
// 11. Run Flood Simulation — calls GET /api/flood/current
// ---------------------------------------------------------------------------
const simBtn    = document.getElementById("run-simulation-btn");
const simStatus = document.getElementById("sim-status");

simBtn.addEventListener("click", async () => {
    const rain = getSelectedRainfall();
    const mins = getTimelineMinutes();

    simStatus.textContent = "Running simulation…";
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

        simStatus.textContent =
            `Simulation complete — ${data.data_status} (${new Date(data.timestamp).toLocaleTimeString()})`;
        simStatus.className = "simulation-status success";
    } catch (err) {
        simStatus.textContent = `Error: ${err.message}`;
        simStatus.className = "simulation-status loading";
    } finally {
        simBtn.disabled = false;
    }
});

// ---------------------------------------------------------------------------
// 12. Initial render
// ---------------------------------------------------------------------------
(function init() {
    const rain = getSelectedRainfall();
    const mins = getTimelineMinutes();
    highlightTimelineLabel(parseInt(timelineSlider.value, 10));
    renderZones(rain, mins);
    updateKPIs(rain, mins, null);
})();
