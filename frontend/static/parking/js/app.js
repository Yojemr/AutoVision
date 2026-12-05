(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
  const api = (document.body.dataset.apiUrl || "").replace(/\/$/, "");
  const imageTypes = new Set(["image/jpeg", "image/png", "image/webp"]);
  const extensionTypes = {jpg:"image/jpeg", jpeg:"image/jpeg", png:"image/png", webp:"image/webp"};
  const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, (character) => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", "\"":"&quot;", "'":"&#39;"})[character]);
  const normalizePlate = (value) => String(value || "").toUpperCase().replace(/[\s-]/g, "");
  const plateLengthValid = (value) => value.length >= 5 && value.length <= 8;
  const formatDuration = (seconds) => {
    const value = Math.max(0, Number(seconds) || 0);
    const hours = Math.floor(value / 3600);
    const minutes = Math.floor((value % 3600) / 60);
    return `${hours} h ${String(minutes).padStart(2, "0")} min`;
  };
  const formatDate = (value) => value
    ? new Intl.DateTimeFormat("es-CO", {dateStyle:"medium", timeStyle:"short", timeZone:"America/Bogota"}).format(new Date(value))
    : "—";
  // Tema del dispositivo con preferencia manual compartida por las tres páginas.
  const themePreference = window.matchMedia("(prefers-color-scheme: dark)");
  const themeColor = $('meta[name="theme-color"]');
  const themeButtons = $$('[data-theme-toggle]');
  const readThemePreference = () => {
    try {
      const saved = localStorage.getItem("autovision-theme");
      return saved === "light" || saved === "dark" ? saved : null;
    } catch { return null; }
  };
  let manualTheme = readThemePreference();
  function applyTheme(theme) {
    const dark = theme === "dark";
    document.documentElement.dataset.theme = theme;
    if (themeColor) themeColor.content = dark ? "#101211" : "#e8e9e4";
    themeButtons.forEach((button) => {
      button.setAttribute("aria-pressed", String(dark));
      button.setAttribute("aria-label", `Cambiar a modo ${dark ? "claro" : "oscuro"}`);
      const icon = $("[data-theme-icon]", button);
      const label = $("[data-theme-label]", button);
      if (icon) icon.textContent = dark ? "☀" : "☾";
      if (label) label.textContent = dark ? "Claro" : "Oscuro";
    });
  }
  applyTheme(manualTheme || (themePreference.matches ? "dark" : "light"));
  themeButtons.forEach((button) => button.addEventListener("click", () => {
    manualTheme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    try { localStorage.setItem("autovision-theme", manualTheme); } catch { /* Se conserva mientras esta página siga abierta. */ }
    applyTheme(manualTheme);
  }));
  themePreference.addEventListener("change", (event) => {
    if (!manualTheme) applyTheme(event.matches ? "dark" : "light");
  });

  // Acceso Bearer solicitado por la API y mantenido únicamente en la pestaña.
  const accessDialog = $("#access-dialog");
  const accessTokenInput = $("#access-token");
  let memoryToken = "";
  let accessPromptPromise = null;
  let resolveAccessPrompt = null;
  function getAccessToken() {
    try { return sessionStorage.getItem("autovision-api-token") || memoryToken; }
    catch { return memoryToken; }
  }
  function saveAccessToken(token) {
    memoryToken = token;
    try { sessionStorage.setItem("autovision-api-token", token); } catch { /* Fallback en memoria. */ }
  }
  function finishAccessPrompt(token) {
    const resolve = resolveAccessPrompt;
    resolveAccessPrompt = null;
    accessPromptPromise = null;
    if (accessDialog?.open) accessDialog.close();
    if (accessTokenInput) accessTokenInput.value = "";
    resolve?.(token);
  }
  function requestAccessToken(message) {
    if (accessPromptPromise) {
      const description = $("#access-description");
      if (description) description.textContent = message;
      return accessPromptPromise;
    }
    if (!accessDialog?.showModal) return Promise.resolve(window.prompt(message));
    const description = $("#access-description");
    if (description) description.textContent = message;
    accessPromptPromise = new Promise((resolve) => { resolveAccessPrompt = resolve; });
    accessDialog.showModal();
    window.setTimeout(() => accessTokenInput?.focus(), 0);
    return accessPromptPromise;
  }
  $("#access-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    const token = accessTokenInput?.value.trim() || "";
    if (!token) { accessTokenInput?.focus(); return; }
    finishAccessPrompt(token);
  });
  $("#access-cancel")?.addEventListener("click", () => finishAccessPrompt(null));
  accessDialog?.addEventListener("cancel", (event) => { event.preventDefault(); finishAccessPrompt(null); });
  accessDialog?.addEventListener("click", (event) => { if (event.target === accessDialog) finishAccessPrompt(null); });

  const apiErrorMessage = async (response, fallback) => {
    let payload = {};
    try { payload = await response.json(); } catch { /* Respuesta sin JSON. */ }
    const detail = payload.detail && typeof payload.detail === "object" ? payload.detail : {};
    const messages = {
      INVALID_IMAGE:"El archivo no es una imagen válida o sus dimensiones no son compatibles.",
      IMAGE_TOO_LARGE:"La imagen supera el tamaño permitido por el servicio.",
      UNSUPPORTED_MEDIA_TYPE:"Usa una imagen JPEG, PNG o WebP.",
      PLATE_NOT_FOUND:"No se detectó una placa. Encuadra un solo vehículo y vuelve a capturar.",
      MULTIPLE_PLATES:"Se detectaron varias placas. Encuadra un solo vehículo y vuelve a intentarlo.",
      OCR_INCONCLUSIVE:"Se detectó una placa, pero no se pudo leer con claridad. Corrige el texto o usa otra imagen.",
      MODELS_NOT_LOADED:"El lector de placas no está disponible en este momento.",
      OCR_UNAVAILABLE:"El lector no pudo procesar esta imagen. Intenta de nuevo más tarde.",
      PLATE_ALREADY_ACTIVE:"Esta placa ya tiene una visita abierta.",
      VISIT_NOT_FOUND:"La visita que intentas cerrar ya no está disponible.",
      INVALID_PLATE:"El formato de la placa no es válido.",
      INVALID_PERIOD:"La fecha final debe ser posterior a la inicial.",
      UNAUTHENTICATED:"La API requiere un token de operador o administrador.",
      INVALID_TOKEN:"El token ingresado no es válido.",
      FORBIDDEN:"Esta consulta requiere permisos de administrador."
    };
    if (response.status === 413) return messages.IMAGE_TOO_LARGE;
    if (response.status === 415) return messages.UNSUPPORTED_MEDIA_TYPE;
    return messages[detail.code] || detail.message || fallback;
  };
  async function apiFetch(path, options = {}, canAskForToken = true) {
    if (!api) throw new Error("No se configuró la dirección del backend.");
    const headers = new Headers(options.headers || {});
    headers.set("Accept", "application/json");
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
    let response;
    try { response = await fetch(`${api}${path}`, {...options, headers}); }
    catch { throw new Error("No se pudo conectar con la API. Verifica que el servicio esté activo y vuelve a intentarlo."); }
    if (canAskForToken && (response.status === 401 || response.status === 403)) {
      const reason = response.status === 403
        ? "Esta función requiere permisos de administrador. Ingresa el token de administrador autorizado."
        : "Ingresa el token de operador o administrador autorizado para continuar.";
      const newToken = (await requestAccessToken(reason))?.trim();
      if (newToken) {
        saveAccessToken(newToken);
        return apiFetch(path, options, false);
      }
    }
    return response;
  }

  // Lista de visitas abiertas, contador del panel y permanencia viva.
  const activeList = $("#active-list");
  let liveTimer = null;
  async function loadActive() {
    if (!activeList && !$("#active-count") && !$("#active-total")) return;
    const refresh = $("#refresh-active");
    if (activeList) activeList.setAttribute("aria-busy", "true");
    if (refresh) { refresh.disabled = true; refresh.setAttribute("aria-busy", "true"); }
    try {
      const response = await apiFetch("/api/v1/parking/active");
      if (!response.ok) throw new Error(await apiErrorMessage(response, "No se pudieron cargar las visitas activas."));
      const visits = await response.json();
      showMessage("#dashboard-active-status", "", "info");
      if ($("#active-count")) $("#active-count").textContent = visits.length;
      if ($("#active-total")) $("#active-total").textContent = `${visits.length} activo${visits.length === 1 ? "" : "s"}`;
      if (activeList) {
        if (!visits.length) {
          activeList.innerHTML = '<div class="empty-state"><span class="empty-icon" aria-hidden="true">◷</span><strong>No hay vehículos dentro</strong><p>Cuando confirmes un ingreso, la visita aparecerá aquí.</p><a class="empty-action" href="/#ingreso">Registrar un ingreso</a></div>';
        } else {
          const renderedAt = Date.now();
          activeList.innerHTML = visits.map((visit) => `<article class="visit-row" data-plate="${escapeHtml(normalizePlate(visit.plate))}" data-duration="${Math.max(0, Number(visit.duration_seconds) || 0)}" data-rendered-at="${renderedAt}"><div class="visit-identity"><div class="visit-plate">${escapeHtml(normalizePlate(visit.plate))}</div><div class="visit-meta"><span>Ingreso ${escapeHtml(formatDate(visit.entry_time))}</span><span class="visit-id">Visita #${Number(visit.id)}</span></div></div><div class="visit-exit"><div class="visit-duration"><small>Permanencia actual</small><span class="live-duration">${formatDuration(visit.duration_seconds)}</span></div><button class="exit-button" type="button" data-exit="${Number(visit.id)}" aria-label="Registrar salida para la placa ${escapeHtml(normalizePlate(visit.plate))}">Registrar salida</button></div></article>`).join("") + '<p class="empty-filter-results" id="no-filter-results" hidden>No hay visitas activas que coincidan con esa placa.</p>';
          filterVisits();
          updateLiveDurations();
        }
      }
    } catch (error) {
      if ($("#active-count")) $("#active-count").textContent = "—";
      if ($("#active-total")) $("#active-total").textContent = "No disponible";
      const statusMessage = /(token|permiso|administrador|autentic)/i.test(error.message)
        ? error.message
        : "No se pudo cargar el conteo de visitas.";
      showMessage("#dashboard-active-status", statusMessage, "error");
      if (activeList) activeList.innerHTML = `<div class="empty-state error-state"><span class="empty-icon" aria-hidden="true">!</span><strong>No se pudo cargar la lista</strong><p>${escapeHtml(error.message)}</p><button class="btn btn-secondary" id="retry-active" type="button">Intentar de nuevo</button></div>`;
    } finally {
      if (activeList) activeList.setAttribute("aria-busy", "false");
      if (refresh) { refresh.disabled = false; refresh.removeAttribute("aria-busy"); }
    }
  }
  function updateLiveDurations() {
    $$(".visit-row[data-duration]").forEach((row) => {
      const elapsed = Math.floor((Date.now() - Number(row.dataset.renderedAt)) / 1000);
      const output = $(".live-duration", row);
      const duration = Number(row.dataset.duration) + elapsed;
      if (output) output.textContent = formatDuration(duration);
    });
  }
  function filterVisits() {
    const query = normalizePlate($("#plate-filter")?.value || "");
    const rows = $$(".visit-row", activeList || document);
    let visible = 0;
    rows.forEach((row) => {
      row.hidden = !row.dataset.plate.includes(query);
      if (!row.hidden) visible += 1;
    });
    const clear = $("#clear-plate-filter");
    if (clear) clear.hidden = !query;
    const count = $("#active-total");
    if (count) count.textContent = query
      ? `${visible} resultado${visible === 1 ? "" : "s"}`
      : `${visible} activo${visible === 1 ? "" : "s"}`;
    const empty = $("#no-filter-results");
    if (empty) empty.hidden = visible > 0;
  }
  async function closeVisit(id, button) {
    if (!Number.isInteger(Number(id)) || Number(id) <= 0) return;
    if (button) button.disabled = true;
    try {
      const response = await apiFetch("/api/v1/parking/exit", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({visit_id:Number(id)})});
      if (!response.ok) throw new Error(await apiErrorMessage(response, "No se pudo registrar la salida."));
      const visit = await response.json();
      if (activeList) {
        activeList.dataset.lastAction = `Salida registrada para ${visit.plate} a las ${formatDate(visit.exit_time)}.`;
        activeList.setAttribute("aria-label", activeList.dataset.lastAction);
      }
      showMessage("#movement-notice", `Salida registrada para ${normalizePlate(visit.plate)}. Duración final: ${formatDuration(visit.duration_seconds)}.`, "success");
      await loadActive();
    } catch (error) {
      showMessage("#movement-notice", error.message, "error");
      if (button) button.disabled = false;
    }
  }
  const exitDialog = $("#exit-dialog");
  let pendingExit = null;
  function requestExitConfirmation(button) {
    const row = button?.closest(".visit-row");
    const plate = row?.dataset.plate || "esta visita";
    pendingExit = {id:button?.dataset.exit, button};
    const plateOutput = $("#exit-confirm-plate");
    if (plateOutput) plateOutput.textContent = normalizePlate(plate);
    if (exitDialog?.showModal) exitDialog.showModal();
    else if (window.confirm(`¿Registrar la salida de ${normalizePlate(plate)}?`)) closeVisit(pendingExit.id, pendingExit.button);
    else pendingExit = null;
  }
  $("#exit-confirm-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    if (!pendingExit) return;
    const action = pendingExit;
    pendingExit = null;
    exitDialog?.close();
    closeVisit(action.id, action.button);
  });
  $("#cancel-exit")?.addEventListener("click", () => { pendingExit = null; exitDialog?.close(); });
  exitDialog?.addEventListener("cancel", () => { pendingExit = null; });
  $("#refresh-active")?.addEventListener("click", loadActive);
  $("#plate-filter")?.addEventListener("input", filterVisits);
  $("#clear-plate-filter")?.addEventListener("click", () => { $("#plate-filter").value = ""; filterVisits(); $("#plate-filter").focus(); });
  activeList?.addEventListener("click", (event) => {
    const exitButton = event.target.closest("[data-exit]");
    if (exitButton) requestExitConfirmation(exitButton);
    if (event.target.closest("#retry-active")) loadActive();
  });

  // Cámara, captura de fotograma y carga/arrastre de una imagen fija.
  const camera = $("#camera");
  const cameraFrame = $("#camera-frame");
  const captureButton = $("#capture-frame");
  const imageInput = $("#image-upload");
  const selectedImage = $("#selected-image");
  const cameraPlaceholder = $("#camera-placeholder");
  const captureResult = $("#capture-result");
  const reviewPlaceholder = $("#review-placeholder");
  const plateInput = $("#plate-text");
  const retakeButton = $("#retake");
  let cameraStream = null;
  let previewUrl = null;
  let reviewImageUrl = null;
  let scanPending = false;
  let entryPending = false;

  function showMessage(selector, message, state = "info") {
    const element = $(selector);
    if (!element) return;
    element.textContent = message;
    element.dataset.state = state;
    element.hidden = !message;
  }
  function releasePreview() {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null;
    if (selectedImage) { selectedImage.removeAttribute("src"); selectedImage.hidden = true; }
    cameraFrame?.classList.remove("has-image");
  }
  function stopCamera() {
    cameraStream?.getTracks().forEach((track) => track.stop());
    cameraStream = null;
    if (camera) { camera.srcObject = null; camera.hidden = true; }
    cameraFrame?.classList.remove("is-live");
    if ($("#enable-camera")) $("#enable-camera").textContent = "Activar cámara";
    if (cameraPlaceholder && !selectedImage?.src) cameraPlaceholder.hidden = false;
    if (captureButton) captureButton.disabled = true;
  }
  function setOriginalPreview(file) {
    releasePreview();
    if (!selectedImage) return;
    previewUrl = URL.createObjectURL(file);
    selectedImage.src = previewUrl;
    selectedImage.hidden = false;
    selectedImage.alt = `Imagen seleccionada: ${file.name}`;
    cameraPlaceholder.hidden = true;
    cameraFrame?.classList.add("has-image");
  }
  function updateScanButtons() {
    const busy = scanPending || entryPending;
    if (captureButton) captureButton.disabled = busy || !cameraStream || !camera?.videoWidth;
    const enableButton = $("#enable-camera");
    const selectButton = $("#select-image");
    if (enableButton) enableButton.disabled = busy;
    if (selectButton) selectButton.disabled = busy;
    if (imageInput) imageInput.disabled = busy;
    if (retakeButton) retakeButton.disabled = entryPending;
  }
  async function enableCamera() {
    if (cameraStream) { stopCamera(); updateScanButtons(); return; }
    if (!navigator.mediaDevices?.getUserMedia) {
      showMessage("#scan-notice", "Este navegador no ofrece acceso a la cámara. Sube una imagen JPEG, PNG o WebP.", "error");
      return;
    }
    try {
      releasePreview();
      cameraStream = await navigator.mediaDevices.getUserMedia({video:{facingMode:{ideal:"environment"}}, audio:false});
      camera.srcObject = cameraStream;
      camera.hidden = false;
      cameraPlaceholder.hidden = true;
      cameraFrame.classList.add("is-live");
      $("#enable-camera").textContent = "Apagar cámara";
      showMessage("#image-file-feedback", "Cámara activa. Encuadra una sola placa y captura el fotograma.", "success");
      await camera.play().catch(() => {});
      updateScanButtons();
    } catch (error) {
      stopCamera();
      const reason = error.name === "NotAllowedError" ? "Permite el acceso a la cámara en el navegador o sube una imagen." : "No se pudo iniciar la cámara. Comprueba que esté disponible o sube una imagen.";
      showMessage("#scan-notice", reason, "error");
      updateScanButtons();
    }
  }
  $("#enable-camera")?.addEventListener("click", enableCamera);
  camera?.addEventListener("loadedmetadata", updateScanButtons);
  camera?.addEventListener("canplay", updateScanButtons);
  $("#select-image")?.addEventListener("click", () => imageInput?.click());

  function normalizeImageFile(file) {
    const extension = file.name.split(".").pop()?.toLowerCase() || "";
    const type = file.type || extensionTypes[extension] || "";
    if (!imageTypes.has(type)) throw new Error("Elige una imagen JPEG, PNG o WebP.");
    if (!file.size) throw new Error("El archivo está vacío. Selecciona otra imagen.");
    return file.type === type ? file : new File([file], file.name, {type, lastModified:file.lastModified});
  }
  function showReviewImage(src, label) {
    const image = $("#plate-preview-image");
    image.src = src;
    image.alt = label;
    $("#plate-preview-caption").textContent = label;
    $("#plate-preview").hidden = false;
  }
  function clearReviewImage() {
    if (reviewImageUrl) URL.revokeObjectURL(reviewImageUrl);
    reviewImageUrl = null;
    $("#plate-preview-image")?.removeAttribute("src");
    const figure = $("#plate-preview");
    if (figure) figure.hidden = true;
  }
  function resetReview(message = "") {
    if (captureResult) captureResult.hidden = true;
    if (reviewPlaceholder) {
      reviewPlaceholder.hidden = false;
      const heading = $("strong", reviewPlaceholder);
      const copy = $("p", reviewPlaceholder);
      if (heading) heading.textContent = message ? "Ingreso confirmado" : "Esperando una captura";
      if (copy) copy.textContent = message || "Después del escaneo podrás revisar el recorte, corregir el texto y consultar el padrón.";
    }
    if (plateInput) plateInput.value = "";
    const plateLabel = $("label[for='plate-text']");
    if (plateLabel) plateLabel.textContent = "Placa leída";
    const plateHint = $("#plate-hint");
    if (plateHint) plateHint.textContent = "Corrige cualquier carácter que no coincida con la placa.";
    if ($("#confirm-entry")) $("#confirm-entry").disabled = true;
    if ($("#check-captured-registry")) $("#check-captured-registry").disabled = true;
    if ($("#scan-registry-result")) { $("#scan-registry-result").hidden = true; $("#scan-registry-result").innerHTML = ""; }
    clearReviewImage();
    if ($("#scan-details")) { $("#scan-details").hidden = true; $("#scan-details").innerHTML = ""; }
    if (!cameraStream) { releasePreview(); if (cameraPlaceholder) cameraPlaceholder.hidden = false; }
    showMessage("#review-notice", message, message ? "success" : "info");
  }
  retakeButton?.addEventListener("click", () => {
    if (!entryPending) resetReview();
  });

  function showManualReview(message, file, source) {
    if (captureResult) captureResult.hidden = false;
    if (reviewPlaceholder) reviewPlaceholder.hidden = true;
    if (plateInput) plateInput.value = "";
    const status = $("#reading-status");
    if (status) { status.dataset.state = "review"; status.textContent = "Sin lectura automática"; }
    const plateLabel = $("label[for='plate-text']");
    if (plateLabel) plateLabel.textContent = "Escribe la placa visible";
    const plateHint = $("#plate-hint");
    if (plateHint) plateHint.textContent = "La lectura automática no fue concluyente. Verifica la imagen y escribe la placa manualmente.";
    reviewImageUrl = URL.createObjectURL(file);
    showReviewImage(reviewImageUrl, source === "camera" ? "Fotograma enviado al escáner" : "Imagen enviada al escáner");
    if ($("#scan-details")) $("#scan-details").hidden = true;
    if ($("#scan-registry-result")) { $("#scan-registry-result").hidden = true; $("#scan-registry-result").innerHTML = ""; }
    showMessage("#review-notice", message, "warning");
    updatePlateActions();
    plateInput?.focus();
  }

  const vehicleNames = {car:"Automóvil", motorcycle:"Motocicleta", truck:"Camión", bus:"Bus", van:"Van", suv:"Camioneta", unknown:"No determinado"};
  function scanDetailsMarkup(scan) {
    const bbox = Array.isArray(scan.bbox) ? scan.bbox.map(Number) : [];
    const cropSize = bbox.length === 4 ? `${Math.max(0, bbox[2] - bbox[0])} × ${Math.max(0, bbox[3] - bbox[1])} px` : "No disponible";
    const legendNames = {determined:"Municipio reconocido", undetermined:"No se pudo determinar el municipio", unreadable:"Texto inferior no legible"};
    const service = scan.service?.status === "public_service_hint" ? "Indicio visual de servicio público" : "Sin determinar visualmente";
    const fields = [
      ["Confianza OCR", `${Math.round((Number(scan.confidence) || 0) * 100)}%`],
      ["Confianza del detector", `${Math.round((Number(scan.detection_confidence) || 0) * 100)}%`],
      ["Tipo de vehículo", vehicleNames[scan.vehicle_type] || "No determinado"],
      ["Texto inferior", scan.legend?.text || "Sin texto legible"],
      ["Municipio", scan.legend?.municipality || "No determinado"],
      ["Estado del texto inferior", legendNames[scan.legend?.status] || "Sin lectura"],
      ["Servicio (estimación visual)", service],
      ["Detalle de servicio", scan.service?.detail || "Sin detalle"],
      ["Tamaño del recorte", cropSize]
    ];
    return fields.map(([label, value]) => `<div><dt>${escapeHtml(label)}</dt><dd>${escapeHtml(value)}</dd></div>`).join("");
  }
  function renderScan(scan) {
    const plateLabel = $("label[for='plate-text']");
    if (plateLabel) plateLabel.textContent = "Placa leída";
    const plateHint = $("#plate-hint");
    if (plateHint) plateHint.textContent = "Corrige cualquier carácter que no coincida con la placa.";
    plateInput.value = normalizePlate(scan.plate || "");
    const needsReview = Boolean(scan.needs_review);
    const status = $("#reading-status");
    status.dataset.state = needsReview ? "review" : "ready";
    status.textContent = needsReview ? "Revisión necesaria" : "Lectura lista";
    if (scan.plate_image) {
      showReviewImage(`data:image/jpeg;base64,${scan.plate_image}`, "Recorte de placa detectado");
    }
    const details = $("#scan-details");
    details.innerHTML = scanDetailsMarkup(scan);
    details.hidden = false;
    const message = needsReview
      ? "El OCR marcó esta lectura como dudosa. Verifica cada carácter antes de confirmar."
      : `Lectura generada con ${Math.round((Number(scan.confidence) || 0) * 100)}% de confianza OCR. Verifica la placa antes de confirmar.`;
    showMessage("#review-notice", message, needsReview ? "warning" : "info");
    captureResult.hidden = false;
    reviewPlaceholder.hidden = true;
    updatePlateActions();
  }
  function updatePlateActions() {
    const validLength = plateLengthValid(normalizePlate(plateInput?.value));
    if (plateInput) plateInput.readOnly = entryPending;
    if ($("#confirm-entry")) $("#confirm-entry").disabled = entryPending || !validLength;
    if ($("#check-captured-registry")) $("#check-captured-registry").disabled = !validLength;
  }
  plateInput?.addEventListener("input", () => {
    plateInput.value = normalizePlate(plateInput.value);
    updatePlateActions();
    const registryOutput = $("#scan-registry-result");
    if (registryOutput) { registryOutput.hidden = true; registryOutput.innerHTML = ""; }
  });

  async function scanImage(sourceFile, source = "upload") {
    if (scanPending || entryPending) return;
    let file;
    try { file = normalizeImageFile(sourceFile); }
    catch (error) { showMessage("#scan-notice", error.message, "error"); return; }
    if (source === "upload") {
      stopCamera();
      resetReview();
      setOriginalPreview(file);
      const feedback = $("#image-file-feedback");
      if (feedback) feedback.textContent = `Imagen seleccionada: ${file.name} · ${Math.max(1, Math.ceil(file.size / 1024))} KB`;
    } else resetReview();
    showMessage("#scan-notice", "Analizando imagen…", "loading");
    scanPending = true;
    updateScanButtons();
    const body = new FormData();
    body.append("file", file, file.name || "captura.jpg");
    try {
      const response = await apiFetch("/api/v1/parking/scan-plate", {method:"POST", body});
      if (!response.ok) {
        let code = "";
        try { code = (await response.clone().json()).detail?.code || ""; } catch { /* El servicio pudo responder sin un código estructurado. */ }
        const error = new Error(await apiErrorMessage(response, "No se pudo leer la placa."));
        error.code = code;
        throw error;
      }
      const scan = await response.json();
      renderScan(scan);
      showMessage("#scan-notice", "Lectura terminada. Revisa el texto y el recorte en el panel de revisión.", "success");
    } catch (error) {
      showMessage("#scan-notice", error.message || "No se pudo analizar la imagen.", "error");
      if (["PLATE_NOT_FOUND", "OCR_INCONCLUSIVE", "MODELS_NOT_LOADED", "OCR_UNAVAILABLE"].includes(error.code)) {
        showManualReview(`${error.message} Puedes revisar la imagen y escribir la placa antes de confirmar.`, file, source);
      }
    } finally {
      scanPending = false;
      updateScanButtons();
    }
  }
  imageInput?.addEventListener("change", () => {
    const file = imageInput.files?.[0];
    imageInput.value = "";
    if (file) scanImage(file, "upload");
  });
  cameraFrame?.addEventListener("dragover", (event) => {
    event.preventDefault();
    if (!scanPending && !entryPending) cameraFrame.classList.add("is-dragging");
  });
  cameraFrame?.addEventListener("dragleave", (event) => {
    if (!cameraFrame.contains(event.relatedTarget)) cameraFrame.classList.remove("is-dragging");
  });
  cameraFrame?.addEventListener("drop", (event) => {
    event.preventDefault(); cameraFrame.classList.remove("is-dragging");
    const file = event.dataTransfer?.files?.[0];
    if (file) scanImage(file, "upload");
  });
  cameraFrame?.addEventListener("keydown", (event) => {
    if (event.target !== cameraFrame || (event.key !== "Enter" && event.key !== " ")) return;
    event.preventDefault(); imageInput?.click();
  });
  captureButton?.addEventListener("click", async () => {
    if (!camera?.videoWidth || !camera?.videoHeight || scanPending || entryPending) return;
    const canvas = document.createElement("canvas");
    canvas.width = camera.videoWidth;
    canvas.height = camera.videoHeight;
    const context = canvas.getContext("2d");
    if (!context) { showMessage("#scan-notice", "No se pudo preparar el fotograma. Vuelve a capturar.", "error"); return; }
    // La cámara trasera no se refleja: el fotograma conserva la orientación real de la placa.
    context.drawImage(camera, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.9));
    if (!blob) { showMessage("#scan-notice", "No se pudo preparar la captura. Intenta de nuevo.", "error"); return; }
    await scanImage(new File([blob], "captura.jpg", {type:"image/jpeg"}), "camera");
  });

  function registryMarkup(data, query) {
    const labels = {registered:"Registrado", not_registered:"No registrado", inactive:"Registro inactivo"};
    const status = data.status || "unknown";
    const text = data.label || labels[status] || "Estado no disponible";
    const person = data.name
      ? `<div class="registry-person"><span>Persona registrada</span><strong>${escapeHtml(data.name)}</strong><span>Relación: ${escapeHtml(data.relationship || "No especificada")}</span>${data.verified_service ? `<span>Servicio verificado: ${escapeHtml(data.verified_service)}</span>` : ""}</div>`
      : "";
    const visitorHint = status === "not_registered" ? "Sigue el procedimiento de visitante definido por el parqueadero." : "La consulta solo informa el estado del registro.";
    return `<div class="registry-result" data-status="${escapeHtml(status)}"><div class="registry-result-heading"><span class="usage-label">Resultado del padrón</span><strong>${escapeHtml(data.plate || query)}</strong></div><div class="registry-state"><span>Estado</span><strong>${escapeHtml(text)}</strong></div>${person}<p class="registry-guidance">${escapeHtml(visitorHint)}</p></div>`;
  }
  async function lookupRegistry(query) {
    const response = await apiFetch("/api/v1/parking/registry/lookup", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({plate:query})});
    if (!response.ok) throw new Error(await apiErrorMessage(response, "No se pudo consultar el padrón."));
    return response.json();
  }
  $("#check-captured-registry")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const output = $("#scan-registry-result");
    const query = normalizePlate(plateInput.value);
    if (!plateLengthValid(query)) return;
    button.disabled = true;
    output.hidden = false;
    output.textContent = "Consultando padrón…";
    try { output.innerHTML = registryMarkup(await lookupRegistry(query), query); }
    catch (error) { output.innerHTML = `<div class="registry-result registry-error"><strong>No se pudo consultar el padrón</strong><p>${escapeHtml(error.message)}</p></div>`; }
    finally { button.disabled = !plateLengthValid(normalizePlate(plateInput.value)); }
  });

  $("#confirm-entry")?.addEventListener("click", async (event) => {
    const button = event.currentTarget;
    const query = normalizePlate(plateInput.value);
    if (entryPending || !plateLengthValid(query)) return;
    entryPending = true;
    updateScanButtons();
    updatePlateActions();
    button.setAttribute("aria-busy", "true");
    try {
      const response = await apiFetch("/api/v1/parking/entry", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({plate:query})});
      if (!response.ok) throw new Error(await apiErrorMessage(response, "No se pudo confirmar el ingreso."));
      const entry = await response.json();
      resetReview(`Ingreso ${entry.id ? `#${entry.id} ` : ""}confirmado para ${entry.plate}. Ya puedes capturar el siguiente vehículo.`);
      showMessage("#scan-notice", "Movimiento registrado correctamente.", "success");
      loadActive();
    } catch (error) {
      showMessage("#review-notice", error.message, "error");
    } finally {
      entryPending = false;
      updateScanButtons();
      updatePlateActions();
      button.removeAttribute("aria-busy");
    }
  });

  // Consulta de uso por placa/rango y consulta del padrón desde la página Consulta.
  function renderLookupError(output, message) {
    output.classList.remove("has-result");
    output.innerHTML = `<div class="lookup-message error-state"><span class="empty-icon" aria-hidden="true">!</span><strong>No se pudo completar la consulta</strong><p>${escapeHtml(message)}</p></div>`;
  }
  const periodToggle = $("#toggle-period-settings");
  const periodMenu = $("#period-panel");
  const periodStart = $("#period-start");
  const periodEnd = $("#period-end");
  const periodSummary = $("#period-summary");
  const periodMonthLabel = $("#period-month-label");
  const periodDays = $("#period-calendar-days");
  const periodHour = $("#period-hour");
  const periodMinute = $("#period-minute");
  const periodValueButtons = $$('[data-period-target]');
  let activePeriodTarget = "start";
  const now = new Date();
  let calendarMonth = new Date(now.getFullYear(), now.getMonth(), 1);
  const padTime = (value) => String(value).padStart(2, "0");
  const dateKey = (year, month, day) => `${year}-${padTime(month + 1)}-${padTime(day)}`;
  const localDateFromKey = (key) => {
    const [year, month, day] = key.split("-").map(Number);
    return new Date(year, month - 1, day);
  };
  function closePeriodMenu() {
    if (!periodMenu || !periodToggle) return;
    periodMenu.hidden = true;
    periodToggle.setAttribute("aria-expanded", "false");
    periodMenu.closest(".period-picker")?.classList.remove("is-open");
  }
  function renderPeriodValues() {
    const formatDateLabel = (value) => {
      if (!value) return "Elegir fecha";
      const [day, time = "00:00"] = value.split("T");
      const date = localDateFromKey(day);
      return `${new Intl.DateTimeFormat("es-CO", {day:"numeric", month:"short", year:"numeric"}).format(date)} · ${time}`;
    };
    $("#period-start-display").textContent = formatDateLabel(periodStart?.value);
    $("#period-end-display").textContent = formatDateLabel(periodEnd?.value);
    if (!periodSummary) return;
    if (periodStart?.value && periodEnd?.value) {
      const startDate = periodStart.value.split("T")[0];
      const endDate = periodEnd.value.split("T")[0];
      const formatShortDate = (key) => new Intl.DateTimeFormat("es-CO", {day:"numeric", month:"short"}).format(localDateFromKey(key));
      periodSummary.textContent = `${formatShortDate(startDate)} – ${formatShortDate(endDate)}`;
    } else if (periodStart?.value) periodSummary.textContent = `Desde ${formatDateLabel(periodStart.value).split(" · ")[0]}`;
    else if (periodEnd?.value) periodSummary.textContent = `Hasta ${formatDateLabel(periodEnd.value).split(" · ")[0]}`;
    else periodSummary.textContent = "Sin fechas";
  }
  function setActivePeriodTarget(target) {
    activePeriodTarget = target;
    periodValueButtons.forEach((button) => {
      const active = button.dataset.periodTarget === target;
      button.classList.toggle("is-active", active);
      button.setAttribute("aria-pressed", String(active));
    });
    const input = target === "start" ? periodStart : periodEnd;
    if (input?.value) calendarMonth = localDateFromKey(input.value.split("T")[0]);
    const time = input?.value.split("T")[1] || (target === "start" ? "00:00" : "23:59");
    if (periodHour) periodHour.value = time.slice(0, 2);
    if (periodMinute) periodMinute.value = time.slice(3, 5);
    renderPeriodCalendar();
  }
  function renderPeriodCalendar() {
    if (!periodMonthLabel || !periodDays) return;
    const year = calendarMonth.getFullYear();
    const month = calendarMonth.getMonth();
    periodMonthLabel.textContent = new Intl.DateTimeFormat("es-CO", {month:"long", year:"numeric"}).format(calendarMonth);
    periodDays.replaceChildren();
    const leadingDays = (new Date(year, month, 1).getDay() + 6) % 7;
    for (let i = 0; i < leadingDays; i += 1) {
      const spacer = document.createElement("span");
      spacer.setAttribute("aria-hidden", "true");
      periodDays.append(spacer);
    }
    const daysInMonth = new Date(year, month + 1, 0).getDate();
    const selectedInput = activePeriodTarget === "start" ? periodStart : periodEnd;
    const selectedKey = selectedInput?.value.split("T")[0];
    const oppositeInput = activePeriodTarget === "start" ? periodEnd : periodStart;
    const oppositeKey = oppositeInput?.value.split("T")[0];
    const todayKey = dateKey(now.getFullYear(), now.getMonth(), now.getDate());
    for (let day = 1; day <= daysInMonth; day += 1) {
      const key = dateKey(year, month, day);
      const button = document.createElement("button");
      button.type = "button";
      button.className = "period-day";
      button.textContent = String(day);
      button.setAttribute("role", "gridcell");
      button.setAttribute("aria-label", new Intl.DateTimeFormat("es-CO", {weekday:"long", day:"numeric", month:"long", year:"numeric"}).format(localDateFromKey(key)));
      button.setAttribute("aria-pressed", String(key === selectedKey));
      if (key === selectedKey) button.classList.add("is-selected");
      if (key === todayKey) button.classList.add("is-today");
      if (oppositeKey && ((activePeriodTarget === "end" && key < oppositeKey) || (activePeriodTarget === "start" && key > oppositeKey))) button.disabled = true;
      button.addEventListener("click", () => {
        const time = `${periodHour?.value || (activePeriodTarget === "start" ? "00" : "23")}:${periodMinute?.value || (activePeriodTarget === "start" ? "00" : "59")}`;
        const value = `${key}T${time}`;
        if (activePeriodTarget === "start" && periodStart) periodStart.value = value;
        if (activePeriodTarget === "end" && periodEnd) periodEnd.value = value;
        renderPeriodValues();
        if (activePeriodTarget === "start" && !periodEnd?.value) setActivePeriodTarget("end");
        else renderPeriodCalendar();
      });
      periodDays.append(button);
    }
  }
  periodToggle?.addEventListener("click", () => {
    if (!periodMenu) return;
    periodMenu.hidden = !periodMenu.hidden;
    periodToggle.setAttribute("aria-expanded", String(!periodMenu.hidden));
    if (!periodMenu.hidden) {
      periodMenu.closest(".period-picker")?.classList.add("is-open");
      setActivePeriodTarget(activePeriodTarget);
    } else {
      periodMenu.closest(".period-picker")?.classList.remove("is-open");
    }
  });
  periodValueButtons.forEach((button) => button.addEventListener("click", () => setActivePeriodTarget(button.dataset.periodTarget)));
  $("#period-month-prev")?.addEventListener("click", () => {
    calendarMonth = new Date(calendarMonth.getFullYear(), calendarMonth.getMonth() - 1, 1);
    renderPeriodCalendar();
  });
  $("#period-month-next")?.addEventListener("click", () => {
    calendarMonth = new Date(calendarMonth.getFullYear(), calendarMonth.getMonth() + 1, 1);
    renderPeriodCalendar();
  });
  const updateActivePeriodTime = () => {
    const input = activePeriodTarget === "start" ? periodStart : periodEnd;
    if (!periodHour?.value || !periodMinute?.value) return;
    const hour = Math.min(23, Math.max(0, Number(periodHour.value)));
    const minute = Math.min(59, Math.max(0, Number(periodMinute.value)));
    periodHour.value = padTime(hour);
    periodMinute.value = padTime(minute);
    if (input?.value) input.value = `${input.value.split("T")[0]}T${padTime(hour)}:${padTime(minute)}`;
    renderPeriodValues();
    renderPeriodCalendar();
  };
  periodHour?.addEventListener("change", updateActivePeriodTime);
  periodMinute?.addEventListener("change", updateActivePeriodTime);
  $("#close-period")?.addEventListener("click", closePeriodMenu);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && periodMenu && !periodMenu.hidden) {
      closePeriodMenu();
      periodToggle?.focus();
    }
  });
  $("#clear-period")?.addEventListener("click", () => {
    if (periodStart) periodStart.value = "";
    if (periodEnd) periodEnd.value = "";
    calendarMonth = new Date(now.getFullYear(), now.getMonth(), 1);
    setActivePeriodTarget("start");
    renderPeriodValues();
  });
  $("#lookup-form")?.addEventListener("submit", async (event) => {
    event.preventDefault();
    const query = normalizePlate($("#lookup-plate").value);
    const output = $("#lookup-result");
    const start = $("#period-start").value;
    const end = $("#period-end").value;
    if (!query) { renderLookupError(output, "Escribe una placa para consultar el historial."); return; }
    if (!plateLengthValid(query)) { renderLookupError(output, "Revisa el formato de la placa e inténtalo otra vez."); return; }
    if (start && end && new Date(end) <= new Date(start)) { renderLookupError(output, "La fecha final debe ser posterior a la fecha inicial."); return; }
    output.classList.remove("has-result");
    output.setAttribute("aria-busy", "true");
    output.innerHTML = '<div class="lookup-message"><span class="loader-mark" aria-hidden="true"></span><strong>Consultando historial…</strong><p>Estamos buscando las visitas de esta placa.</p></div>';
    const params = new URLSearchParams({plate:query});
    if (start) params.set("start", start);
    if (end) params.set("end", end);
    try {
      const response = await apiFetch(`/api/v1/parking/usage?${params}`);
      if (!response.ok) throw new Error(await apiErrorMessage(response, "No se encontró información para esa placa."));
      const data = await response.json();
      const openTime = data.open_visit_seconds == null ? "Sin visita activa" : formatDuration(data.open_visit_seconds);
      output.classList.add("has-result");
      output.innerHTML = `<div class="usage-result"><header class="usage-result-heading"><div><span class="usage-label">Vehículo consultado</span><strong>${escapeHtml(data.plate || query)}</strong></div><div class="usage-period"><span>Periodo consultado</span><strong>${escapeHtml(formatDate(data.period_start))} – ${escapeHtml(formatDate(data.period_end))}</strong></div></header><div class="usage-metrics"><div class="usage-result-stat"><span class="usage-label">Visitas en el periodo</span><strong>${Number(data.visits) || 0}</strong></div><div class="usage-result-stat"><span class="usage-label">Tiempo acumulado en visitas cerradas</span><strong>${formatDuration(data.accumulated_seconds)}</strong></div><div class="usage-result-stat open-time"><span class="usage-label">Permanencia actual</span><strong>${escapeHtml(openTime)}</strong></div></div><p class="usage-note">La permanencia de una visita abierta se informa por separado y no se suma al acumulado.</p></div>`;
    } catch (error) { renderLookupError(output, error.message); }
    finally { output.setAttribute("aria-busy", "false"); }
  });
  $("#registry-lookup")?.addEventListener("click", async () => {
    const query = normalizePlate($("#lookup-plate").value);
    const output = $("#lookup-result");
    if (!query) { renderLookupError(output, "Escribe una placa para consultar el padrón."); return; }
    if (!plateLengthValid(query)) { renderLookupError(output, "Revisa el formato de la placa e inténtalo otra vez."); return; }
    output.classList.remove("has-result");
    output.setAttribute("aria-busy", "true");
    output.innerHTML = '<div class="lookup-message"><span class="loader-mark" aria-hidden="true"></span><strong>Consultando padrón…</strong><p>Verificamos el estado del registro de la placa.</p></div>';
    try {
      output.innerHTML = registryMarkup(await lookupRegistry(query), query);
      output.classList.add("has-result");
    } catch (error) { renderLookupError(output, error.message); }
    finally { output.setAttribute("aria-busy", "false"); }
  });

  // Inicio del panel y limpieza de recursos temporales de cámara/imagen.
  if ($("#current-date")) {
    $("#current-date").textContent = new Intl.DateTimeFormat("es-CO", {weekday:"short", day:"numeric", month:"long", timeZone:"America/Bogota"}).format(new Date());
  }
  if ($("#active-count") || activeList) {
    loadActive();
    if (activeList) liveTimer = window.setInterval(updateLiveDurations, 1000);
  }
  window.addEventListener("pagehide", () => {
    stopCamera();
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    if (liveTimer) window.clearInterval(liveTimer);
  });
})();
