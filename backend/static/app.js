/* =========================================================================
   BookStreet Shared Client Script
   Handles CSRF headers, accessible form validation, password toggles,
   native <dialog> confirmations, and live status announcements.
   ========================================================================= */

(function () {
    "use strict";

    function getCsrfToken() {
        const meta = document.querySelector('meta[name="csrf-token"]');
        return meta ? meta.getAttribute("content") : "";
    }

    window.bookStreetFetch = async function (url, options = {}) {
        const headers = new Headers(options.headers || {});
        const token = getCsrfToken();
        if (token && !headers.has("X-CSRF-Token")) {
            headers.set("X-CSRF-Token", token);
        }
        return fetch(url, {
            ...options,
            headers,
        });
    };

    window.showBookStreetStatus = function (containerEl, isSuccess, messageText) {
        if (!containerEl) return;
        containerEl.innerHTML = "";
        const alertDiv = document.createElement("div");
        alertDiv.className = isSuccess ? "alert alert-success" : "alert alert-danger";
        alertDiv.setAttribute("role", isSuccess ? "status" : "alert");
        alertDiv.textContent = (isSuccess ? "✅ " : "❌ ") + messageText;
        containerEl.appendChild(alertDiv);
    };

    function initBookStreetUI() {
        /* -----------------------------------------------------------------
           Polite live-region feedback & :user-invalid ARIA sync
        ----------------------------------------------------------------- */
        const linkError = (el, shown) => {
            const errorId = el.dataset.error;
            if (!errorId) return;
            const ids = (el.getAttribute("aria-describedby") || "")
                .split(/\s+/)
                .filter((id) => id && id !== errorId);
            if (shown) ids.push(errorId);
            if (ids.length) el.setAttribute("aria-describedby", ids.join(" "));
            else el.removeAttribute("aria-describedby");
        };

        const announcer = document.createElement("div");
        announcer.setAttribute("aria-live", "polite");
        announcer.classList.add("visually-hidden");
        document.body.append(announcer);
        let announceTimer;
        let announcedField;

        const spokenText = (node) => {
            const copy = node.cloneNode(true);
            copy.querySelectorAll('[aria-hidden="true"]').forEach((n) => n.remove());
            copy.querySelectorAll('[role="img"][aria-label]').forEach((n) =>
                n.replaceWith(`${n.getAttribute("aria-label")}: `)
            );
            return copy.textContent.replace(/\s+/g, " ").trim();
        };

        const announceError = (el) => {
            const error = document.getElementById(el.dataset.error);
            if (!error) return;
            const label = el.labels?.[0] ? `${spokenText(el.labels[0])}: ` : "";
            clearTimeout(announceTimer);
            announcer.textContent = "";
            announcedField = el;
            announceTimer = setTimeout(() => {
                announcer.textContent = label + spokenText(error);
            }, 500);
        };

        const flagged = new WeakSet();
        const announced = new WeakSet();

        const syncAria = (el, announce = false) => {
            if (!el.matches?.("input, select, textarea")) return;
            let invalid = false;
            try {
                invalid = el.matches(":user-invalid");
            } catch (_err) {
                invalid = el.classList.contains("user-invalid-fallback");
            }

            if (invalid) {
                if (announce && !announced.has(el)) {
                    announceError(el);
                    announced.add(el);
                }
                el.setAttribute("aria-invalid", "true");
                linkError(el, true);
                flagged.add(el);
            } else if (flagged.has(el) || el.getAttribute("aria-invalid") !== "true") {
                el.setAttribute("aria-invalid", "false");
                linkError(el, false);
                flagged.delete(el);
                announced.delete(el);
                if (announcedField === el) {
                    clearTimeout(announceTimer);
                    announcer.textContent = "";
                }
            }
        };

        if (typeof CSS !== "undefined" && !CSS.supports("selector(:user-invalid)")) {
            const dirtyState = new WeakMap();
            const updateState = (input) => {
                const isValid = input.validity.valid;
                input.classList.toggle("user-invalid-fallback", !isValid);
                input.classList.toggle("user-valid-fallback", isValid);
                syncAria(input, !isValid);
            };
            const handleEvent = (event) => {
                const input = event.target;
                if (!input || !input.checkValidity) return;
                if (event.type === "invalid") {
                    dirtyState.set(input, { hasInteracted: true, hasBlurred: true });
                    updateState(input);
                    return;
                }
                if (event.type === "input" || event.type === "change") {
                    const state = dirtyState.get(input) || { hasInteracted: false, hasBlurred: false };
                    state.hasInteracted = true;
                    dirtyState.set(input, state);
                    if (state.hasBlurred) updateState(input);
                } else if (event.type === "blur") {
                    const state = dirtyState.get(input) || { hasInteracted: false, hasBlurred: false };
                    state.hasBlurred = true;
                    dirtyState.set(input, state);
                    if (state.hasInteracted) updateState(input);
                }
            };
            document.addEventListener("blur", handleEvent, true);
            document.addEventListener("input", handleEvent);
            document.addEventListener("change", handleEvent);
            document.addEventListener("invalid", handleEvent, true);
        }

        document
            .querySelectorAll("input, select, textarea")
            .forEach((el) => syncAria(el));

        document.addEventListener("blur", (e) => syncAria(e.target, true), true);
        document.addEventListener("input", (e) => {
            if (e.target.hasAttribute?.("aria-invalid")) syncAria(e.target);
        });
        document.addEventListener("change", (e) => syncAria(e.target, true), true);
        document.addEventListener(
            "invalid",
            (e) => {
                announced.add(e.target);
                syncAria(e.target);
            },
            true
        );
        document.addEventListener(
            "reset",
            (e) => {
                setTimeout(() => {
                    if (!e.target?.elements) return;
                    [...e.target.elements].forEach((el) => syncAria(el));
                });
            },
            true
        );

        /* -----------------------------------------------------------------
           Password visibility toggle buttons
        ----------------------------------------------------------------- */
        document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const targetId = btn.getAttribute("data-toggle-password");
                const input = document.getElementById(targetId);
                if (!input) return;
                const showing = input.type === "text";
                input.type = showing ? "password" : "text";
                btn.setAttribute("aria-pressed", String(!showing));
                btn.setAttribute("aria-label", showing ? "Show password" : "Hide password");
                btn.textContent = showing ? "Show" : "Hide";
            });
        });

        /* -----------------------------------------------------------------
           Native <dialog> light-dismiss fallback & returnValue cleanup
        ----------------------------------------------------------------- */
        const supportsClosedBy = "closedBy" in HTMLDialogElement.prototype;
        document.querySelectorAll("dialog.bs-dialog").forEach((dialog) => {
            dialog.addEventListener("close", () => {
                queueMicrotask(() => {
                    dialog.returnValue = "";
                });
            });

            if (!supportsClosedBy && dialog.getAttribute("closedby") === "any") {
                const outside = (e) => {
                    const r = dialog.getBoundingClientRect();
                    return (
                        e.clientX < r.left ||
                        e.clientX > r.right ||
                        e.clientY < r.top ||
                        e.clientY > r.bottom
                    );
                };
                let pressedOutside = false;
                dialog.addEventListener("pointerdown", (e) => {
                    pressedOutside = outside(e);
                });
                dialog.addEventListener("pointerup", (e) => {
                    if (pressedOutside && outside(e)) {
                        dialog.close("");
                    }
                });
            }
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initBookStreetUI);
    } else {
        initBookStreetUI();
    }
})();
