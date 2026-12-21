const fileInput = document.getElementById("file-input");
const dropzone = document.getElementById("dropzone");
const fileTitle = document.getElementById("file-title");
const fileSubtitle = document.getElementById("file-subtitle");
const processButton = document.getElementById("process-button");
const processLabel = document.getElementById("process-label");
const removeButton = document.getElementById("remove-button");
const statusBox = document.getElementById("status");
const resultBox = document.getElementById("result");
const downloadLink = document.getElementById("download-link");
const statsBox = document.getElementById("stats");
let selectedFile = null;
let currentUrl = null;

function setStep(step, processing = false) {
  ["upload", "process", "download"].forEach((name, index) => {
    const element = document.getElementById(`step-${name}`);
    element.classList.remove("active", "done");
    if (index + 1 < step || (step === 3 && index < 3)) element.classList.add("done");
    if (index + 1 === step) element.classList.add("active");
  });
  if (processing) document.getElementById("step-process").classList.add("active");
}

function showStatus(message, kind) {
  statusBox.hidden = false;
  statusBox.className = `status ${kind}`;
  statusBox.textContent = message;
}

function clearResult() {
  if (currentUrl) URL.revokeObjectURL(currentUrl);
  currentUrl = null;
  resultBox.hidden = true;
  statusBox.hidden = true;
  statsBox.innerHTML = "";
  setStep(selectedFile ? 1 : 1);
}

function setFile(file) {
  clearResult();
  selectedFile = null;
  if (!file) {
    fileTitle.textContent = "Choose a PDF to upload";
    fileSubtitle.textContent = "Click to browse your computer, or drag and drop a PDF here";
    dropzone.classList.remove("has-file");
    processButton.disabled = true;
    removeButton.hidden = true;
    return;
  }
  if (!file.name.toLowerCase().endsWith(".pdf")) {
    showStatus("Please select a PDF file.", "error");
    fileInput.value = "";
    return;
  }
  selectedFile = file;
  fileTitle.textContent = file.name;
  fileSubtitle.textContent = `${(file.size / 1048576).toFixed(2)} MB · Click to replace file`;
  dropzone.classList.add("has-file");
  processButton.disabled = false;
  removeButton.hidden = false;
  setStep(1);
}

dropzone.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => setFile(fileInput.files?.[0] || null));
removeButton.addEventListener("click", () => {
  fileInput.value = "";
  setFile(null);
});

["dragenter", "dragover"].forEach(type => dropzone.addEventListener(type, event => {
  event.preventDefault();
  dropzone.classList.add("drag");
}));
["dragleave", "drop"].forEach(type => dropzone.addEventListener(type, event => {
  event.preventDefault();
  dropzone.classList.remove("drag");
}));
dropzone.addEventListener("drop", event => {
  const file = event.dataTransfer?.files?.[0];
  if (file) setFile(file);
});

processButton.addEventListener("click", async () => {
  if (!selectedFile) return;
  processButton.disabled = true;
  removeButton.disabled = true;
  processLabel.innerHTML = '<span class="spinner"></span>Processing PDF…';
  resultBox.hidden = true;
  showStatus("Reading accessibility tags and normalizing ActualText in Span tags…", "processing");
  setStep(2, true);

  const data = new FormData();
  data.append("file", selectedFile);

  try {
    const response = await fetch("/api/normalize-span-spaces", { method: "POST", body: data });
    if (!response.ok) {
      let message = `Processing failed (${response.status}).`;
      try {
        const body = await response.json();
        if (body.detail) message = body.detail;
      } catch {}
      throw new Error(message);
    }
    const blob = await response.blob();
    if (!blob.size) throw new Error("The server returned an empty PDF.");
    if (currentUrl) URL.revokeObjectURL(currentUrl);
    currentUrl = URL.createObjectURL(blob);
    const base = selectedFile.name.replace(/\.pdf$/i, "");
    downloadLink.href = currentUrl;
    downloadLink.download = `${base}_normalized.pdf`;

    const headers = response.headers;
    const items = [
      ["Span elements inspected", headers.get("X-Spans-Inspected") ?? "—"],
      ["Span items updated", headers.get("X-Spans-Updated") ?? "—"],
      ["Malformed PDF text strings repaired", headers.get("X-Spans-Reencoded") ?? "—"],
      ["Already compliant", headers.get("X-Already-Compliant") ?? "—"],
      ["Empty ActualText", headers.get("X-Empty-Spans") ?? "—"],
      ["Missing ActualText", headers.get("X-Missing-ActualText") ?? "—"],
      ["Unreadable ActualText", headers.get("X-Unreadable-ActualText") ?? "—"],
      ["Verification failures", headers.get("X-Verification-Failures") ?? "—"]
    ];
    statsBox.innerHTML = items.map(([label, value]) =>
      `<div class="stat"><b>${escapeHtml(value)}</b><span>${escapeHtml(label)}</span></div>`
    ).join("");

    // Show the exact page, MCID, and ActualText value changed for each Span.
    const encodedChanges = headers.get("X-Span-Changes");
    const changeDetails = document.getElementById("change-details");
    const changeList = document.getElementById("change-list");
    changeList.innerHTML = "";
    let changes = [];
    if (encodedChanges) {
      try {
        const binary = atob(encodedChanges);
        const bytes = Uint8Array.from(binary, ch => ch.charCodeAt(0));
        changes = JSON.parse(new TextDecoder().decode(bytes));
      } catch {
        changes = [];
      }
    }
    if (changes.length) {
      changeDetails.hidden = false;
      changeList.innerHTML = changes.map(item => `
        <article class="change-item">
          <div class="change-meta">Span #${escapeHtml(item.span_index)} · Page ${escapeHtml(item.page)} · MCID ${escapeHtml((item.mcids || [item.mcid]).filter(Boolean).join(", ") || "—")}</div>
          <div class="change-before"><b>Before:</b> <code>${escapeHtml(JSON.stringify(item.before))}</code></div>
          <div class="change-after"><b>After:</b> <code>${escapeHtml(JSON.stringify(item.after))}</code></div>
        </article>
      `).join("");
    } else {
      changeDetails.hidden = true;
    }
    statusBox.hidden = true;
    resultBox.hidden = false;
    setStep(3);
  } catch (error) {
    showStatus(error instanceof Error ? error.message : "Unexpected processing error.", "error");
    setStep(1);
  } finally {
    processButton.disabled = !selectedFile;
    removeButton.disabled = false;
    processLabel.textContent = "Process PDF";
  }
});

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, char => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  })[char]);
}
