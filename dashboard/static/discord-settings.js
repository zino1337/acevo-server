// Both admin pages edit the same server setting. The saved URL never returns to the browser.
export function bindDiscordSettings(request) {
  const dialog = document.createElement("dialog");
  dialog.className = "discord-settings-dialog";
  dialog.setAttribute("aria-labelledby", "discord-title");
  dialog.innerHTML = `
    <form>
      <h2 id="discord-title">Discord settings</h2>
      <label class="discord-url">Webhook URL
        <input type="password" name="url" autocomplete="off" spellcheck="false" placeholder="Paste webhook URL" />
      </label>
      <label class="discord-switch">Announce track records
        <input type="checkbox" name="enabled" role="switch" />
      </label>
      <label class="discord-switch">Announce first record
        <input type="checkbox" name="announce_first" role="switch" />
      </label>
      <p role="status"></p>
      <div class="discord-actions"><button type="button">Close</button><button type="submit" disabled>Save</button></div>
    </form>`;
  document.body.append(dialog);
  const form = dialog.querySelector("form");
  const url = form.elements.url;
  const enabled = form.elements.enabled;
  const first = form.elements.announce_first;
  const save = form.querySelector('[type="submit"]');
  const status = form.querySelector('[role="status"]');
  let settings = null;
  let busy = false;
  let opening = 0;

  function update() {
    const destination = Boolean(url.value.trim() || settings?.configured);
    url.disabled = !settings || busy;
    enabled.disabled = !settings || busy || !destination;
    first.disabled = enabled.disabled || !enabled.checked;
    save.disabled =
      !settings ||
      busy ||
      !destination ||
      (!url.value.trim() && enabled.checked === settings.enabled && first.checked === settings.announce_first);
  }
  function show(settingsFromServer) {
    settings = settingsFromServer;
    url.value = "";
    url.placeholder = settings.configured ? "Configured · paste to replace" : "Paste webhook URL";
    enabled.checked = settings.enabled;
    first.checked = settings.announce_first;
  }
  async function send(changes) {
    const id = opening;
    busy = true;
    update();
    try {
      const result = await request(changes);
      if (id !== opening) return;
      if (result?.error) throw new Error(result.error);
      if (typeof result?.configured !== "boolean") throw new Error("Discord settings unavailable.");
      show(result);
      status.textContent = Object.keys(changes).length ? "Saved." : "";
    } catch (error) {
      if (id === opening) status.textContent = error.message || "Could not reach the server.";
    } finally {
      if (id === opening) {
        busy = false;
        update();
      }
    }
  }
  document.getElementById("discord-settings").addEventListener("click", () => {
    opening++;
    settings = null;
    form.reset();
    status.textContent = "";
    url.placeholder = "Paste webhook URL";
    dialog.showModal();
    send({});
  });
  dialog.addEventListener("close", () => {
    opening++;
    settings = null;
    form.reset();
  });
  form.querySelector('[type="button"]').addEventListener("click", () => dialog.close());
  url.addEventListener("input", () => {
    if (!settings?.configured && (enabled.disabled || !url.value.trim())) enabled.checked = Boolean(url.value.trim());
    status.textContent = "";
    update();
  });
  enabled.addEventListener("change", update);
  first.addEventListener("change", update);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    if (save.disabled) return;
    const changes = {};
    if (url.value.trim()) changes.url = url.value.trim();
    if (enabled.checked !== settings.enabled || !settings.configured) changes.enabled = enabled.checked;
    if (first.checked !== settings.announce_first) changes.announce_first = first.checked;
    send(changes);
  });
}
