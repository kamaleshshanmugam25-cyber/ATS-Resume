document.addEventListener("DOMContentLoaded", function () {
  // Mobile sidebar toggle
  const sidebar = document.getElementById("atsSidebar");
  const backdrop = document.getElementById("atsSidebarBackdrop");
  const toggleBtn = document.getElementById("sidebarToggleBtn");

  function closeSidebar() {
    if (sidebar) sidebar.classList.remove("open");
    if (backdrop) backdrop.classList.remove("open");
  }

  if (toggleBtn && sidebar && backdrop) {
    toggleBtn.addEventListener("click", function () {
      sidebar.classList.toggle("open");
      backdrop.classList.toggle("open");
    });
    backdrop.addEventListener("click", closeSidebar);
  }

  // CSRF helper for AJAX requests
  window.getCSRFToken = function () {
    const meta = document.querySelector('meta[name="csrf-token"]');
    if (meta) return meta.getAttribute("content");
    const match = document.cookie.match(/csrftoken=([^;]+)/);
    return match ? match[1] : "";
  };

  const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Staggered reveal for cards and sections
  const staggerItems = document.querySelectorAll(".ats-stagger-item");
  if (staggerItems.length) {
    if (prefersReducedMotion || !("IntersectionObserver" in window)) {
      staggerItems.forEach(el => el.classList.add("is-visible"));
    } else {
      const observer = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (entry.isIntersecting) {
              const delay = entry.target.dataset.delay || "0";
              entry.target.style.transitionDelay = `${delay}ms`;
              entry.target.classList.add("is-visible");
              observer.unobserve(entry.target);
            }
          });
        },
        { threshold: 0.05 }
      );
      staggerItems.forEach((el, idx) => {
        if (!el.dataset.delay) {
          el.dataset.delay = String(Math.min(idx * 45, 280));
        }
        observer.observe(el);
      });
    }
  }

  // Animated KPI Count-up
  const countUpEls = document.querySelectorAll("[data-countup]");
  countUpEls.forEach(el => {
    const raw = el.getAttribute("data-countup");
    const target = parseFloat(raw);
    if (isNaN(target) || prefersReducedMotion) return;
    const isFloat = raw.includes(".");
    const duration = 550;
    const start = performance.now();

    function step(now) {
      const progress = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = target * eased;
      el.textContent = isFloat ? current.toFixed(1) : Math.round(current).toString();
      if (progress < 1) {
        requestAnimationFrame(step);
      } else {
        el.textContent = isFloat ? target.toFixed(1) : String(target);
      }
    }
    requestAnimationFrame(step);
  });

  // Animated Progress Bars
  const progressBars = document.querySelectorAll(".ats-progress-fill[data-width]");
  if (progressBars.length) {
    requestAnimationFrame(() => {
      progressBars.forEach(bar => {
        bar.style.width = `${bar.getAttribute("data-width")}%`;
      });
    });
  }

  // Password visibility toggles
  document.querySelectorAll("[data-toggle-password]").forEach(btn => {
    btn.addEventListener("click", function () {
      const targetId = btn.getAttribute("data-toggle-password");
      const input = document.getElementById(targetId);
      if (!input) return;
      const isPassword = input.type === "password";
      input.type = isPassword ? "text" : "password";
      const icon = btn.querySelector("i");
      if (icon) {
        icon.className = isPassword ? "bi bi-eye-slash" : "bi bi-eye";
      }
    });
  });

  // Auto-dismiss transient alerts after 6s
  document.querySelectorAll(".alert.alert-dismissible[data-autohide='true']").forEach(alertEl => {
    setTimeout(() => {
      try {
        const bsAlert = bootstrap.Alert.getOrCreateInstance(alertEl);
        bsAlert.close();
      } catch (_) {}
    }, 6000);
  });
});
