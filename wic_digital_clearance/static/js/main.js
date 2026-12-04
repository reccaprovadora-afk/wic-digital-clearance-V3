/* WIC interface interactions: mobile navigation, modals, filters, previews and toasts. */
(() => {
  "use strict";

  const $ = (selector, scope = document) => scope.querySelector(selector);
  const $$ = (selector, scope = document) => Array.from(scope.querySelectorAll(selector));

  const sidebar = $("#appSidebar");
  const overlay = $("#sidebarOverlay");
  const menuButton = $("#mobileMenuButton");

  function closeSidebar() {
    sidebar?.classList.remove("open");
    overlay?.classList.remove("open");
    menuButton?.setAttribute("aria-expanded", "false");
  }
  menuButton?.addEventListener("click", () => {
    const opened = sidebar?.classList.toggle("open");
    overlay?.classList.toggle("open", Boolean(opened));
    menuButton.setAttribute("aria-expanded", String(Boolean(opened)));
  });
  overlay?.addEventListener("click", closeSidebar);

  function openModal(modal) {
    if (!modal) return;
    modal.classList.add("open");
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
    const focusable = $("button, input, select, textarea, a[href]", modal);
    focusable?.focus();
  }
  function closeModal(modal) {
    if (!modal) return;
    modal.classList.remove("open");
    modal.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
  }
  $$("[data-modal-open]").forEach((trigger) => {
    trigger.addEventListener("click", () => openModal(document.getElementById(trigger.dataset.modalOpen)));
  });
  $$("[data-modal-close]").forEach((trigger) => {
    trigger.addEventListener("click", () => closeModal(trigger.closest(".modal-backdrop")));
  });
  $$(".modal-backdrop").forEach((modal) => {
    modal.addEventListener("click", (event) => {
      if (event.target === modal) closeModal(modal);
    });
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      $$(".modal-backdrop.open").forEach(closeModal);
      closeSidebar();
    }
  });

  // Instant client-side table search and column-independent filter controls.
  const filterForm = $("[data-live-filter-form]");
  const filterInputs = filterForm ? $$("[data-filter]", filterForm) : [];
  const searchableRows = $$("[data-search-row]");
  function filterRows() {
    const criteria = {};
    filterInputs.forEach((input) => {
      if (input.value) criteria[input.dataset.filter] = input.value.toLowerCase();
    });
    searchableRows.forEach((row) => {
      const matches = Object.entries(criteria).every(([key, value]) =>
        (row.dataset[key] || "").toLowerCase().includes(value)
      );
      row.hidden = !matches;
    });
  }
  filterInputs.forEach((input) => input.addEventListener("input", filterRows));

  // Split-pane preview modal. Trigger attributes: data-preview-url, data-preview-name.
  const previewModal = $("#filePreviewModal");
  const previewFrame = $("#filePreviewFrame");
  const previewImage = $("#filePreviewImage");
  const previewName = $("#filePreviewName");
  $$("[data-file-preview]").forEach((trigger) => {
    trigger.addEventListener("click", () => {
      const url = trigger.dataset.previewUrl;
      const name = trigger.dataset.previewName || "Requirement preview";
      if (!url || !previewModal) return;
      if (previewFrame) previewFrame.classList.add("hidden");
      if (previewImage) previewImage.classList.add("hidden");
      if (previewName) previewName.textContent = name;
      const ext = name.split(".").pop().toLowerCase();
      if (["jpg", "jpeg", "png"].includes(ext)) {
        if (previewImage) {
          previewImage.src = url;
          previewImage.classList.remove("hidden");
        }
      } else if (previewFrame) {
        previewFrame.src = url;
        previewFrame.classList.remove("hidden");
      }
      openModal(previewModal);
    });
  });

  // Confirm before destructive or irreversible actions.
  $$("[data-confirm]").forEach((formOrButton) => {
    const message = formOrButton.dataset.confirm || "Are you sure you want to continue?";
    const handler = (event) => {
      if (!window.confirm(message)) event.preventDefault();
    };
    if (formOrButton.tagName === "FORM") formOrButton.addEventListener("submit", handler);
    else formOrButton.addEventListener("click", handler);
  });

  // Auto-dismiss flash messages while preserving accessibility for screen readers.
  $$(".toast[data-autohide='true']").forEach((toast) => {
    window.setTimeout(() => {
      toast.style.transition = "opacity .3s ease";
      toast.style.opacity = "0";
      window.setTimeout(() => toast.remove(), 350);
    }, 5500);
  });

  // Update file name labels on file inputs.
  $$("[data-file-label]").forEach((input) => {
    input.addEventListener("change", () => {
      const label = document.getElementById(input.dataset.fileLabel);
      if (label) label.textContent = input.files?.[0]?.name || "No file selected";
    });
  });

  // Print buttons are intentionally simple and work in local browsers.
  $$("[data-print]").forEach((button) => button.addEventListener("click", () => window.print()));
})();
