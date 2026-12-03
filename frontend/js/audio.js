/**
 * NETWATER - Synthesized Tactical Audio Alert System
 * Zero external audio dependencies. Generates crisp industrial tones using Web Audio API.
 */

class TacticalAudio {
    constructor() {
        this.ctx = null;
        this.enabled = localStorage.getItem("netwater_audio_enabled") !== "false";
        this.lastAlarmPlayed = 0;
    }

    _initContext() {
        if (!this.ctx) {
            const AudioCtx = window.AudioContext || window.webkitAudioContext;
            if (AudioCtx) {
                this.ctx = new AudioCtx();
            }
        }
        if (this.ctx && this.ctx.state === "suspended") {
            this.ctx.resume();
        }
    }

    toggle() {
        this.enabled = !this.enabled;
        localStorage.setItem("netwater_audio_enabled", this.enabled);
        if (this.enabled) {
            this.playClick();
        }
        return this.enabled;
    }

    playClick() {
        if (!this.enabled) return;
        try {
            this._initContext();
            if (!this.ctx) return;
            const osc = this.ctx.createOscillator();
            const gain = this.ctx.createGain();
            osc.type = "sine";
            osc.frequency.setValueAtTime(800, this.ctx.currentTime);
            osc.frequency.exponentialRampToValueAtTime(400, this.ctx.currentTime + 0.05);
            gain.gain.setValueAtTime(0.08, this.ctx.currentTime);
            gain.gain.linearRampToValueAtTime(0.001, this.ctx.currentTime + 0.05);
            osc.connect(gain);
            gain.connect(this.ctx.destination);
            osc.start();
            osc.stop(this.ctx.currentTime + 0.05);
        } catch (e) {
            // Audio context not allowed before user interaction
        }
    }

    playCriticalAlarm() {
        if (!this.enabled) return;
        const now = Date.now();
        if (now - this.lastAlarmPlayed < 3000) return; // Debounce 3s
        this.lastAlarmPlayed = now;

        try {
            this._initContext();
            if (!this.ctx) return;

            // Two-tone industrial klaxon
            const osc = this.ctx.createOscillator();
            const gain = this.ctx.createGain();
            osc.type = "sawtooth";
            const t = this.ctx.currentTime;
            osc.frequency.setValueAtTime(880, t);
            osc.frequency.setValueAtTime(659, t + 0.15);
            osc.frequency.setValueAtTime(880, t + 0.30);
            osc.frequency.setValueAtTime(659, t + 0.45);

            gain.gain.setValueAtTime(0.12, t);
            gain.gain.linearRampToValueAtTime(0.001, t + 0.6);

            osc.connect(gain);
            gain.connect(this.ctx.destination);
            osc.start(t);
            osc.stop(t + 0.6);
        } catch (e) {}
    }

    playSuccessChime() {
        if (!this.enabled) return;
        try {
            this._initContext();
            if (!this.ctx) return;
            const osc = this.ctx.createOscillator();
            const gain = this.ctx.createGain();
            osc.type = "triangle";
            const t = this.ctx.currentTime;
            osc.frequency.setValueAtTime(523.25, t); // C5
            osc.frequency.setValueAtTime(659.25, t + 0.1); // E5
            osc.frequency.setValueAtTime(783.99, t + 0.2); // G5
            gain.gain.setValueAtTime(0.1, t);
            gain.gain.linearRampToValueAtTime(0.001, t + 0.4);
            osc.connect(gain);
            gain.connect(this.ctx.destination);
            osc.start(t);
            osc.stop(t + 0.4);
        } catch (e) {}
    }
}

const tacticalAudio = new TacticalAudio();
