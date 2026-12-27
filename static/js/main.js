/**
 * NoteNest – Frontend Interactive Utilities
 */
(function () {
    "use strict";

    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

    /* ----------------------------------------------------------------------
       Toast Notification Helper
       ---------------------------------------------------------------------- */
    function showToast(message, type = "success") {
        const container = document.getElementById("nnToastContainer");
        if (!container || typeof bootstrap === "undefined") return;

        const iconMap = {
            success: "bi-check-circle-fill text-success",
            danger: "bi-exclamation-triangle-fill text-danger",
            info: "bi-info-circle-fill text-primary",
            warning: "bi-exclamation-circle-fill text-warning",
        };
        const toastEl = document.createElement("div");
        toastEl.className = "toast align-items-center border-0 shadow-lg rounded-3 bg-white";
        toastEl.setAttribute("role", "alert");
        toastEl.innerHTML = `
            <div class="d-flex align-items-center p-2 px-3 gap-2">
                <i class="bi ${iconMap[type] || iconMap.info} fs-5"></i>
                <div class="toast-body p-1 small fw-medium text-dark flex-grow-1"></div>
                <button type="button" class="btn-close shadow-none" data-bs-dismiss="toast" aria-label="Close"></button>
            </div>
        `;
        toastEl.querySelector(".toast-body").textContent = message;
        container.appendChild(toastEl);
        const toast = new bootstrap.Toast(toastEl, { delay: 2800 });
        toast.show();
        toastEl.addEventListener("hidden.bs.toast", () => toastEl.remove());
    }

    /* ----------------------------------------------------------------------
       Mobile Sidebar Toggle
       ---------------------------------------------------------------------- */
    const sidebar = document.getElementById("appSidebar");
    const backdrop = document.getElementById("sidebarBackdrop");
    const toggleBtn = document.getElementById("sidebarToggleBtn");
    const closeBtn = document.getElementById("sidebarCloseBtn");

    function setSidebar(open) {
        if (!sidebar || !backdrop) return;
        sidebar.classList.toggle("open", open);
        backdrop.classList.toggle("show", open);
    }

    if (toggleBtn) toggleBtn.addEventListener("click", () => setSidebar(true));
    if (closeBtn) closeBtn.addEventListener("click", () => setSidebar(false));
    if (backdrop) backdrop.addEventListener("click", () => setSidebar(false));

    /* ----------------------------------------------------------------------
       Password Visibility Toggle
       ---------------------------------------------------------------------- */
    document.querySelectorAll(".toggle-password").forEach((btn) => {
        btn.addEventListener("click", () => {
            const targetId = btn.getAttribute("data-target");
            const input = document.getElementById(targetId);
            if (!input) return;
            const isHidden = input.type === "password";
            input.type = isHidden ? "text" : "password";
            const icon = btn.querySelector("i");
            if (icon) {
                icon.className = isHidden ? "bi bi-eye-slash" : "bi bi-eye";
            }
        });
    });

    /* ----------------------------------------------------------------------
       Custom Subject Field Toggle (Upload / Edit pages)
       ---------------------------------------------------------------------- */
    const subjectSelect = document.getElementById("subjectSelect");
    const customWrap = document.getElementById("customSubjectWrap");
    const customInput = document.getElementById("customSubjectInput");

    if (subjectSelect && customWrap) {
        const syncCustom = () => {
            const isCustom = subjectSelect.value === "__custom__";
            customWrap.classList.toggle("d-none", !isCustom);
            if (customInput) customInput.required = isCustom;
        };
        subjectSelect.addEventListener("change", syncCustom);
        syncCustom();
    }

    /* ----------------------------------------------------------------------
       Drag-and-Drop PDF Upload Validator
       ---------------------------------------------------------------------- */
    const dropzone = document.getElementById("pdfDropzone");
    const fileInput = document.getElementById("pdf_file");
    const defaultView = document.getElementById("dropzoneDefault");
    const selectedView = document.getElementById("dropzoneSelected");
    const fileNameEl = document.getElementById("selectedFileName");
    const fileSizeEl = document.getElementById("selectedFileSize");
    const errorEl = document.getElementById("pdfErrorFeedback");

    function formatBytes(bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
        return (bytes / (1024 * 1024)).toFixed(2) + " MB";
    }

    function handleFileSelection(file) {
        if (!dropzone || !errorEl) return;
        const maxMb = parseInt(dropzone.getAttribute("data-max-mb") || "16", 10);
        const maxBytes = maxMb * 1024 * 1024;
        errorEl.textContent = "";
        dropzone.classList.remove("is-invalid");

        if (!file) {
            if (defaultView) defaultView.classList.remove("d-none");
            if (selectedView) selectedView.classList.add("d-none");
            return;
        }

        const isPdfExt = file.name.toLowerCase().endsWith(".pdf");
        if (!isPdfExt) {
            errorEl.textContent = "Invalid file type. Only PDF (.pdf) documents are allowed.";
            dropzone.classList.add("is-invalid");
            if (fileInput) fileInput.value = "";
            if (defaultView) defaultView.classList.remove("d-none");
            if (selectedView) selectedView.classList.add("d-none");
            return;
        }

        if (file.size > maxBytes) {
            errorEl.textContent = `File exceeds the maximum allowed size of ${maxMb} MB.`;
            dropzone.classList.add("is-invalid");
            if (fileInput) fileInput.value = "";
            if (defaultView) defaultView.classList.remove("d-none");
            if (selectedView) selectedView.classList.add("d-none");
            return;
        }

        if (fileNameEl) fileNameEl.textContent = file.name;
        if (fileSizeEl) fileSizeEl.textContent = formatBytes(file.size);
        if (defaultView) defaultView.classList.add("d-none");
        if (selectedView) selectedView.classList.remove("d-none");
    }

    if (dropzone && fileInput) {
        fileInput.addEventListener("change", () => {
            handleFileSelection(fileInput.files && fileInput.files[0]);
        });

        ["dragenter", "dragover"].forEach((evtName) => {
            dropzone.addEventListener(evtName, (e) => {
                e.preventDefault();
                dropzone.classList.add("is-dragover");
            });
        });

        ["dragleave", "drop"].forEach((evtName) => {
            dropzone.addEventListener(evtName, (e) => {
                e.preventDefault();
                dropzone.classList.remove("is-dragover");
            });
        });

        dropzone.addEventListener("drop", (e) => {
            const dt = e.dataTransfer;
            if (dt && dt.files && dt.files.length > 0) {
                fileInput.files = dt.files;
                handleFileSelection(dt.files[0]);
            }
        });
    }

    // Loading state on upload submit
    const uploadForm = document.getElementById("uploadNoteForm");
    const uploadBtn = document.getElementById("uploadSubmitBtn");
    if (uploadForm && uploadBtn) {
        uploadForm.addEventListener("submit", () => {
            if (uploadForm.checkValidity()) {
                uploadBtn.disabled = true;
                uploadBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Uploading PDF...';
            }
        });
    }

    /* ----------------------------------------------------------------------
       AJAX Favorite Toggle
       ---------------------------------------------------------------------- */
    document.querySelectorAll(".js-fav-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
            const url = btn.getAttribute("data-url");
            const noteId = btn.getAttribute("data-note-id");
            const variant = btn.getAttribute("data-variant");
            const removeCard = btn.getAttribute("data-remove-card") === "true";

            if (!url) return;
            btn.disabled = true;

            try {
                const res = await fetch(url, {
                    method: "POST",
                    headers: {
                        "X-Requested-With": "XMLHttpRequest",
                        "X-CSRF-Token": csrfToken,
                        Accept: "application/json",
                    },
                });

                const data = await res.json();
                if (!res.ok || !data.ok) {
                    showToast(data.error || "Please log in to save favorites.", "warning");
                    return;
                }

                // Update count badges across the page
                document.querySelectorAll(`.js-fav-count-${noteId}`).forEach((el) => {
                    el.textContent = data.favorite_count;
                });

                // Update button styling & icon
                const icon = btn.querySelector("i");
                const label = btn.querySelector(".js-fav-label");
                btn.classList.toggle("is-favorited", data.favorited);

                if (icon) {
                    icon.className = data.favorited
                        ? (variant === "button" ? "bi bi-heart-fill me-1" : "bi bi-heart-fill")
                        : (variant === "button" ? "bi bi-heart me-1" : "bi bi-heart");
                }

                if (variant === "button") {
                    btn.classList.toggle("btn-danger", data.favorited);
                    btn.classList.toggle("btn-outline-danger", !data.favorited);
                    if (label) label.textContent = data.favorited ? "Saved" : "Save";
                } else {
                    btn.title = data.favorited ? "Remove from Favorites" : "Save to Favorites";
                }

                if (removeCard && !data.favorited) {
                    const cardWrap = btn.closest(".js-fav-card-wrap");
                    if (cardWrap) {
                        cardWrap.style.transition = "opacity 0.25s ease, transform 0.25s ease";
                        cardWrap.style.opacity = "0";
                        cardWrap.style.transform = "scale(0.95)";
                        setTimeout(() => {
                            cardWrap.remove();
                            const grid = document.getElementById("favoritesGrid");
                            if (grid && grid.children.length === 0) {
                                window.location.reload();
                            }
                        }, 250);
                    }
                }

                showToast(data.message, data.favorited ? "success" : "info");
            } catch (err) {
                showToast("Network error while updating favorite.", "danger");
            } finally {
                btn.disabled = false;
            }
        });
    });

    /* ----------------------------------------------------------------------
       Confirm Modal for Destructive Forms
       ---------------------------------------------------------------------- */
    const modalEl = document.getElementById("confirmActionModal");
    let pendingForm = null;

    if (modalEl && typeof bootstrap !== "undefined") {
        const modal = new bootstrap.Modal(modalEl);
        const bodyEl = document.getElementById("confirmModalBody");
        const proceedBtn = document.getElementById("confirmModalProceed");

        document.querySelectorAll("form[data-confirm]").forEach((form) => {
            form.addEventListener("submit", (e) => {
                e.preventDefault();
                pendingForm = form;
                if (bodyEl) bodyEl.textContent = form.getAttribute("data-confirm");
                modal.show();
            });
        });

        if (proceedBtn) {
            proceedBtn.addEventListener("click", () => {
                if (pendingForm) {
                    const formToSubmit = pendingForm;
                    pendingForm = null;
                    modal.hide();
                    formToSubmit.submit();
                }
            });
        }
    } else {
        document.querySelectorAll("form[data-confirm]").forEach((form) => {
            form.addEventListener("submit", (e) => {
                if (!window.confirm(form.getAttribute("data-confirm"))) {
                    e.preventDefault();
                }
            });
        });
    }

    /* ----------------------------------------------------------------------
       Auto-dismiss non-danger flash alerts
       ---------------------------------------------------------------------- */
    setTimeout(() => {
        document.querySelectorAll(".nn-alert.alert-success, .nn-alert.alert-info").forEach((el) => {
            if (typeof bootstrap !== "undefined") {
                const bsAlert = bootstrap.Alert.getOrCreateInstance(el);
                bsAlert.close();
            }
        });
    }, 5000);
})();
