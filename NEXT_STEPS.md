# Next steps

1. **M3.3** `core/metrics.py`: psutil (CPU, RAM, disks, network) + NVML (GPU %, VRAM, temperature) sampled once per second in a worker thread; `MetricSample` events; Home tiles + pyqtgraph sparklines; System Monitor page with process table. Missing sensors show "unavailable", never a made-up number.
2. **M3.4** notification service (priority levels, quiet rules, history table + migration), tray icon + Windows toast, Activity Log page (audit with filters + chain status), Approvals page (approve/reject buttons, user only).
3. **M4** model router + Ollama adapter + inference queue; chat page with streaming and JARVIS persona; memory (SQLite + FTS5 + sqlite-vec); tool registry with `ui.presence_mode`.

Resume: read `PROJECT_STATUS.md`, this file, `docs/ROADMAP.md`; run `.venv\Scripts\python -m pytest`.
