function openModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.add("open");
}
function closeModal(id) {
  const el = document.getElementById(id);
  if (el) el.classList.remove("open");
}
document.querySelectorAll(".modal-backdrop").forEach(backdrop => {
  backdrop.addEventListener("click", e => {
    if (e.target === backdrop) backdrop.classList.remove("open");
  });
});

// Shared page autosave with a short debounce.
(() => {
  const title = document.getElementById("pageTitle");
  const content = document.getElementById("pageContent");
  if (!title || !content || !window.PAGE_SAVE_URL) return;
  const state = document.getElementById("saveState");
  let timer = null;
  let saving = false;
  let changed = false;
  async function save() {
    if (saving || !changed) return;
    saving = true;
    changed = false;
    state.textContent = "Saving…";
    try {
      const response = await fetch(window.PAGE_SAVE_URL, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({title: title.value, content: content.value})
      });
      if (!response.ok) throw new Error("Save failed");
      const result = await response.json();
      state.textContent = "Saved at " + result.saved_at;
    } catch (err) {
      state.textContent = "Could not save — check your connection";
      changed = true;
    } finally {
      saving = false;
      if (changed) setTimeout(save, 500);
    }
  }
  function schedule() {
    changed = true;
    state.textContent = "Unsaved changes";
    clearTimeout(timer);
    timer = setTimeout(save, 700);
  }
  title.addEventListener("input", schedule);
  content.addEventListener("input", schedule);
  window.addEventListener("beforeunload", e => {
    if (changed || saving) {
      e.preventDefault();
      e.returnValue = "";
    }
  });
})();
