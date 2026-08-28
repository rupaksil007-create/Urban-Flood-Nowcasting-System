/**
 * FLOOD PULSE — Landing Page Interactions & Canvas Visualization
 *
 * Lightweight pseudo-3D urban terrain visualization using HTML5 Canvas.
 * This is a DEMO VISUALIZATION only — it does not represent real simulation data.
 */

(function () {
    "use strict";

    // =========================================================================
    // 1. NAVBAR — scroll-compact behavior & mobile toggle
    // =========================================================================
    const navbar   = document.getElementById("navbar");
    const navLinks = document.getElementById("nav-links");
    const navActs  = document.getElementById("nav-actions");
    const navToggle = document.getElementById("nav-toggle");

    window.addEventListener("scroll", () => {
        navbar.classList.toggle("scrolled", window.scrollY > 40);
    }, { passive: true });

    if (navToggle) {
        navToggle.addEventListener("click", () => {
            navToggle.classList.toggle("active");
            navLinks.classList.toggle("open");
            navActs.classList.toggle("open");
        });
    }

    // Close mobile menu on link click
    document.querySelectorAll("#nav-links a, #nav-actions a").forEach((a) => {
        a.addEventListener("click", () => {
            navToggle.classList.remove("active");
            navLinks.classList.remove("open");
            navActs.classList.remove("open");
        });
    });

    // =========================================================================
    // 2. SMOOTH SCROLL for anchor links
    // =========================================================================
    document.querySelectorAll('a[href^="#"]').forEach((link) => {
        link.addEventListener("click", (e) => {
            const target = document.querySelector(link.getAttribute("href"));
            if (target) {
                e.preventDefault();
                target.scrollIntoView({ behavior: "smooth", block: "start" });
            }
        });
    });

    // =========================================================================
    // 3. INTERSECTION OBSERVER — fade-in on scroll
    // =========================================================================
    const observerOpts = { threshold: 0.12, rootMargin: "0px 0px -40px 0px" };
    const observer = new IntersectionObserver((entries) => {
        entries.forEach((entry) => {
            if (entry.isIntersecting) {
                entry.target.classList.add("visible");
                observer.unobserve(entry.target);
            }
        });
    }, observerOpts);

    document.querySelectorAll(".fade-in").forEach((el) => observer.observe(el));

    // =========================================================================
    // 4. CANVAS VISUALIZATION — pseudo-3D urban terrain
    // =========================================================================
    const prefersReduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const canvas = document.getElementById("hero-canvas");
    if (!canvas) return;

    const ctx = canvas.getContext("2d");
    const dpr = Math.min(window.devicePixelRatio || 1, 2);

    // Layout
    let W, H;
    const GRID = 46;            // grid cell size
    let cols, rows;

    // Elements
    let blocks     = [];
    let raindrops  = [];
    let waterZones = [];
    let networkSegs = [];
    let dataParticles = [];
    let radarAngle = 0;
    let frame = 0;

    // Colors
    const C = {
        gridLine:   "rgba(0,180,216,0.035)",
        blockFace:  "rgba(16,16,36,0.85)",
        blockEdge:  "rgba(0,180,216,0.07)",
        blockTop:   "rgba(0,180,216,0.025)",
        rain:       "rgba(160,210,255,0.25)",
        water:      "rgba(0,150,216,",           // needs alpha append
        network:    "rgba(0,180,216,",
        dataDot:    "rgba(0,200,230,",
        radar:      "rgba(0,180,216,",
    };

    function resize() {
        const rect = canvas.parentElement.getBoundingClientRect();
        W = rect.width;
        H = rect.height;
        canvas.width  = W * dpr;
        canvas.height = H * dpr;
        canvas.style.width  = W + "px";
        canvas.style.height = H + "px";
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        cols = Math.ceil(W / GRID);
        rows = Math.ceil(H / GRID);
        buildScene();
    }

    function buildScene() {
        // --- City blocks ---
        blocks = [];
        for (let r = 0; r < rows; r++) {
            for (let c = 0; c < cols; c++) {
                // Leave "roads" every 3rd row/col
                if (r % 3 === 2 || c % 3 === 2) continue;
                // Random skip for variety
                if (Math.random() < 0.12) continue;
                blocks.push({
                    x: c * GRID + 3,
                    y: r * GRID + 3,
                    w: GRID - 6,
                    h: GRID - 6,
                    ht: 2 + Math.random() * 5, // pseudo height
                });
            }
        }

        // --- Rain ---
        raindrops = [];
        const rainCount = Math.min(Math.floor(W * H / 4500), 100);
        for (let i = 0; i < rainCount; i++) {
            raindrops.push(makeRain());
        }

        // --- Water accumulation zones ---
        waterZones = [];
        for (let r = 2; r < rows; r += 3) {
            for (let c = 2; c < cols; c += 3) {
                if (Math.random() < 0.45) continue;
                waterZones.push({
                    x: c * GRID + GRID / 2,
                    y: r * GRID + GRID / 2,
                    r: 6 + Math.random() * 10,
                    phase: Math.random() * Math.PI * 2,
                    intensity: 0.18 + Math.random() * 0.22,
                });
            }
        }

        // --- Drainage network segments ---
        networkSegs = [];
        for (let i = 0; i < 7; i++) {
            const x1 = Math.random() * W;
            const y1 = Math.random() * H;
            // Mostly horizontal/vertical for realism
            const horiz = Math.random() > 0.5;
            const len = 60 + Math.random() * 120;
            networkSegs.push({
                x1, y1,
                x2: horiz ? x1 + len : x1 + (Math.random() - 0.5) * 30,
                y2: horiz ? y1 + (Math.random() - 0.5) * 30 : y1 + len,
                phase: Math.random() * Math.PI * 2,
            });
        }

        // --- Data particles ---
        dataParticles = [];
        for (let i = 0; i < 12; i++) {
            dataParticles.push({
                x: Math.random() * W,
                y: Math.random() * H,
                tx: Math.random() * W,
                ty: Math.random() * H,
                spd: 0.35 + Math.random() * 0.7,
                sz: 1.2 + Math.random() * 1.8,
                glow: 0.4 + Math.random() * 0.4,
            });
        }
    }

    function makeRain() {
        return {
            x: Math.random() * (W + 60) - 30,
            y: Math.random() * H - H,
            spd: 1.8 + Math.random() * 2.5,
            len: 10 + Math.random() * 18,
            a: 0.08 + Math.random() * 0.2,
        };
    }

    // --- Drawing functions ---

    function drawGrid() {
        ctx.strokeStyle = C.gridLine;
        ctx.lineWidth = 0.5;
        for (let x = 0; x <= W; x += GRID) {
            ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, H); ctx.stroke();
        }
        for (let y = 0; y <= H; y += GRID) {
            ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(W, y); ctx.stroke();
        }
    }

    function drawBlocks() {
        blocks.forEach((b) => {
            // Shadow
            ctx.fillStyle = "rgba(0,0,10,0.45)";
            ctx.fillRect(b.x + 2, b.y + 2, b.w, b.h);
            // Face
            ctx.fillStyle = C.blockFace;
            ctx.fillRect(b.x, b.y, b.w, b.h);
            // Border
            ctx.strokeStyle = C.blockEdge;
            ctx.lineWidth = 0.5;
            ctx.strokeRect(b.x, b.y, b.w, b.h);
            // Top edge highlight
            ctx.fillStyle = C.blockTop;
            ctx.fillRect(b.x, b.y, b.w, 1.5);
        });
    }

    function drawRain() {
        raindrops.forEach((d) => {
            ctx.strokeStyle = `rgba(160,210,255,${d.a})`;
            ctx.lineWidth = 0.8;
            ctx.beginPath();
            ctx.moveTo(d.x, d.y);
            ctx.lineTo(d.x - d.len * 0.2, d.y + d.len);
            ctx.stroke();
            d.x -= d.spd * 0.2;
            d.y += d.spd;
            if (d.y > H + 20) { Object.assign(d, makeRain()); d.y = -d.len; }
        });
    }

    function drawWater() {
        const t = frame * 0.018;
        waterZones.forEach((z) => {
            const pulse = 0.65 + Math.sin(t + z.phase) * 0.35;
            const r = z.r * pulse;
            const grad = ctx.createRadialGradient(z.x, z.y, 0, z.x, z.y, r);
            grad.addColorStop(0, C.water + (z.intensity * pulse).toFixed(2) + ")");
            grad.addColorStop(1, C.water + "0)");
            ctx.fillStyle = grad;
            ctx.beginPath(); ctx.arc(z.x, z.y, r, 0, Math.PI * 2); ctx.fill();
        });
    }

    function drawNetwork() {
        const t = frame * 0.012;
        networkSegs.forEach((s) => {
            const a = 0.08 + Math.sin(t + s.phase) * 0.04;
            ctx.strokeStyle = C.network + a.toFixed(2) + ")";
            ctx.lineWidth = 1;
            ctx.setLineDash([5, 9]);
            ctx.beginPath(); ctx.moveTo(s.x1, s.y1); ctx.lineTo(s.x2, s.y2); ctx.stroke();
            ctx.setLineDash([]);
        });
    }

    function drawRadar() {
        radarAngle += 0.005;
        const cx = W * 0.5, cy = H * 0.5;
        const r = Math.min(W, H) * 0.42;

        // Sweep arc
        const grad = ctx.createRadialGradient(cx, cy, 0, cx, cy, r);
        grad.addColorStop(0, "rgba(0,180,216,0)");
        grad.addColorStop(0.6, "rgba(0,180,216,0.015)");
        grad.addColorStop(1, "rgba(0,180,216,0.04)");
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.arc(cx, cy, r, radarAngle - 0.55, radarAngle);
        ctx.closePath();
        ctx.fill();

        // Sweep line
        ctx.strokeStyle = C.radar + "0.14)";
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(cx, cy);
        ctx.lineTo(cx + Math.cos(radarAngle) * r, cy + Math.sin(radarAngle) * r);
        ctx.stroke();

        // Center dot
        ctx.fillStyle = C.radar + "0.25)";
        ctx.beginPath(); ctx.arc(cx, cy, 2.5, 0, Math.PI * 2); ctx.fill();
    }

    function drawDataParticles() {
        dataParticles.forEach((p) => {
            const dx = p.tx - p.x, dy = p.ty - p.y;
            const dist = Math.sqrt(dx * dx + dy * dy);
            if (dist < 4) {
                p.tx = Math.random() * W;
                p.ty = Math.random() * H;
            } else {
                p.x += (dx / dist) * p.spd;
                p.y += (dy / dist) * p.spd;
            }
            // Glow
            const g = ctx.createRadialGradient(p.x, p.y, 0, p.x, p.y, p.sz * 3.5);
            g.addColorStop(0, C.dataDot + (p.glow * 0.35).toFixed(2) + ")");
            g.addColorStop(1, C.dataDot + "0)");
            ctx.fillStyle = g;
            ctx.beginPath(); ctx.arc(p.x, p.y, p.sz * 3.5, 0, Math.PI * 2); ctx.fill();
            // Core
            ctx.fillStyle = C.dataDot + p.glow.toFixed(2) + ")";
            ctx.beginPath(); ctx.arc(p.x, p.y, p.sz, 0, Math.PI * 2); ctx.fill();
        });
    }

    // --- Animation loop ---
    function tick() {
        ctx.clearRect(0, 0, W, H);
        drawGrid();
        drawNetwork();
        drawBlocks();
        drawWater();
        drawRain();
        drawRadar();
        drawDataParticles();
        frame++;
        if (!prefersReduced) requestAnimationFrame(tick);
    }

    // --- Bootstrap ---
    resize();
    if (prefersReduced) {
        // Single static frame
        tick();
    } else {
        requestAnimationFrame(tick);
    }

    let resizeTimer;
    window.addEventListener("resize", () => {
        clearTimeout(resizeTimer);
        resizeTimer = setTimeout(resize, 150);
    });
})();
