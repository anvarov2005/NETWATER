/**
 * NETWATER - Lightweight High-Performance Canvas Telemetry Charts
 * Pure HTML5 Canvas, zero external dependencies.
 * Theme-aware rendering for both Dark Cyber and Light Industrial themes.
 */

class TelemetryChart {
    constructor(canvasId, options = {}) {
        this.canvas = document.getElementById(canvasId);
        if (!this.canvas) return;
        this.ctx = this.canvas.getContext("2d");
        this.title = options.title || "";
        this.unit = options.unit || "";
        this.color = options.color || "#00f0ff";
        this.color2 = options.color2 || null;
        this.maxPoints = options.maxPoints || 40;
        this.dataSeries1 = [];
        this.dataSeries2 = [];
        this.minVal = options.minVal || 0;
        this.maxVal = options.maxVal || 100;

        this._setupResize();
    }

    _setupResize() {
        const resize = () => {
            if (!this.canvas) return;
            const rect = this.canvas.parentElement.getBoundingClientRect();
            const dpr = window.devicePixelRatio || 1;
            this.canvas.width = rect.width * dpr;
            this.canvas.height = (rect.height || 220) * dpr;
            this.ctx.resetTransform?.();
            this.ctx.scale(dpr, dpr);
            this.render();
        };
        window.addEventListener("resize", resize);
        setTimeout(resize, 60);
    }

    pushData(val1, val2 = null) {
        this.dataSeries1.push(val1);
        if (this.dataSeries1.length > this.maxPoints) {
            this.dataSeries1.shift();
        }
        if (val2 !== null) {
            this.dataSeries2.push(val2);
            if (this.dataSeries2.length > this.maxPoints) {
                this.dataSeries2.shift();
            }
        }
        this.render();
    }

    render() {
        if (!this.canvas || !this.ctx) return;
        const dpr = window.devicePixelRatio || 1;
        const w = this.canvas.width / dpr;
        const h = this.canvas.height / dpr;

        this.ctx.clearRect(0, 0, w, h);

        const padLeft = 48;
        const padRight = 18;
        const padTop = 28;
        const padBottom = 26;
        const chartW = w - padLeft - padRight;
        const chartH = h - padTop - padBottom;

        const isLight = document.documentElement.getAttribute("data-theme") === "light";
        const gridColor = isLight ? "rgba(203, 213, 225, 0.7)" : "rgba(0, 240, 255, 0.10)";
        const textColor = isLight ? "#475569" : "rgba(148, 163, 184, 0.85)";
        const titleColor = isLight ? "#0f172a" : "#f8fafc";
        const series1Color = isLight ? (this.color === "#00f0ff" ? "#0284c7" : this.color) : this.color;
        const series2Color = isLight ? (this.color2 === "#10b981" ? "#059669" : this.color2) : this.color2;

        // Auto scale min / max with padding
        let allVals = [...this.dataSeries1, ...this.dataSeries2].filter(v => v !== null && !isNaN(v));
        let localMin = allVals.length ? Math.min(...allVals) : this.minVal;
        let localMax = allVals.length ? Math.max(...allVals) : this.maxVal;
        if (localMax - localMin < 0.1) {
            localMax += 1;
            localMin -= 1;
        }
        const valRange = localMax - localMin;

        // Draw tactical cyber grid
        this.ctx.strokeStyle = gridColor;
        this.ctx.lineWidth = 1;
        const gridSteps = 4;
        for (let i = 0; i <= gridSteps; i++) {
            const y = padTop + (chartH / gridSteps) * i;
            this.ctx.beginPath();
            this.ctx.moveTo(padLeft, y);
            this.ctx.lineTo(w - padRight, y);
            this.ctx.stroke();

            // Y Axis Labels
            const val = (localMax - (valRange / gridSteps) * i).toFixed(1);
            this.ctx.fillStyle = textColor;
            this.ctx.font = "10px 'JetBrains Mono', monospace";
            this.ctx.textAlign = "right";
            this.ctx.fillText(`${val}`, padLeft - 8, y + 3);
        }

        // Draw Series 1
        this._drawLine(this.dataSeries1, series1Color, padLeft, padTop, chartW, chartH, localMin, valRange, isLight);

        // Draw Series 2 if present
        if (this.dataSeries2.length > 0 && series2Color) {
            this._drawLine(this.dataSeries2, series2Color, padLeft, padTop, chartW, chartH, localMin, valRange, isLight);
        }

        // Chart Title & Unit
        this.ctx.fillStyle = titleColor;
        this.ctx.font = "700 11px 'JetBrains Mono', monospace";
        this.ctx.textAlign = "left";
        const currentVal = this.dataSeries1.length ? this.dataSeries1[this.dataSeries1.length - 1].toFixed(1) : "--";
        const secondVal = this.dataSeries2.length ? ` / ${this.dataSeries2[this.dataSeries2.length - 1].toFixed(1)}` : "";
        this.ctx.fillText(`${this.title}: ${currentVal}${secondVal} ${this.unit}`, padLeft, 16);
    }

    _drawLine(data, color, padLeft, padTop, chartW, chartH, localMin, valRange, isLight) {
        if (data.length < 2) return;
        const stepX = chartW / (this.maxPoints - 1);
        const startIdx = this.maxPoints - data.length;

        this.ctx.save();
        this.ctx.beginPath();
        for (let i = 0; i < data.length; i++) {
            const x = padLeft + (startIdx + i) * stepX;
            const normY = (data[i] - localMin) / valRange;
            const y = padTop + chartH - (normY * chartH);
            if (i === 0) this.ctx.moveTo(x, y);
            else this.ctx.lineTo(x, y);
        }

        // Cyber Glow effect (only on dark mode for tactical look)
        if (!isLight) {
            this.ctx.shadowColor = color;
            this.ctx.shadowBlur = 8;
        }
        this.ctx.strokeStyle = color;
        this.ctx.lineWidth = 2;
        this.ctx.stroke();

        // Fill area under line
        const lastX = padLeft + (startIdx + data.length - 1) * stepX;
        const firstX = padLeft + startIdx * stepX;
        this.ctx.lineTo(lastX, padTop + chartH);
        this.ctx.lineTo(firstX, padTop + chartH);
        this.ctx.closePath();

        const grad = this.ctx.createLinearGradient(0, padTop, 0, padTop + chartH);
        grad.addColorStop(0, isLight ? "rgba(2, 132, 199, 0.12)" : "rgba(0, 240, 255, 0.20)");
        grad.addColorStop(1, "rgba(0, 0, 0, 0)");
        this.ctx.fillStyle = grad;
        this.ctx.shadowBlur = 0;
        this.ctx.fill();

        this.ctx.restore();
    }
}
