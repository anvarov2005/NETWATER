/**
 * NETWATER - Interactive Hydraulic SCADA Schematic
 * Renders pumps, reservoirs, pipelines with animated water flow, valves, and sensors.
 * Theme-aware rendering for both Dark Cyber and Light Industrial themes.
 */

class ScadaSchematic {
    constructor(canvasId) {
        this.canvas = document.getElementById(canvasId);
        if (!this.canvas) return;
        this.ctx = this.canvas.getContext("2d");
        this.devices = {};
        this.flowParticles = [];
        this.lastFrameTime = performance.now();
        this.selectedDevice = null;

        this._setupCanvas();
        this._initParticles();
        this._setupInteractivity();
        this._startAnimation();
    }

    _setupCanvas() {
        const resize = () => {
            if (!this.canvas) return;
            const rect = this.canvas.parentElement.getBoundingClientRect();
            const dpr = window.devicePixelRatio || 1;
            this.canvas.width = rect.width * dpr;
            this.canvas.height = (rect.height || 480) * dpr;
            this.ctx.resetTransform?.();
            this.ctx.scale(dpr, dpr);
            this.render();
        };
        window.addEventListener("resize", resize);
        setTimeout(resize, 60);
    }

    _initParticles() {
        // Create 60 flow particles along pipeline segments
        for (let i = 0; i < 60; i++) {
            this.flowParticles.push({
                segment: i % 4, // 0: Intake->Trunk, 1: DMA1, 2: DMA2, 3: DMA3
                progress: Math.random(),
                speed: 0.005 + Math.random() * 0.005
            });
        }
    }

    _setupInteractivity() {
        this.canvas.addEventListener("click", (e) => {
            const rect = this.canvas.getBoundingClientRect();
            const clickX = e.clientX - rect.left;
            const clickY = e.clientY - rect.top;
            const dpr = window.devicePixelRatio || 1;
            const scaleX = (this.canvas.width / dpr) / 1000;
            const scaleY = (this.canvas.height / dpr) / 500;
            const normX = clickX / scaleX;
            const normY = clickY / scaleY;

            // Check hit targets
            const hitTargets = [
                { id: "TNK-01", x: 70, y: 140, r: 45 },
                { id: "PUMP-01", x: 200, y: 140, r: 25 },
                { id: "PUMP-02", x: 200, y: 220, r: 25 },
                { id: "PUMP-03", x: 630, y: 380, r: 25 },
                { id: "FM-01", x: 310, y: 140, r: 28 },
                { id: "VLV-01", x: 440, y: 140, r: 22 },
                { id: "VLV-02", x: 530, y: 240, r: 22 },
                { id: "VLV-03", x: 520, y: 380, r: 22 },
                { id: "FM-03", x: 630, y: 240, r: 28 },
                { id: "PS-03", x: 720, y: 200, r: 22 }
            ];

            for (const t of hitTargets) {
                const dist = Math.hypot(normX - t.x, normY - t.y);
                if (dist <= t.r) {
                    if (window.openDeviceDrawer) {
                        window.openDeviceDrawer(t.id);
                    }
                    break;
                }
            }
        });
    }

    updateDevices(devicesDict) {
        this.devices = devicesDict;
    }

    _startAnimation() {
        const loop = (t) => {
            const dt = (t - this.lastFrameTime) / 1000;
            this.lastFrameTime = t;

            // Advance flow particles
            const flowMultiplier = (this.devices["FM-01"]?.flow_rate || 400) / 400;
            for (const p of this.flowParticles) {
                p.progress += p.speed * Math.max(0.2, flowMultiplier);
                if (p.progress > 1.0) p.progress = 0.0;
            }

            this.render();
            requestAnimationFrame(loop);
        };
        requestAnimationFrame(loop);
    }

    render() {
        if (!this.canvas || !this.ctx) return;
        const dpr = window.devicePixelRatio || 1;
        const w = this.canvas.width / dpr;
        const h = this.canvas.height / dpr;

        this.ctx.clearRect(0, 0, w, h);

        const isLight = document.documentElement.getAttribute("data-theme") === "light";

        // Normalized layout coordinates: 1000 x 500
        const sx = w / 1000;
        const sy = h / 500;

        this.ctx.save();
        this.ctx.scale(sx, sy);

        // 1. Draw Grid Background
        this._drawCyberGrid(isLight);

        // 2. Draw Pipes
        this._drawPipes(isLight);

        // 3. Draw Animated Flow Particles
        this._drawParticles(isLight);

        // 4. Draw SCADA Equipment
        this._drawReservoirs(isLight);
        this._drawPumps(isLight);
        this._drawValves(isLight);
        this._drawSensors(isLight);

        // 5. Draw Pipe Burst Indicator if active
        this._drawAnomalies(isLight);

        this.ctx.restore();
    }

    _drawCyberGrid(isLight) {
        this.ctx.strokeStyle = isLight ? "rgba(203, 213, 225, 0.6)" : "rgba(0, 240, 255, 0.04)";
        this.ctx.lineWidth = 1;
        for (let x = 0; x < 1000; x += 40) {
            this.ctx.beginPath();
            this.ctx.moveTo(x, 0);
            this.ctx.lineTo(x, 500);
            this.ctx.stroke();
        }
        for (let y = 0; y < 500; y += 40) {
            this.ctx.beginPath();
            this.ctx.moveTo(0, y);
            this.ctx.lineTo(1000, y);
            this.ctx.stroke();
        }
    }

    _drawPipes(isLight) {
        this.ctx.save();
        this.ctx.lineWidth = 12;
        this.ctx.lineCap = "round";
        this.ctx.lineJoin = "round";
        this.ctx.strokeStyle = isLight ? "#94a3b8" : "#1e293b";

        const pipes = [
            // Intake to Pumps to Trunk
            [[70, 140], [200, 140], [450, 140]],
            [[70, 140], [130, 140], [130, 220], [200, 220], [270, 220], [270, 140]],
            // Main distribution header
            [[450, 140], [480, 140]],
            // Branch to DMA-1 (Center)
            [[480, 140], [480, 90], [800, 90]],
            // Branch to DMA-2 (Industrial)
            [[480, 140], [480, 240], [800, 240]],
            // Branch to DMA-3 (Elevated)
            [[480, 140], [480, 380], [880, 380]]
        ];

        for (const path of pipes) {
            this.ctx.beginPath();
            this.ctx.moveTo(path[0][0], path[0][1]);
            for (let i = 1; i < path.length; i++) {
                this.ctx.lineTo(path[i][0], path[i][1]);
            }
            this.ctx.stroke();
        }
        this.ctx.restore();
    }

    _drawParticles(isLight) {
        this.ctx.save();
        this.ctx.fillStyle = isLight ? "#0284c7" : "#ffffff";
        if (!isLight) {
            this.ctx.shadowColor = "#00f0ff";
            this.ctx.shadowBlur = 6;
        }

        for (const p of this.flowParticles) {
            let x = 0, y = 0;
            if (p.segment === 0) { // Intake to Header
                x = 70 + p.progress * (480 - 70);
                y = 140;
            } else if (p.segment === 1) { // DMA-1
                x = 480 + p.progress * (800 - 480);
                y = 90;
            } else if (p.segment === 2) { // DMA-2
                x = 480 + p.progress * (800 - 480);
                y = 240;
            } else { // DMA-3
                x = 480 + p.progress * (880 - 480);
                y = 380;
            }
            this.ctx.beginPath();
            this.ctx.arc(x, y, 2.6, 0, Math.PI * 2);
            this.ctx.fill();
        }
        this.ctx.restore();
    }

    _drawReservoirs(isLight) {
        // TNK-01 (Intake)
        const t1 = this.devices["TNK-01"] || { level_percent: 78 };
        this._drawTank(70, 140, 48, 65, "TNK-01", t1.level_percent, isLight ? "#0284c7" : "#00f0ff", isLight);

        // TNK-02 (DMA-3 Elevated)
        const t2 = this.devices["TNK-02"] || { level_percent: 64 };
        this._drawTank(740, 380, 42, 58, "TNK-02", t2.level_percent, isLight ? "#059669" : "#10b981", isLight);
    }

    _drawTank(x, y, w, h, id, levelPct, color, isLight) {
        this.ctx.save();
        this.ctx.fillStyle = isLight ? "#ffffff" : "#0f172a";
        this.ctx.strokeStyle = color;
        this.ctx.lineWidth = 2;
        this.ctx.strokeRect(x - w / 2, y - h / 2, w, h);
        this.ctx.fillRect(x - w / 2, y - h / 2, w, h);

        const fillH = (h - 4) * (Math.max(0, Math.min(100, levelPct)) / 100);
        this.ctx.fillStyle = isLight ? "rgba(2, 132, 199, 0.25)" : "rgba(0, 240, 255, 0.35)";
        this.ctx.fillRect(x - w / 2 + 2, y + h / 2 - 2 - fillH, w - 4, fillH);

        this.ctx.fillStyle = isLight ? "#0f172a" : "#ffffff";
        this.ctx.font = "bold 10px 'JetBrains Mono', monospace";
        this.ctx.textAlign = "center";
        this.ctx.fillText(id, x, y - h / 2 - 8);
        this.ctx.fillText(`${levelPct.toFixed(1)}%`, x, y + 4);
        this.ctx.restore();
    }

    _drawPumps(isLight) {
        const p1 = this.devices["PUMP-01"] || { is_running: true, current_value: 1480 };
        const p2 = this.devices["PUMP-02"] || { is_running: false, current_value: 0 };
        const p3 = this.devices["PUMP-03"] || { is_running: true, current_value: 1250 };

        this._drawPumpNode(200, 140, "PUMP-01", p1, isLight);
        this._drawPumpNode(200, 220, "PUMP-02", p2, isLight);
        this._drawPumpNode(630, 380, "PUMP-03", p3, isLight);
    }

    _drawPumpNode(x, y, id, state, isLight) {
        this.ctx.save();
        const isRunning = state.is_running;
        const color = isRunning ? (isLight ? "#059669" : "#10b981") : (isLight ? "#94a3b8" : "#64748b");

        this.ctx.fillStyle = isLight ? "#ffffff" : "#0b1329";
        this.ctx.strokeStyle = color;
        this.ctx.lineWidth = 2.5;

        this.ctx.beginPath();
        this.ctx.arc(x, y, 22, 0, Math.PI * 2);
        this.ctx.fill();
        this.ctx.stroke();

        const rot = isRunning ? (performance.now() / 250) : 0;
        this.ctx.save();
        this.ctx.translate(x, y);
        this.ctx.rotate(rot);
        this.ctx.strokeStyle = color;
        this.ctx.lineWidth = 2;
        for (let i = 0; i < 4; i++) {
            this.ctx.beginPath();
            this.ctx.moveTo(0, 0);
            this.ctx.lineTo(12 * Math.cos(i * Math.PI / 2), 12 * Math.sin(i * Math.PI / 2));
            this.ctx.stroke();
        }
        this.ctx.restore();

        this.ctx.fillStyle = isLight ? "#0f172a" : "#e2e8f0";
        this.ctx.font = "bold 10px 'JetBrains Mono', monospace";
        this.ctx.textAlign = "center";
        this.ctx.fillText(id, x, y + 34);
        this.ctx.fillStyle = color;
        this.ctx.fillText(isRunning ? `${Math.round(state.current_value)} RPM` : "OFF", x, y + 46);
        this.ctx.restore();
    }

    _drawValves(isLight) {
        const v1 = this.devices["VLV-01"] || { percent_open: 100 };
        const v2 = this.devices["VLV-02"] || { percent_open: 85 };
        const v3 = this.devices["VLV-03"] || { percent_open: 70 };

        this._drawValveNode(440, 140, "VLV-01", v1.percent_open, isLight);
        this._drawValveNode(530, 240, "VLV-02", v2.percent_open, isLight);
        this._drawValveNode(520, 380, "VLV-03", v3.percent_open, isLight);
    }

    _drawValveNode(x, y, id, openPct, isLight) {
        this.ctx.save();
        const isOpen = openPct > 0;
        const color = isOpen ? (openPct > 50 ? (isLight ? "#0284c7" : "#00f0ff") : (isLight ? "#d97706" : "#ffb703")) : (isLight ? "#dc2626" : "#ef4444");

        this.ctx.fillStyle = color;
        this.ctx.beginPath();
        this.ctx.moveTo(x - 12, y - 9);
        this.ctx.lineTo(x + 12, y + 9);
        this.ctx.lineTo(x + 12, y - 9);
        this.ctx.lineTo(x - 12, y + 9);
        this.ctx.closePath();
        this.ctx.fill();

        this.ctx.fillStyle = isLight ? "#0f172a" : "#ffffff";
        this.ctx.font = "bold 9px 'JetBrains Mono', monospace";
        this.ctx.textAlign = "center";
        this.ctx.fillText(id, x, y - 14);
        this.ctx.fillStyle = color;
        this.ctx.fillText(`${Math.round(openPct)}%`, x, y + 20);
        this.ctx.restore();
    }

    _drawSensors(isLight) {
        const fm1 = this.devices["FM-01"] || { flow_rate: 418.5 };
        const fm2 = this.devices["FM-02"] || { flow_rate: 152.0 };
        const fm3 = this.devices["FM-03"] || { flow_rate: 124.5 };
        const fm4 = this.devices["FM-04"] || { flow_rate: 136.2 };

        const cCyan = isLight ? "#0284c7" : "#00f0ff";
        const cRed = isLight ? "#dc2626" : "#ef4444";
        const cAmber = isLight ? "#d97706" : "#ffb703";

        this._drawMeterBadge(310, 140, "FM-01", `${fm1.flow_rate?.toFixed(1)} m³/h`, cCyan, isLight);
        this._drawMeterBadge(600, 90, "FM-02 (DMA-1)", `${fm2.flow_rate?.toFixed(1)} m³/h`, cCyan, isLight);
        this._drawMeterBadge(630, 240, "FM-03 (DMA-2)", `${fm3.flow_rate?.toFixed(1)} m³/h`, fm3.flow_rate > 170 ? cRed : cCyan, isLight);
        this._drawMeterBadge(820, 350, "FM-04 (DMA-3)", `${fm4.flow_rate?.toFixed(1)} m³/h`, cCyan, isLight);

        const ps1 = this.devices["PS-01"] || { pressure: 5.4 };
        const ps2 = this.devices["PS-02"] || { pressure: 4.1 };
        const ps3 = this.devices["PS-03"] || { pressure: 4.6 };
        const ps4 = this.devices["PS-04"] || { pressure: 3.7 };

        this._drawPressureBadge(370, 90, "PS-01", `${ps1.pressure?.toFixed(2)} bar`, cAmber, isLight);
        this._drawPressureBadge(690, 50, "PS-02", `${ps2.pressure?.toFixed(2)} bar`, cAmber, isLight);
        this._drawPressureBadge(720, 200, "PS-03", `${ps3.pressure?.toFixed(2)} bar`, ps3.pressure < 2.2 ? cRed : cAmber, isLight);
        this._drawPressureBadge(880, 380, "PS-04", `${ps4.pressure?.toFixed(2)} bar`, cAmber, isLight);
    }

    _drawMeterBadge(x, y, id, text, color, isLight) {
        this.ctx.save();
        this.ctx.fillStyle = isLight ? "#ffffff" : "rgba(15, 23, 42, 0.95)";
        this.ctx.strokeStyle = color;
        this.ctx.lineWidth = 1.5;
        this.ctx.fillRect(x - 38, y - 28, 76, 22);
        this.ctx.strokeRect(x - 38, y - 28, 76, 22);

        this.ctx.fillStyle = isLight ? "#0f172a" : "#ffffff";
        this.ctx.font = "bold 9px 'JetBrains Mono', monospace";
        this.ctx.textAlign = "center";
        this.ctx.fillText(id, x, y - 17);
        this.ctx.fillStyle = color;
        this.ctx.fillText(text, x, y - 8);
        this.ctx.restore();
    }

    _drawPressureBadge(x, y, id, text, color, isLight) {
        this.ctx.save();
        this.ctx.fillStyle = isLight ? "#ffffff" : "rgba(15, 23, 42, 0.95)";
        this.ctx.strokeStyle = color;
        this.ctx.lineWidth = 1.5;
        this.ctx.beginPath();
        this.ctx.arc(x, y, 16, 0, Math.PI * 2);
        this.ctx.fill();
        this.ctx.stroke();

        this.ctx.fillStyle = isLight ? "#0f172a" : "#ffffff";
        this.ctx.font = "bold 8px 'JetBrains Mono', monospace";
        this.ctx.textAlign = "center";
        this.ctx.fillText(id, x, y - 2);
        this.ctx.fillStyle = color;
        this.ctx.fillText(text, x, y + 8);
        this.ctx.restore();
    }

    _drawAnomalies(isLight) {
        const ps3 = this.devices["PS-03"];
        if (ps3 && ps3.status === "fault") {
            const pulse = 15 + Math.sin(performance.now() / 150) * 8;
            this.ctx.save();
            this.ctx.strokeStyle = "rgba(239, 68, 68, 0.85)";
            this.ctx.lineWidth = 3;
            this.ctx.beginPath();
            this.ctx.arc(670, 240, pulse, 0, Math.PI * 2);
            this.ctx.stroke();

            this.ctx.fillStyle = "#ef4444";
            this.ctx.font = "bold 12px 'JetBrains Mono', monospace";
            this.ctx.textAlign = "center";
            this.ctx.fillText("⚠ PIPE BURST!", 670, 275);
            this.ctx.restore();
        }
    }
}
