/* ClaimGuard - small helpers (no frameworks) */
(function () {
  "use strict";

  var ALLOWED = ["pdf", "jpg", "jpeg", "png", "doc", "docx", "txt"];
  var MAX_MB = 5;

  function fmtSize(bytes) {
    if (bytes < 1024) return bytes + " B";
    if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
    return (bytes / 1024 / 1024).toFixed(2) + " MB";
  }

  // 1. Show selected file names + size under each file input
  document.querySelectorAll("input[type=file]").forEach(function (input) {
    input.addEventListener("change", function () {
      var info = document.getElementById("info_" + input.name);
      if (!info) return;
      var lines = [], bad = false;
      Array.prototype.forEach.call(input.files, function (f) {
        var ext = (f.name.split(".").pop() || "").toLowerCase();
        var msg = f.name + " (" + fmtSize(f.size) + ")";
        if (ALLOWED.indexOf(ext) === -1) { msg += " - file type not allowed"; bad = true; }
        else if (f.size > MAX_MB * 1024 * 1024) { msg += " - larger than " + MAX_MB + " MB"; bad = true; }
        lines.push(msg);
      });
      info.textContent = lines.length ? "Selected: " + lines.join(", ") : "";
      info.className = "file-info" + (bad ? " bad" : "");
    });
  });

  // 2. Confirm before important actions
  document.querySelectorAll("[data-confirm]").forEach(function (el) {
    el.addEventListener("click", function (e) {
      if (!window.confirm(el.getAttribute("data-confirm"))) e.preventDefault();
    });
  });

  // 3. AI check button - show "please wait"
  var aiForm = document.getElementById("ai-form");
  if (aiForm) {
    aiForm.addEventListener("submit", function () {
      var btn = aiForm.querySelector("button");
      var load = document.getElementById("ai-loading");
      btn.disabled = true;
      btn.textContent = "Analysing...";
      if (load) load.style.display = "inline";
    });
  }

  // 4. Claim amount - live percentage of sum insured
  var amt = document.getElementById("id_claim_amount");
  var hint = document.getElementById("amount-hint");
  if (amt && hint) {
    var sum = parseFloat(hint.getAttribute("data-sum")) || 0;
    var update = function () {
      var v = parseFloat(amt.value) || 0;
      if (!v || !sum) { hint.textContent = ""; return; }
      var pct = (v / sum * 100).toFixed(1);
      hint.textContent = pct + "% of your Sum Insured";
      hint.style.color = v > sum ? "#a23b32" : (pct >= 75 ? "#8a6a12" : "#6f6a5f");
    };
    amt.addEventListener("input", update);
    update();
  }

  // 5. Modal popups (approve / reject)
  function openModal(id) {
    var m = document.getElementById(id);
    if (!m) return;
    m.classList.add("open");
    document.body.classList.add("modal-open");
    var first = m.querySelector("input[type=date], input[type=number], select, textarea");
    if (first) first.focus();
  }
  function closeModals() {
    document.querySelectorAll(".modal-overlay.open").forEach(function (m) { m.classList.remove("open"); });
    document.body.classList.remove("modal-open");
  }
  document.querySelectorAll("[data-modal-open]").forEach(function (btn) {
    btn.addEventListener("click", function () { openModal(btn.getAttribute("data-modal-open")); });
  });
  document.querySelectorAll("[data-modal-close]").forEach(function (btn) {
    btn.addEventListener("click", closeModals);
  });
  document.querySelectorAll(".modal-overlay").forEach(function (o) {
    o.addEventListener("click", function (e) { if (e.target === o) closeModals(); });
  });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeModals(); });

  // Submit button stays disabled until every checklist box is ticked
  document.querySelectorAll(".modal").forEach(function (m) {
    var btn = m.querySelector("[data-needs-ticks]");
    if (!btn) return;
    var boxes = m.querySelectorAll(".checklist input[type=checkbox]");
    var counter = m.querySelector(".tick-count");
    var update = function () {
      var n = 0;
      boxes.forEach(function (b) {
        if (b.checked) n++;
        b.parentNode.classList.toggle("done", b.checked);
      });
      btn.disabled = n !== boxes.length;
      if (counter) counter.textContent = n + " of " + boxes.length + " checked";
    };
    boxes.forEach(function (b) { b.addEventListener("change", update); });
    update();
    m.addEventListener("submit", function () {
      btn.disabled = true;
      btn.textContent = "Please wait...";
    });
  });

  // Common-reason dropdown fills the remarks box
  document.querySelectorAll("select[data-fill]").forEach(function (s) {
    s.addEventListener("change", function () {
      var t = document.getElementById(s.getAttribute("data-fill"));
      if (t && s.value) t.value = s.value;
    });
  });

  // 6. Print buttons
  document.querySelectorAll("[data-print]").forEach(function (el) {
    el.addEventListener("click", function () { window.print(); });
  });
})();
