# Known issues

- Windows app live card drawing: compiled and uses the same order/timing as the web version
  (checked visually), but the animation itself wasn't watched in the WPF app (its snapshot tool
  takes stills only).
- The legacy Qt window (src/jarvis/qtapp/cardspop.py) still shows cards as finished pictures.
- 0.3.10 exe in D:\JARVIS Build\release was built before the agent and live-drawing fixes;
  rebuild before publishing. Publishing waits for the user (AGPL: attach the source zip).
- The full pytest run takes ~11 minutes: approval tests wait out the 120 s approval timeout.
- One stray test job "sum up the tech news" (run f6f23e5077, failed) is in your Agent World
  history from the overnight testing; safe to delete from the Agent World page. Tests can no
  longer reach the real Worlds server.
