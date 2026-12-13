// Draws a JARVIS card out live, the way Roamies' canvas does: the empty glass card first, then
// every mark (title, lines, bars, boxes, text rows) sweeps on in the order the card drew it.
// The order and places come from the engine (strokes: each mark's box, 0-1 of the picture);
// nothing here is made up. With reduced motion, or no strokes, the finished card shows at once.
"use strict";
function liveCard(d, cssWidth) {
  const canvas = document.createElement("canvas");
  canvas.className = "vcard-live";
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", (d.kind || "card") + ": " + (d.title || ""));
  const full = new Image(), base = new Image();
  const strokes = Array.isArray(d.strokes) ? d.strokes.filter((b) => Array.isArray(b) && b.length === 4) : [];
  const still = !d.base || !strokes.length || matchMedia("(prefers-reduced-motion: reduce)").matches;
  let ready = 0;
  const go = () => {
    if (++ready < (still ? 1 : 2)) return;
    const W = full.naturalWidth, H = full.naturalHeight, g = canvas.getContext("2d");
    canvas.width = W; canvas.height = H;
    if (cssWidth) canvas.style.width = cssWidth + "px";
    if (still) { g.drawImage(full, 0, 0); return; }
    g.drawImage(base, 0, 0);
    const per = Math.max(35, Math.min(140, 2200 / strokes.length)), t0 = performance.now();
    let done = 0;
    const frame = (now) => {
      const at = (now - t0) / per;
      for (; done < strokes.length && done + 1 <= at; done++) {   // finished marks, whole
        const [x0, y0, x1, y1] = strokes[done];
        g.drawImage(full, x0 * W, y0 * H, (x1 - x0) * W, (y1 - y0) * H, x0 * W, y0 * H, (x1 - x0) * W, (y1 - y0) * H);
      }
      if (done < strokes.length) {   // the mark being drawn: a sweep left to right, like a pen
        const [x0, y0, x1, y1] = strokes[done], k = at - done, w = (x1 - x0) * W * k;
        if (w > 0.5) g.drawImage(full, x0 * W, y0 * H, w, (y1 - y0) * H, x0 * W, y0 * H, w, (y1 - y0) * H);
        requestAnimationFrame(frame);
      } else g.drawImage(full, 0, 0);   // anything outside the boxes (soft glow) last
    };
    requestAnimationFrame(frame);
  };
  full.onload = go; base.onload = go;
  full.src = d.image;
  if (!still) base.src = d.base;
  return canvas;
}
