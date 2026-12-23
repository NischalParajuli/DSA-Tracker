// Tick items off without reloading the page.
document.querySelectorAll("form[data-toggle]").forEach((form) => {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const button = form.querySelector("button");
    button.disabled = true;
    try {
      const response = await fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Requested-With": "fetch" },
      });
      if (!response.ok || response.redirected) throw new Error("Save failed");
      const { done } = await response.json();
      button.setAttribute("aria-pressed", done);
      form.elements.done.value = !done;
      form.closest("li").classList.toggle("done", done);
      updateProgress(done ? 1 : -1);
    } catch {
      // Session expired or server unreachable: reload to show the real state.
      window.location.reload();
    } finally {
      button.disabled = false;
    }
  });
});

function updateProgress(change) {
  const box = document.querySelector("[data-progress]");
  if (!box) return;
  const total = Number(box.dataset.total);
  const done = Number(box.dataset.done) + change;
  const percent = total ? Math.round((done * 100) / total) : 0;
  box.dataset.done = done;
  box.querySelector("[data-progress-done]").textContent = done;
  box.querySelector("[data-progress-percent]").textContent = percent;
  box.querySelector("progress").value = percent;
}

document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (event) => {
    if (!window.confirm(form.dataset.confirm)) event.preventDefault();
  });
});

document.querySelectorAll("[data-autosubmit]").forEach((field) => {
  field.addEventListener("change", () => field.form.submit());
});
