(async function () {
  const url = JSON.parse(document.getElementById("api-url").textContent);
  const $ = id => document.getElementById(id);
  let data;
  try {
    const r = await fetch(url + "?limite=20", { credentials: "same-origin", headers: { Accept: "application/json" } });
    if (!r.ok) throw new Error(r.status);
    data = await r.json();
  } catch (e) { $("errorbox").hidden = false; return; }
  if (typeof Chart === "undefined") return;

  const css = getComputedStyle(document.documentElement);
  const muted = css.getPropertyValue("--muted").trim(), line = css.getPropertyValue("--line").trim();
  const accent = css.getPropertyValue("--accent").trim();
  const color = i => `hsl(${(i * 47) % 360}, 65%, 52%)`;

  if (!data.assessments.length && !data.attempts.length) $("empty").hidden = false;

  if (data.assessments.length) {
    new Chart($("lineAssess"), { type: "line", data: {
      labels: data.assessments.map(a => a.date),
      datasets: data.intelligences.map((it, i) => ({
        label: it.name, data: data.assessments.map(a => a.scores[it.code] ?? null),
        borderColor: color(i), backgroundColor: color(i), spanGaps: false, tension: .2 }))
    }, options: { scales: { y: { min: 0, max: 100, ticks: { color: muted }, grid: { color: line } },
      x: { ticks: { color: muted }, grid: { color: line } } },
      plugins: { legend: { labels: { color: muted } } } } });
  } else { $("noAssess").hidden = false; $("lineAssess").parentElement.hidden = true; }

  if (data.attempts.length) {
    new Chart($("barAttempts"), { type: "bar", data: {
      labels: data.attempts.map(a => a.activity + " · " + a.date),
      datasets: [{ label: "Aciertos (%)", data: data.attempts.map(a => a.score), backgroundColor: accent }]
    }, options: { scales: { y: { min: 0, max: 100, ticks: { color: muted }, grid: { color: line } },
      x: { ticks: { color: muted }, grid: { color: line } } }, plugins: { legend: { display: false } } } });
  } else { $("noAttempts").hidden = false; $("barAttempts").parentElement.hidden = true; }
})();
