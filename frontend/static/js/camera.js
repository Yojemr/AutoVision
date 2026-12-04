/* AutoVision - componente de camara (Rol 4)
   Flujo: activar camara -> capturar -> POST scan-plate -> revisar/corregir -> confirmar -> POST entry.
   Un escaneo NUNCA crea una visita: solo el boton "Confirmar ingreso" lo hace.
   No se guardan ni se registran en consola imagenes ni placas. */
(() => {
  "use strict";
 
  const root = document.getElementById("av-camera");
  if (!root) return;
 
  // ===== Ajusta aqui lo que confirmes en el Swagger del backend (/docs) =====
  const CONTRACT = {
    scanPath: "/api/v1/parking/scan-plate",
    entryPath: "/api/v1/parking/entry",
    imageField: "file",      // nombre del campo multipart de la imagen
    entryBodyKey: "plate",   // clave del JSON que recibe /entry
    bboxFormat: "xyxy",      // "xyxy" = [x1, y1, x2, y2]  |  "xywh" = [x, y, ancho, alto]
    legendKey: "legend",     // dato opcional: texto inferior de la placa
    serviceKey: "service",   // dato opcional: tipo de servicio
  };
  const MAX_WIDTH = 1280;          // se reduce el fotograma antes de enviarlo
  const JPEG_QUALITY = 0.85;
  const LOW_CONFIDENCE = 0.6;      // por debajo se avisa "lectura dudosa"
  const REQUEST_TIMEOUT_MS = 60000; // Render Free puede tardar en arrancar en frio
  const VEHICLE_LABELS = { car: "Automóvil", motorcycle: "Motocicleta", unknown: "No determinado" };
  // ==========================================================================
 
  const $ = (id) => document.getElementById(id);
  const api = (root.dataset.apiBase || "").replace(/\/+$/, "");
  const el = {
    video: $("av-video"), frame: $("av-frame"), crop: $("av-crop"),
    start: $("av-start"), capture: $("av-capture"), retake: $("av-retake"), confirm: $("av-confirm"),
    status: $("av-status"), review: $("av-review"), plate: $("av-plate"),
    vehicle: $("av-vehicle"), confidence: $("av-confidence"), extra: $("av-extra"),
  };
 
  let stream = null;
  let cameraReady = false;
  let busy = false;
 
  const normalizePlate = (value) => String(value).toUpperCase().replace(/[^A-Z0-9]/g, "");
  const clamp = (n, min, max) => Math.min(Math.max(n, min), max);
 
  function setStatus(text, kind = "info") {
    el.status.className = `alert alert-${kind === "info" ? "secondary" : kind}`;
    el.status.textContent = text;
  }
 
  function setBusy(flag) {
    busy = flag;
    el.capture.disabled = flag || !cameraReady;
    el.confirm.disabled = flag;
    el.retake.disabled = flag;
    el.plate.readOnly = flag;
  }
 
  // ---------- Camara ----------
  function cameraErrorText(err) {
    switch (err && err.name) {
      case "NotAllowedError":
        return "Permiso de cámara denegado. Habilítalo en el candado de la barra de direcciones y recarga la página.";
      case "NotFoundError":
        return "No se encontró ninguna cámara en este equipo.";
      case "NotReadableError":
        return "La cámara está en uso por otra aplicación. Ciérrala e intenta de nuevo.";
      default:
        return "No se pudo iniciar la cámara.";
    }
  }
 
  function stopCamera() {
    if (stream) stream.getTracks().forEach((track) => track.stop());
    stream = null;
    cameraReady = false;
    el.video.srcObject = null;
  }
 
  async function startCamera() {
    if (!window.isSecureContext || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setStatus("La cámara solo funciona con HTTPS (o en localhost) y en un navegador compatible.", "danger");
      return;
    }
    try {
      stopCamera();
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      el.video.srcObject = stream;
      await el.video.play().catch(() => {});
      cameraReady = true;
      el.capture.disabled = busy;
      el.start.textContent = "Reiniciar cámara";
      setStatus("Cámara lista. Encuadra la placa y pulsa «Capturar placa».");
    } catch (err) {
      setStatus(cameraErrorText(err), "danger");
    }
  }
 
  // ---------- Red ----------
  const TOKEN_STORAGE_KEY = "autovision-api-token";

  function getAccessToken() {
    try {
      return (sessionStorage.getItem(TOKEN_STORAGE_KEY) || "").trim();
    } catch (_) {
      return "";
    }
  }

  async function request(path, options = {}) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

    const headers = new Headers(options.headers || {});
    headers.set("Accept", "application/json");
    const token = getAccessToken();
    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    try {
      return await fetch(api + path, { ...options, headers, signal: controller.signal });
    } finally {
      clearTimeout(timer);
    }
  }

  async function serverMessage(res) {
    try {
      const body = await res.json();
      if (typeof body.detail === "string") return body.detail;
      if (body.detail && typeof body.detail.message === "string") return body.detail.message;
    } catch (_) { /* respuesta sin JSON */ }
    return null;
  }

  function networkErrorText(err) {
    if (err && err.name === "AbortError") {
      return "El servidor tardó demasiado. Si es el primer uso, puede estar arrancando: intenta de nuevo en un minuto.";
    }
    return "No hay conexión con el servidor. Revisa que el backend esté activo y que CORS permita este origen.";
  }

  function scanErrorText(status, detail) {
    if (status === 401 || status === 403) {
      return detail || "Sesión no autorizada. Inicia acceso con tu token de operador en el panel principal y vuelve a intentarlo.";
    }
    if (detail) return detail;
    if (status === 413) return "La imagen es demasiado grande. Acércate un poco o intenta de nuevo.";
    if (status === 400 || status === 415 || status === 422) {
      return "No se pudo leer la placa. Verifica que se vea completa, con buena luz y sin reflejos, y captura de nuevo.";
    }
    if (status >= 500) return "El servidor tuvo un problema al analizar la imagen. Intenta de nuevo en unos segundos.";
    return `No se pudo analizar la imagen (error ${status}).`;
  }

  // ---------- Captura y lectura ----------
  async function capture() {
    if (busy) return;
    if (!el.video.videoWidth) {
      setStatus("La cámara aún no está lista.", "warning");
      return;
    }
    const scale = Math.min(1, MAX_WIDTH / el.video.videoWidth);
    el.frame.width = Math.round(el.video.videoWidth * scale);
    el.frame.height = Math.round(el.video.videoHeight * scale);
    el.frame.getContext("2d").drawImage(el.video, 0, 0, el.frame.width, el.frame.height);
    const blob = await new Promise((resolve) => el.frame.toBlob(resolve, "image/jpeg", JPEG_QUALITY));
    if (!blob) {
      setStatus("No se pudo capturar la imagen.", "danger");
      return;
    }

    setBusy(true);
    setStatus("Analizando la imagen...");
    try {
      const form = new FormData();
      form.append(CONTRACT.imageField, blob, "captura.jpg");
      const res = await request(CONTRACT.scanPath, { method: "POST", body: form });
      if (!res.ok) {
        setStatus(scanErrorText(res.status, await serverMessage(res)), "danger");
        return;
      }
      showResult(await res.json());
    } catch (err) {
      setStatus(networkErrorText(err), "danger");
    } finally {
      setBusy(false);
    }
  }

  function drawCrop(bbox) {
    let sx = 0, sy = 0, sw = el.frame.width, sh = el.frame.height;
    if (Array.isArray(bbox) && bbox.length === 4 && bbox.every(Number.isFinite)) {
      const [a, b, c, d] = bbox;
      const w = CONTRACT.bboxFormat === "xywh" ? c : c - a;
      const h = CONTRACT.bboxFormat === "xywh" ? d : d - b;
      const x1 = clamp(a, 0, el.frame.width);
      const y1 = clamp(b, 0, el.frame.height);
      const x2 = clamp(a + w, 0, el.frame.width);
      const y2 = clamp(b + h, 0, el.frame.height);
      if (x2 - x1 > 4 && y2 - y1 > 4) {
        sx = x1; sy = y1; sw = x2 - x1; sh = y2 - y1;
      }
    }
    el.crop.width = sw;
    el.crop.height = sh;
    el.crop.getContext("2d").drawImage(el.frame, sx, sy, sw, sh, 0, 0, sw, sh);
  }

  const SERVICE_STATUS_LABELS = {
    public_service_hint: "Indicio de servicio público (estimación visual, no verifica padrón)",
    private_service_hint: "Indicio de servicio particular (estimación visual, no verifica padrón)",
    particular_service_hint: "Indicio de servicio particular (estimación visual, no verifica padrón)",
    official_service_hint: "Indicio de servicio oficial (estimación visual, no verifica padrón)",
    diplomatic_service_hint: "Indicio de servicio diplomático (estimación visual, no verifica padrón)",
    unknown: "No determinado (estimación visual)",
    not_applicable: "No aplica",
  };

  const SERVICE_SOURCE_LABELS = {
    visual_plate_color: "color visual de la placa",
    plate_color: "color visual de la placa",
    legend_ocr: "texto inferior de la placa",
    plate_format: "formato de la placa",
    visual_heuristic: "heurística visual",
  };

  function formatLegend(raw) {
    if (raw === null || raw === undefined) return "No determinado";
    if (typeof raw === "string") return raw.trim() || "No determinado";
    const text = raw.value ?? raw.text ?? raw.label ?? "No determinado";
    return raw.status ? `${text} (${raw.status})` : String(text);
  }

  function formatService(raw) {
    if (!raw || typeof raw !== "object") {
      return typeof raw === "string" && raw.trim() ? raw : "No determinado";
    }
    const statusKey = String(raw.status || "").trim();
    const statusText =
      SERVICE_STATUS_LABELS[statusKey] ||
      (statusKey ? `${statusKey} (estimación visual)` : "No determinado");

    const sourceKey = String(raw.source || "").trim();
    const sourceText = sourceKey
      ? `Procedencia: ${SERVICE_SOURCE_LABELS[sourceKey] || sourceKey} (estimación visual)`
      : "";

    const detailText = typeof raw.detail === "string" ? raw.detail.trim() : "";

    const extraParts = [detailText, sourceText].filter(Boolean);
    return extraParts.length > 0
      ? `${statusText} — ${extraParts.join(" | ")}`
      : statusText;
  }

  function renderExtras(data) {
    el.extra.replaceChildren();
    [
      ["Texto inferior de la placa", formatLegend(data[CONTRACT.legendKey])],
      ["Tipo de servicio", formatService(data[CONTRACT.serviceKey])],
    ].forEach(([label, text]) => {
      const p = document.createElement("p");
      p.className = "mb-1";
      p.textContent = `${label}: ${text}`;
      el.extra.appendChild(p);
    });
  }

 
    function showResult(data) {
    drawCrop(data.bbox);
    el.plate.value = normalizePlate(data.plate || "");
    el.vehicle.textContent = VEHICLE_LABELS[data.vehicle_type] || VEHICLE_LABELS.unknown;
    const confidence = typeof data.confidence === "number" ? data.confidence : null;
    el.confidence.textContent = confidence !== null ? `${Math.round(confidence * 100)} %` : "No disponible";
    renderExtras(data);
    el.review.hidden = false;

    // <-- AQUÍ es donde debes hacer el cambio:
    const needsReview = Boolean(data.needs_review) || (confidence !== null && confidence < LOW_CONFIDENCE);
    if (needsReview) {
      setStatus("Lectura dudosa: revisa o corrige la placa antes de confirmar.", "warning");
    } else {
      setStatus("Placa detectada. Verifica los datos y pulsa «Confirmar ingreso».", "info");
    }
  }


 
  function resetReview() {
    el.review.hidden = true;
    el.retake.hidden = true;
    el.plate.value = "";
    el.extra.replaceChildren();
    el.crop.getContext("2d").clearRect(0, 0, el.crop.width, el.crop.height);
  }
 
  // ---------- Confirmacion del ingreso (unico paso que escribe) ----------
  async function confirmEntry() {
    if (busy) return;
    const plate = normalizePlate(el.plate.value);
    el.plate.value = plate;
    if (!/^[A-Z0-9]{5,7}$/.test(plate)) {
      setStatus("Revisa la placa: debe tener entre 5 y 7 letras o números.", "warning");
      return;
    }
 
    setBusy(true);
    try {
      const res = await request(CONTRACT.entryPath, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ [CONTRACT.entryBodyKey]: plate }),
      });
      if (res.status === 409) {
        setStatus(`La placa ${plate} ya tiene una visita abierta.`, "warning");
        return;
      }
      if (!res.ok) {
        const detail = await serverMessage(res);
        setStatus(detail || `No se pudo registrar el ingreso (error ${res.status}).`, "danger");
        return;
      }
      const visit = await res.json().catch(() => ({}));
      setStatus(`Ingreso registrado: ${plate}.`, "success");
      resetReview();
      // El panel (Rol 3) puede escuchar este evento para refrescar la lista de activos.
      document.dispatchEvent(new CustomEvent("autovision:entry-created", { detail: { plate, visit } }));
    } catch (err) {
      setStatus(networkErrorText(err), "danger");
    } finally {
      setBusy(false);
    }
  }
 
  // ---------- Eventos ----------
  el.start.addEventListener("click", startCamera);
  el.capture.addEventListener("click", capture);
  el.confirm.addEventListener("click", confirmEntry);
  el.retake.addEventListener("click", () => {
    resetReview();
    setStatus("Encuadra la placa y vuelve a capturar.");
  });
  el.plate.addEventListener("input", () => {
    const value = normalizePlate(el.plate.value);
    if (value !== el.plate.value) el.plate.value = value;
  });
  window.addEventListener("pagehide", stopCamera);
})();