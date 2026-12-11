/**
 * JobTrack – Interactive Frontend Scripts
 * Handles mobile sidebar, modal confirmations, password toggles, live search,
 * inline AJAX status updates, and responsive HTML5 Canvas analytics charts.
 */

(function () {
    "use strict";

    function showToast(message, isError) {
        const container = document.getElementById("toastContainer");
        if (!container) return;

        const toast = document.createElement("div");
        toast.className = "toast" + (isError ? " toast-error" : "");
        toast.textContent = message;
        container.appendChild(toast);

        window.setTimeout(() => {
            toast.remove();
        }, 3200);
    }

    // ------------------------------------------------------------------
    // Mobile Sidebar Drawer
    // ------------------------------------------------------------------
    function initSidebar() {
        const sidebar = document.getElementById("appSidebar");
        const backdrop = document.getElementById("sidebarBackdrop");
        const openBtn = document.getElementById("sidebarOpenBtn");
        const closeBtn = document.getElementById("sidebarCloseBtn");

        if (!sidebar || !backdrop) return;

        function openSidebar() {
            sidebar.classList.add("open");
            backdrop.classList.add("open");
            document.body.style.overflow = "hidden";
        }

        function closeSidebar() {
            sidebar.classList.remove("open");
            backdrop.classList.remove("open");
            document.body.style.overflow = "";
        }

        if (openBtn) openBtn.addEventListener("click", openSidebar);
        if (closeBtn) closeBtn.addEventListener("click", closeSidebar);
        backdrop.addEventListener("click", closeSidebar);

        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && sidebar.classList.contains("open")) {
                closeSidebar();
            }
        });
    }

    // ------------------------------------------------------------------
    // Dismissible Flash Alerts
    // ------------------------------------------------------------------
    function initAlerts() {
        document.querySelectorAll(".alert-close").forEach((btn) => {
            btn.addEventListener("click", () => {
                const alert = btn.closest(".alert");
                if (alert) alert.remove();
            });
        });
    }

    // ------------------------------------------------------------------
    // Password Show / Hide Toggle
    // ------------------------------------------------------------------
    function initPasswordToggles() {
        document.querySelectorAll("[data-toggle-password]").forEach((btn) => {
            btn.addEventListener("click", () => {
                const targetId = btn.getAttribute("data-toggle-password");
                const input = document.getElementById(targetId);
                if (!input) return;

                const isHidden = input.type === "password";
                input.type = isHidden ? "text" : "password";
                btn.textContent = isHidden ? "Hide" : "Show";
                btn.setAttribute("aria-label", isHidden ? "Hide password" : "Show password");
            });
        });
    }

    // ------------------------------------------------------------------
    // Delete Confirmation Modal
    // ------------------------------------------------------------------
    function initDeleteModal() {
        const modal = document.getElementById("deleteModal");
        const cancelBtn = document.getElementById("deleteModalCancel");
        const form = document.getElementById("deleteModalForm");
        const message = document.getElementById("deleteModalMessage");

        if (!modal || !form) return;

        function openModal(url, title) {
            form.action = url;
            message.textContent = title
                ? `Are you sure you want to delete "${title}"? This action cannot be undone.`
                : "Are you sure you want to delete this application? This action cannot be undone.";
            modal.classList.add("open");
            modal.setAttribute("aria-hidden", "false");
        }

        function closeModal() {
            modal.classList.remove("open");
            modal.setAttribute("aria-hidden", "true");
        }

        document.querySelectorAll(".delete-trigger").forEach((trigger) => {
            trigger.addEventListener("click", () => {
                const url = trigger.getAttribute("data-delete-url");
                const title = trigger.getAttribute("data-delete-title");
                if (url) openModal(url, title);
            });
        });

        if (cancelBtn) cancelBtn.addEventListener("click", closeModal);
        modal.addEventListener("click", (event) => {
            if (event.target === modal) closeModal();
        });
        document.addEventListener("keydown", (event) => {
            if (event.key === "Escape" && modal.classList.contains("open")) {
                closeModal();
            }
        });
    }

    // ------------------------------------------------------------------
    // Description Character Counter
    // ------------------------------------------------------------------
    function initCharCounter() {
        const textarea = document.getElementById("job_description");
        const counter = document.getElementById("descCharCounter");
        if (!textarea || !counter) return;

        function update() {
            counter.textContent = `${textarea.value.length} / 5000`;
        }

        textarea.addEventListener("input", update);
        update();
    }

    // ------------------------------------------------------------------
    // Jobs Page: Live Search Filter, Sort Auto-Submit & AJAX Status
    // ------------------------------------------------------------------
    function initJobsToolbar() {
        const searchInput = document.getElementById("jobSearchInput");
        const sortSelect = document.getElementById("jobSortSelect");
        const filterForm = document.getElementById("jobsFilterForm");
        const rows = Array.from(document.querySelectorAll("#jobsTable tbody .job-row"));
        const liveEmpty = document.getElementById("liveSearchEmpty");
        const table = document.getElementById("jobsTable");

        if (sortSelect && filterForm) {
            sortSelect.addEventListener("change", () => {
                filterForm.submit();
            });
        }

        if (searchInput && rows.length > 0) {
            searchInput.addEventListener("input", () => {
                const term = searchInput.value.trim().toLowerCase();
                let visibleCount = 0;

                rows.forEach((row) => {
                    const haystack = row.getAttribute("data-search") || "";
                    const matches = !term || haystack.includes(term);
                    row.classList.toggle("hidden", !matches);
                    if (matches) visibleCount += 1;
                });

                if (liveEmpty && table) {
                    liveEmpty.classList.toggle("hidden", visibleCount > 0);
                    table.classList.toggle("hidden", visibleCount === 0);
                }
            });
        }

        // Inline AJAX status updates
        const csrfMeta = document.querySelector('meta[name="csrf-token"]');
        const csrfToken = csrfMeta ? csrfMeta.getAttribute("content") : "";

        document.querySelectorAll(".status-select").forEach((selectEl) => {
            let previousValue = selectEl.value;

            selectEl.addEventListener("change", async () => {
                const newStatus = selectEl.value;
                const url = selectEl.getAttribute("data-status-url");
                if (!url) return;

                try {
                    const response = await fetch(url, {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json",
                            "X-CSRFToken": csrfToken,
                            "X-Requested-With": "XMLHttpRequest",
                        },
                        body: JSON.stringify({ status: newStatus }),
                    });

                    if (!response.ok) {
                        throw new Error("Request failed");
                    }

                    const data = await response.json();
                    if (!data.ok) {
                        throw new Error(data.error || "Update failed");
                    }

                    selectEl.className = `status-select status-${newStatus.toLowerCase()}`;
                    previousValue = newStatus;
                    showToast(`Status updated to ${newStatus}`);
                } catch (err) {
                    selectEl.value = previousValue;
                    showToast("Could not update status. Please try again.", true);
                }
            });
        });
    }

    // ------------------------------------------------------------------
    // Dashboard Canvas Charts (Zero external CDN dependency)
    // ------------------------------------------------------------------
    function initDashboardCharts() {
        const dataScript = document.getElementById("dashboardChartData");
        const statusCanvas = document.getElementById("statusChart");
        const monthlyCanvas = document.getElementById("monthlyChart");
        if (!dataScript || !statusCanvas || !monthlyCanvas) return;

        let chartData;
        try {
            chartData = JSON.parse(dataScript.textContent);
        } catch (err) {
            return;
        }

        // Floating tooltip element
        let tooltip = document.querySelector(".chart-tooltip");
        if (!tooltip) {
            tooltip = document.createElement("div");
            tooltip.className = "chart-tooltip";
            document.body.appendChild(tooltip);
        }

        function showTip(x, y, text) {
            tooltip.textContent = text;
            tooltip.style.left = `${x + 12}px`;
            tooltip.style.top = `${y - 28}px`;
            tooltip.style.opacity = "1";
        }

        function hideTip() {
            tooltip.style.opacity = "0";
        }

        const statusColors = {
            Applied: "#2563eb",
            Interview: "#7c3aed",
            Selected: "#059669",
            Rejected: "#dc2626",
        };

        // Render legend for doughnut chart
        const legendEl = document.getElementById("statusChartLegend");
        if (legendEl) {
            legendEl.innerHTML = "";
            chartData.status_labels.forEach((label, idx) => {
                const count = chartData.status_counts[idx] || 0;
                const item = document.createElement("div");
                item.className = "legend-item";
                item.innerHTML = `
                    <span class="legend-left">
                        <span class="legend-dot" style="background:${statusColors[label] || "#64748b"}"></span>
                        <span>${label}</span>
                    </span>
                    <span class="legend-count">${count}</span>
                `;
                legendEl.appendChild(item);
            });
        }

        let doughnutSlices = [];
        function drawDoughnut(hoverIndex) {
            const rect = statusCanvas.parentElement.getBoundingClientRect();
            const size = Math.max(180, Math.min(rect.width || 220, 220));
            const dpr = window.devicePixelRatio || 1;
            statusCanvas.width = size * dpr;
            statusCanvas.height = size * dpr;

            const ctx = statusCanvas.getContext("2d");
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            ctx.clearRect(0, 0, size, size);

            const cx = size / 2;
            const cy = size / 2;
            const radius = size * 0.39;
            const innerRadius = radius * 0.62;
            const total = chartData.status_counts.reduce((sum, val) => sum + val, 0);

            doughnutSlices = [];

            if (total === 0) {
                ctx.beginPath();
                ctx.arc(cx, cy, radius, 0, Math.PI * 2);
                ctx.arc(cx, cy, innerRadius, 0, Math.PI * 2, true);
                ctx.fillStyle = "#e2e8f0";
                ctx.fill();
            } else {
                let startAngle = -Math.PI / 2;
                chartData.status_counts.forEach((value, idx) => {
                    if (value <= 0) return;
                    const sliceAngle = (value / total) * Math.PI * 2;
                    const endAngle = startAngle + sliceAngle;
                    const isHovered = hoverIndex === idx;
                    const rOuter = isHovered ? radius + 5 : radius;

                    ctx.beginPath();
                    ctx.arc(cx, cy, rOuter, startAngle, endAngle);
                    ctx.arc(cx, cy, innerRadius, endAngle, startAngle, true);
                    ctx.closePath();
                    ctx.fillStyle = statusColors[chartData.status_labels[idx]] || "#64748b";
                    ctx.fill();

                    doughnutSlices.push({
                        idx,
                        label: chartData.status_labels[idx],
                        value,
                        startAngle,
                        endAngle,
                        cx,
                        cy,
                        innerRadius,
                        outerRadius: rOuter,
                    });

                    startAngle = endAngle;
                });
            }

            // Center text
            ctx.fillStyle = "#0f172a";
            ctx.font = "800 24px Inter, Segoe UI, sans-serif";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(String(total), cx, cy - 7);

            ctx.fillStyle = "#64748b";
            ctx.font = "600 11px Inter, Segoe UI, sans-serif";
            ctx.fillText(total === 1 ? "Application" : "Applications", cx, cy + 14);
        }

        statusCanvas.addEventListener("mousemove", (event) => {
            const rect = statusCanvas.getBoundingClientRect();
            const x = event.clientX - rect.left;
            const y = event.clientY - rect.top;

            let matched = null;
            for (const s of doughnutSlices) {
                const dx = x - s.cx;
                const dy = y - s.cy;
                const dist = Math.hypot(dx, dy);
                if (dist >= s.innerRadius && dist <= s.outerRadius) {
                    let angle = Math.atan2(dy, dx);
                    if (angle < -Math.PI / 2) angle += Math.PI * 2;
                    if (angle >= s.startAngle && angle <= s.endAngle) {
                        matched = s;
                        break;
                    }
                }
            }

            if (matched) {
                drawDoughnut(matched.idx);
                showTip(event.clientX, event.clientY, `${matched.label}: ${matched.value}`);
            } else {
                drawDoughnut(-1);
                hideTip();
            }
        });

        statusCanvas.addEventListener("mouseleave", () => {
            drawDoughnut(-1);
            hideTip();
        });

        let barRects = [];
        function drawBarChart(hoverIndex) {
            const parentRect = monthlyCanvas.parentElement.getBoundingClientRect();
            const width = Math.max(280, parentRect.width || 480);
            const height = 230;
            const dpr = window.devicePixelRatio || 1;

            monthlyCanvas.width = width * dpr;
            monthlyCanvas.height = height * dpr;

            const ctx = monthlyCanvas.getContext("2d");
            ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
            ctx.clearRect(0, 0, width, height);

            const padLeft = 36;
            const padRight = 16;
            const padTop = 20;
            const padBottom = 34;
            const plotW = width - padLeft - padRight;
            const plotH = height - padTop - padBottom;

            const values = chartData.monthly_counts || [];
            const labels = chartData.monthly_labels || [];
            const maxVal = Math.max(4, ...values);

            // Gridlines
            const steps = 4;
            ctx.font = "500 11px Inter, Segoe UI, sans-serif";
            ctx.textAlign = "right";
            ctx.textBaseline = "middle";

            for (let i = 0; i <= steps; i++) {
                const y = padTop + (plotH * i) / steps;
                const gridVal = Math.round(maxVal - (maxVal * i) / steps);

                ctx.beginPath();
                ctx.moveTo(padLeft, y);
                ctx.lineTo(width - padRight, y);
                ctx.strokeStyle = i === steps ? "#cbd5e1" : "#f1f5f9";
                ctx.lineWidth = 1;
                ctx.stroke();

                ctx.fillStyle = "#64748b";
                ctx.fillText(String(gridVal), padLeft - 8, y);
            }

            const slotW = plotW / Math.max(1, labels.length);
            const barW = Math.min(40, slotW * 0.54);
            barRects = [];

            labels.forEach((label, idx) => {
                const val = values[idx] || 0;
                const barH = (val / maxVal) * plotH;
                const x = padLeft + idx * slotW + (slotW - barW) / 2;
                const y = padTop + plotH - barH;

                const grad = ctx.createLinearGradient(x, y, x, padTop + plotH);
                if (hoverIndex === idx) {
                    grad.addColorStop(0, "#6d28d9");
                    grad.addColorStop(1, "#1d4ed8");
                } else {
                    grad.addColorStop(0, "#7c3aed");
                    grad.addColorStop(1, "#2563eb");
                }

                // Rounded top bar
                if (barH > 0) {
                    const r = Math.min(6, barW / 2, barH);
                    ctx.beginPath();
                    ctx.moveTo(x, padTop + plotH);
                    ctx.lineTo(x, y + r);
                    ctx.quadraticCurveTo(x, y, x + r, y);
                    ctx.lineTo(x + barW - r, y);
                    ctx.quadraticCurveTo(x + barW, y, x + barW, y + r);
                    ctx.lineTo(x + barW, padTop + plotH);
                    ctx.closePath();
                    ctx.fillStyle = grad;
                    ctx.fill();
                } else {
                    ctx.fillStyle = "#cbd5e1";
                    ctx.fillRect(x, padTop + plotH - 2, barW, 2);
                }

                // X-axis label
                ctx.fillStyle = "#475569";
                ctx.font = "600 11px Inter, Segoe UI, sans-serif";
                ctx.textAlign = "center";
                ctx.textBaseline = "top";
                ctx.fillText(label.split(" ")[0], x + barW / 2, padTop + plotH + 10);

                barRects.push({
                    idx,
                    label,
                    val,
                    x,
                    y: padTop,
                    w: barW,
                    h: plotH,
                });
            });
        }

        monthlyCanvas.addEventListener("mousemove", (event) => {
            const rect = monthlyCanvas.getBoundingClientRect();
            const x = event.clientX - rect.left;
            const y = event.clientY - rect.top;

            const hit = barRects.find((b) => x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h);
            if (hit) {
                drawBarChart(hit.idx);
                showTip(
                    event.clientX,
                    event.clientY,
                    `${hit.label}: ${hit.val} application${hit.val === 1 ? "" : "s"}`
                );
            } else {
                drawBarChart(-1);
                hideTip();
            }
        });

        monthlyCanvas.addEventListener("mouseleave", () => {
            drawBarChart(-1);
            hideTip();
        });

        drawDoughnut(-1);
        drawBarChart(-1);

        window.addEventListener("resize", () => {
            drawDoughnut(-1);
            drawBarChart(-1);
        });
    }

    document.addEventListener("DOMContentLoaded", () => {
        initSidebar();
        initAlerts();
        initPasswordToggles();
        initDeleteModal();
        initCharCounter();
        initJobsToolbar();
        initDashboardCharts();
    });
})();
