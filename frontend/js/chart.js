/* Tiny dependency-free SVG chart for the crop health trend.
   Stacked bars = healthy (green) + diseased (red) scans per day,
   line = % healthy. Works offline (no chart library needed). */
window.drawHealthChart = function drawHealthChart(container, trend, labels) {
  const W = 400, H = 220, padL = 30, padR = 44, padT = 14, padB = 34;
  const innerW = W - padL - padR, innerH = H - padT - padB;
  const data = trend.slice(-14);                         // last 14 days with scans
  const maxCount = Math.max(1, ...data.map(d => d.total));
  const step = innerW / Math.max(data.length, 1);
  const barW = Math.min(36, step * 0.6);
  const y = v => padT + innerH - (v / maxCount) * innerH;
  const yPct = p => padT + innerH - (p / 100) * innerH;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  let bars = '', points = [], xLabels = '';
  data.forEach((d, i) => {
    const cx = padL + step * i + step / 2;
    const yH = y(d.healthy), yT = y(d.total);
    bars += `<rect x="${cx - barW / 2}" y="${yH}" width="${barW}" height="${padT + innerH - yH}" fill="#4ade80" rx="3">
               <title>${esc(labels.healthy)}: ${d.healthy}</title></rect>`;
    if (d.diseased > 0) {
      bars += `<rect x="${cx - barW / 2}" y="${yT}" width="${barW}" height="${yH - yT}" fill="#f87171" rx="3">
                 <title>${esc(labels.diseased)}: ${d.diseased}</title></rect>`;
    }
    points.push(`${cx},${yPct(d.health_pct)}`);
    const dt = new Date(d.date + 'T00:00:00');
    xLabels += `<text x="${cx}" y="${H - 18}" text-anchor="middle">${dt.getDate()}/${dt.getMonth() + 1}</text>`;
  });

  const line = points.length > 1
    ? `<polyline points="${points.join(' ')}" fill="none" stroke="#15803d" stroke-width="3" stroke-linejoin="round"/>`
    : '';
  const dots = points.map(p => { const [cx, cy] = p.split(','); return `<circle cx="${cx}" cy="${cy}" r="4" fill="#15803d"/>`; }).join('');

  container.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(labels.title)}">
      <line class="axis" x1="${padL}" y1="${padT + innerH}" x2="${W - padR}" y2="${padT + innerH}"/>
      <text x="${padL - 6}" y="${padT + 4}" text-anchor="end">${maxCount}</text>
      <text x="${padL - 6}" y="${padT + innerH}" text-anchor="end">0</text>
      <text x="${W - padR + 6}" y="${padT + 4}">100%</text>
      <text x="${W - padR + 6}" y="${padT + innerH}">0%</text>
      ${bars}${line}${dots}${xLabels}
    </svg>
    <div class="flex flex-wrap gap-4 text-sm mt-2 text-stone-600">
      <span><span class="inline-block w-3 h-3 rounded-sm align-middle" style="background:#4ade80"></span> ${esc(labels.healthy)}</span>
      <span><span class="inline-block w-3 h-3 rounded-sm align-middle" style="background:#f87171"></span> ${esc(labels.diseased)}</span>
      <span><span class="inline-block w-4 h-1 align-middle" style="background:#15803d"></span> ${esc(labels.healthy)} %</span>
    </div>`;
};
