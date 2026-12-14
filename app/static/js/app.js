// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Progressive enhancement only: the app works without JavaScript
// (native <select> + submit button via <noscript>). This just adds
// auto-submit on filter change and a loading indicator while the next
// page is fetched, to make slow API responses visible to the user.
(function () {
  "use strict";

  // Menú principal en mòbil: calaix lateral accessible (aria-expanded,
  // Escape per tancar, focus atrapat dins el calaix, retorn del focus al
  // botó). En escriptori el botó no es mostra i el menú és una barra fixa.
  function initNav() {
    var toggle = document.querySelector(".nav-toggle");
    var nav = document.getElementById("site-nav");
    var backdrop = document.querySelector(".nav-backdrop");
    var closeBtn = nav ? nav.querySelector(".site-nav__close") : null;
    if (!toggle || !nav) {
      return;
    }
    var mobile = window.matchMedia("(max-width: 960px)");

    function focusables() {
      return Array.prototype.slice.call(nav.querySelectorAll("a[href], button"));
    }

    function open() {
      nav.classList.add("is-open");
      toggle.setAttribute("aria-expanded", "true");
      document.body.classList.add("nav-open");
      if (backdrop) { backdrop.hidden = false; }
      var current = nav.querySelector('[aria-current="page"]') || focusables()[0];
      if (current) { current.focus(); }
    }

    function close(returnFocus) {
      nav.classList.remove("is-open");
      toggle.setAttribute("aria-expanded", "false");
      document.body.classList.remove("nav-open");
      if (backdrop) { backdrop.hidden = true; }
      if (returnFocus) { toggle.focus(); }
    }

    toggle.addEventListener("click", function () {
      if (nav.classList.contains("is-open")) { close(true); } else { open(); }
    });
    if (closeBtn) { closeBtn.addEventListener("click", function () { close(true); }); }
    if (backdrop) { backdrop.addEventListener("click", function () { close(true); }); }

    document.addEventListener("keydown", function (event) {
      if (!nav.classList.contains("is-open")) { return; }
      if (event.key === "Escape") {
        close(true);
      } else if (event.key === "Tab") {
        var items = focusables();
        var first = items[0];
        var last = items[items.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault(); last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault(); first.focus();
        }
      }
    });

    // Si es passa a escriptori amb el calaix obert, es tanca sol.
    mobile.addEventListener("change", function (e) { if (!e.matches) { close(false); } });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initNav();
    var overlay = document.getElementById("loading-overlay");

    function showLoading() {
      if (overlay) {
        overlay.hidden = false;
      }
    }

    document.querySelectorAll("[data-autosubmit]").forEach(function (field) {
      field.addEventListener("change", function () {
        showLoading();
        field.form.submit();
      });
    });

    // El widget de xat (#chat-widget) envia el seu formulari per fetch/AJAX,
    // no per navegació: mai "acaba de carregar" una pàgina nova que faci
    // desaparèixer aquest overlay, així que se n'exclou explícitament —
    // altrament es quedaria tapant tota la web per sempre (vegeu
    // chat-widget.js, que ja mostra el seu propi indicador "Escrivint…").
    document.querySelectorAll("form").forEach(function (form) {
      if (form.closest("#chat-widget")) {
        return;
      }
      form.addEventListener("submit", showLoading);
    });

    document.querySelectorAll(".btn--primary").forEach(function (link) {
      // Els enllaços que s'obren en una pestanya nova (target="_blank") no
      // canvien aquesta pàgina: l'overlay es quedaria visible per sempre.
      if (link.closest("#chat-widget") || link.target === "_blank") {
        return;
      }
      link.addEventListener("click", showLoading);
    });
  });
})();
