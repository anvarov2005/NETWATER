# NETWATER Software Simulation Engines

NETWATER features two synchronized software simulation engines that operate entirely in software without physical hardware:

## 1. Virtual Sensor Engine (VSE)
- **Physics Calculation Loop**: Computes flow, pressure, reservoir mass balance, and water quality.
- **Diurnal Municipal Demand Model**: Smooth Fourier diurnal curve simulating daytime peaks and night dips.
- **Fault & Anomaly Injection Engine**: Pipe bursts, chemical turbidity spikes, chlorine loss, valve jams, and pump power trips.

## 2. SCADA OT Network Topology Simulator
- **Node & Link Modeling**: Core SCADA Master Gateway, Industrial Substation Routers, RTUs (Modbus-TCP), LoRaWAN Gateway, Wireless Mesh Repeaters, and Sensor Edge Nodes.
- **Reachability & Failover**: Real-time BFS tree calculating reachability, packet loss, latency, and throughput.
