(function () {
  if (typeof Chart === "undefined") return; // si no carga la librería, quedan las barras
  const d = JSON.parse(document.getElementById("chart-data").textContent);
  const css = getComputedStyle(document.documentElement);
  const accent = css.getPropertyValue("--accent").trim(), line = css.getPropertyValue("--line").trim();
  const ink = css.getPropertyValue("--muted").trim();
  new Chart(document.getElementById("radar"), {
    type: "radar",
    data: { labels: d.labels, datasets: [{ label: "Índice (0–100)", data: d.values,
      borderColor: accent, backgroundColor: accent + "33", pointBackgroundColor: accent }] },
    options: {
      plugins: { legend: { display: false } },
      scales: { r: { min: 0, max: 100, ticks: { stepSize: 25, color: ink, backdropColor: "transparent" },
        grid: { color: line }, angleLines: { color: line }, pointLabels: { color: ink, font: { size: 12 } } } }
    }
  });
})();
