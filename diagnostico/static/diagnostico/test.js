// El test funciona sin JS (todas las preguntas en una página). Con JS se divide en partes.
// La validación real se repite en el servidor.
document.documentElement.classList.add("js");
(function () {
  const steps = [...document.querySelectorAll("fieldset.step")];
  const prev = document.getElementById("prev"), next = document.getElementById("next");
  const submit = document.getElementById("submit"), bar = document.getElementById("bar");
  const label = document.getElementById("stepLabel"), form = document.getElementById("testForm");
  let i = 0;

  try {
    const saved = JSON.parse(document.getElementById("previous").textContent || "{}");
    Object.entries(saved).forEach(([name, val]) => {
      const el = form.querySelector(`input[name="${name}"][value="${val}"]`);
      if (el) el.checked = true;
    });
  } catch (e) {}

  function missingIn(step) {
    const bad = [...step.querySelectorAll(".q")].filter(q => !q.querySelector("input:checked"));
    step.querySelectorAll(".q").forEach(q => q.classList.toggle("missing", bad.includes(q)));
    return bad;
  }
  function show(n) {
    i = n;
    steps.forEach((s, k) => s.classList.toggle("active", k === i));
    prev.style.visibility = i === 0 ? "hidden" : "visible";
    next.style.display = i === steps.length - 1 ? "none" : "";
    submit.style.display = i === steps.length - 1 ? "inline-block" : "none";
    bar.style.width = ((i + 1) / steps.length * 100) + "%";
    label.textContent = `Parte ${i + 1} de ${steps.length}`;
    window.scrollTo({ top: 0 });
  }
  next.addEventListener("click", () => {
    const bad = missingIn(steps[i]);
    if (bad.length) { bad[0].scrollIntoView({ block: "center" }); return; }
    show(i + 1);
  });
  prev.addEventListener("click", () => show(i - 1));
  form.addEventListener("submit", e => {
    for (let k = 0; k < steps.length; k++) {
      if (missingIn(steps[k]).length) { e.preventDefault(); show(k); return; }
    }
  });
  show(0);
})();
