(() => {
  const themePreference = window.matchMedia("(prefers-color-scheme: dark)");
  const themeColor = document.querySelector('meta[name="theme-color"]');
  const themeButtons = document.querySelectorAll("[data-theme-toggle]");
  const readThemePreference = () => {
    try {
      const savedTheme = localStorage.getItem("autovision-theme");
      return savedTheme === "light" || savedTheme === "dark" ? savedTheme : null;
    } catch { return null; }
  };
  let manualTheme = readThemePreference();
  function applyTheme(theme) {
    const isDark = theme === "dark";
    document.documentElement.dataset.theme = theme;
    if (themeColor) themeColor.content = isDark ? "#20262f" : "#e8ebf1";
    themeButtons.forEach((button) => {
      button.setAttribute("aria-pressed", String(isDark));
      button.setAttribute("aria-label", `Cambiar a modo ${isDark ? "claro" : "oscuro"}`);
      const icon = button.querySelector("[data-theme-icon]");
      const label = button.querySelector("[data-theme-label]");
      if (icon) icon.textContent = isDark ? "☀" : "☾";
      if (label) label.textContent = isDark ? "Claro" : "Oscuro";
    });
  }
  applyTheme(manualTheme || (themePreference.matches ? "dark" : "light"));
  themeButtons.forEach((button) => button.addEventListener("click", () => {
    manualTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("autovision-theme", manualTheme); } catch { /* El tema actual sigue aplicado aunque el almacenamiento esté bloqueado. */ }
    applyTheme(manualTheme);
  }));
  themePreference.addEventListener("change", (event) => {
    if (!manualTheme) applyTheme(event.matches ? "dark" : "light");
  });

  const api = (document.body.dataset.apiUrl || "").replace(/\/$/, "");
  const $ = (selector) => document.querySelector(selector);
  const camera = $("#camera");
  const frame = $("#camera-frame");
  const capture = $("#capture-frame");
  const result = $("#capture-result");
  const plate = $("#plate-text");
  let stream;

  const formatDuration = (seconds) => {
    const value = Math.max(0, Number(seconds) || 0);
    const hours = Math.floor(value / 3600);
    const minutes = Math.floor((value % 3600) / 60);
    return `${hours} h ${String(minutes).padStart(2, "0")} min`;
  };
  const normalizePlate = (value) => value.toUpperCase().replace(/[\s-]/g, "");

  async function loadActive() {
    const list = $("#active-list");
    if (!list) return;
    try {
      const response = await fetch(`${api}/api/v1/parking/active`, {headers: {Accept: "application/json"}});
      if (!response.ok) throw new Error("No fue posible consultar las visitas activas.");
      const visits = await response.json();
      if ($("#connection-state")) $("#connection-state").textContent = "Servicio conectado";
      if ($("#active-count")) $("#active-count").textContent = visits.length;
      if ($("#active-total")) $("#active-total").textContent = `${visits.length} activo${visits.length === 1 ? "" : "s"}`;
      if (!visits.length) {
        list.innerHTML = '<div class="empty-state"><span class="empty-icon" aria-hidden="true">◷</span><strong>No hay vehículos activos</strong><p>Cuando confirmes un ingreso, aparecerá en esta lista.</p></div>';
        return;
      }
      list.innerHTML = visits.map((visit) => `<article class="visit-row" data-plate="${normalizePlate(visit.plate)}"><div><div class="visit-plate">${normalizePlate(visit.plate)}</div><div class="visit-meta">Ingreso: ${new Date(visit.entry_time).toLocaleTimeString("es-CO", {hour:"2-digit", minute:"2-digit"})}</div></div><div><div class="visit-duration"><small>Tiempo actual</small><span>${formatDuration(visit.duration_seconds)}</span></div><button class="exit-button" type="button" data-exit="${Number(visit.id)}">Registrar salida</button></div></article>`).join("");
      filterVisits();
    } catch (error) {
      if ($("#connection-state")) $("#connection-state").textContent = "API no disponible";
      if ($("#active-count")) $("#active-count").textContent = "—";
      list.innerHTML = '<div class="empty-state"><span class="empty-icon" aria-hidden="true">⌁</span><strong>No se pudo cargar la lista</strong><p>Verifica la URL del backend y vuelve a intentarlo.</p></div>';
    }
  }

  async function closeVisit(id) {
    try {
      const response = await fetch(`${api}/api/v1/parking/exit`, {method:"POST", headers:{"Content-Type":"application/json", Accept:"application/json"}, body:JSON.stringify({visit_id:Number(id)})});
      if (!response.ok) throw new Error("No se pudo registrar la salida.");
      await loadActive();
    } catch (error) { alert(error.message); }
  }

  if ($("#current-date")) $("#current-date").textContent = new Intl.DateTimeFormat("es-CO", {weekday:"short", day:"numeric", month:"long", timeZone:"America/Bogota"}).format(new Date());
  $("#enable-camera")?.addEventListener("click", async () => {
    try {
      stream = await navigator.mediaDevices.getUserMedia({video:{facingMode:"environment"}, audio:false});
      camera.srcObject = stream;
      frame.classList.add("is-live");
      capture.disabled = false;
      $("#enable-camera").textContent = "Cámara activa";
    } catch (error) { $("#scan-notice").textContent = "No se pudo acceder a la cámara. Revisa los permisos del navegador."; result.hidden = false; }
  });
  capture?.addEventListener("click", async () => {
    if (!camera.videoWidth) return;
    const canvas = document.createElement("canvas");
    canvas.width = camera.videoWidth; canvas.height = camera.videoHeight;
    canvas.getContext("2d").drawImage(camera, 0, 0);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", .88));
    const data = new FormData(); data.append("file", blob, "capture.jpg");
    result.hidden = false; $("#review-placeholder").hidden = true; $("#scan-notice").textContent = "Enviando captura para lectura…";
    try {
      const response = await fetch(`${api}/api/v1/parking/scan-plate`, {method:"POST", body:data, headers:{Accept:"application/json"}});
      if (!response.ok) throw new Error("No se pudo leer la placa. Ajusta la captura e inténtalo de nuevo.");
      const scan = await response.json();
      plate.value = normalizePlate(scan.plate || "");
      $("#scan-notice").textContent = scan.plate ? `Lectura recibida · Confianza ${Math.round((scan.confidence || 0) * 100)}%. Confirma solo después de revisar.` : "No se detectó una placa. Intenta otra captura.";
    } catch (error) { $("#scan-notice").textContent = error.message; }
  });
  plate?.addEventListener("input", () => { plate.value = normalizePlate(plate.value); $("#confirm-entry").disabled = plate.value.length < 5; });
  $("#retake")?.addEventListener("click", () => { result.hidden = true; $("#review-placeholder").hidden = false; plate.value = ""; $("#confirm-entry").disabled = true; });
  $("#confirm-entry")?.addEventListener("click", async () => {
    const button = $("#confirm-entry"); button.disabled = true;
    try {
      const response = await fetch(`${api}/api/v1/parking/entry`, {method:"POST", headers:{"Content-Type":"application/json", Accept:"application/json"}, body:JSON.stringify({plate:normalizePlate(plate.value)})});
      if (response.status === 409) throw new Error("Esta placa ya tiene una visita activa.");
      if (!response.ok) throw new Error("No se pudo confirmar el ingreso.");
      $("#scan-notice").textContent = "Ingreso confirmado."; result.hidden = true; $("#review-placeholder").hidden = false; plate.value = ""; await loadActive();
    } catch (error) { $("#scan-notice").textContent = error.message; button.disabled = plate.value.length < 5; }
  });
  $("#refresh-active")?.addEventListener("click", loadActive);
  $("#plate-filter")?.addEventListener("input", filterVisits);
  function filterVisits() { const query = normalizePlate($("#plate-filter")?.value || ""); document.querySelectorAll(".visit-row").forEach((row) => {row.hidden = !row.dataset.plate.includes(query);}); }
  $("#lookup-form")?.addEventListener("submit", async (event) => {
    event.preventDefault(); const query = normalizePlate($("#lookup-plate").value); const output = $("#lookup-result");
    if (!query) { output.textContent = "Escribe una placa para consultar."; return; }
    output.classList.remove("has-result");
    output.textContent = "Consultando…";
    try {
      const response = await fetch(`${api}/api/v1/parking/usage?plate=${encodeURIComponent(query)}`, {headers:{Accept:"application/json"}});
      if (!response.ok) throw new Error("No se encontró información para esa placa.");
      const data = await response.json();
      const visits = Number(data.visits) || 0;
      const safePlate = query.replace(/[&<>"']/g, (character) => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", "\"":"&quot;", "'":"&#39;"})[character]);
      output.classList.add("has-result");
      output.innerHTML = `<div class="usage-result"><div class="usage-result-plate"><span class="usage-label">Placa consultada</span><strong>${safePlate}</strong></div><div class="usage-metrics"><div class="usage-result-stat"><span class="usage-label">Visitas</span><strong>${visits}</strong></div><div class="usage-result-stat"><span class="usage-label">Tiempo acumulado</span><strong>${formatDuration(data.accumulated_seconds ?? 0)}</strong></div></div></div>`;
    }
    catch(error) { output.textContent = error.message; }
  });
  $("#active-list")?.addEventListener("click", (event) => {if (event.target.matches("[data-exit]")) closeVisit(event.target.dataset.exit);});
  if ($("#active-list")) loadActive();
  window.addEventListener("pagehide", () => stream?.getTracks().forEach((track) => track.stop()));
})();
