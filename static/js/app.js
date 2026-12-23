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
      const { value, revision_date: revisionDate } = await response.json();
      button.setAttribute("aria-pressed", value);
      form.elements.value.value = !value;
      const item = form.closest("[data-item]");
      if (form.dataset.toggle === "done") {
        item.classList.toggle("done", value);
        updateProgress(value ? 1 : -1);
      } else if (form.dataset.toggle === "needs_revision") {
        // The server picks or clears the date; show what it decided.
        const slot = item.querySelector("[data-revision]");
        if (slot) {
          const label = document.createElement("span");
          label.className = "revision-date";
          label.textContent = revisionDate ? `Revise ${revisionDate}` : "";
          slot.replaceChildren(label);
        }
      }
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

// Warn before leaving a page with typed but unsaved text.
let unsaved = false;
document.querySelectorAll("form[data-unsaved]").forEach((form) => {
  form.addEventListener("input", () => { unsaved = true; });
  form.addEventListener("submit", () => { unsaved = false; });
});
window.addEventListener("beforeunload", (event) => {
  if (unsaved) event.preventDefault();
});

// Turn book pages with the arrow keys, unless the user is typing.
document.addEventListener("keydown", (event) => {
  if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
  if (event.target.closest("input, textarea, select, pre")) return;
  document.querySelector(`[data-key="${event.key}"]`)?.click();
});
