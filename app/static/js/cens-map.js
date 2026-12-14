// SPDX-FileCopyrightText: 2026 Ajuntament de Rubí
// SPDX-License-Identifier: EUPL-1.2
// Pestanya «Mapa» de l'apartat Cens.
//
// Disseny:
// - Cada col·legi és un PUNT del mateix tamany i color, ben visible (cercle
//   granat amb vora blanca i ombra), clavat exactament a la seva ubicació.
// - Sota cada punt hi ha un DIFUMINAT (degradat radial) el color i la
//   intensitat del qual depenen del cens del col·legi: de vermell clar i
//   transparent (pocs electors) a granat intens (molts). Junts fan l'efecte de
//   mapa de calor sense tapar el mapa ni amagar on és el col·legi.
// - Zoom amb la roda del rató, doble clic, botons + / − i, en mòbil, pessic
//   amb dos dits. Botó de pantalla completa (útil sobretot en mòbil) i botó
//   per tornar a centrar el mapa.
// - Els punts són focusables amb el teclat (Tab) i obren el detall amb Enter.
// - A partir del zoom 16 es mostra el nom de cada col·legi al costat del punt.
//
// Biblioteca: Leaflet (static/vendor/leaflet, sense CDN). Capa de fons:
// CENS_MAPA_TILES_URL (per defecte OpenStreetMap). Dades: <script
// id="cens-map-data">, amb coordenades extretes de COL_LEGI_URL.
// El cercador (#cens-search) filtra els punts i el que s'exporta.
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    var mapEl = document.getElementById("cens-map");
    var dataEl = document.getElementById("cens-map-data");
    var block = document.querySelector(".cens-map-block");
    if (!mapEl || !dataEl || typeof L === "undefined") {
      return;
    }

    var points = [];
    try {
      points = JSON.parse(dataEl.textContent) || [];
    } catch (e) {
      points = [];
    }
    if (!points.length) {
      return;
    }

    function fmt(n) { return Number(n).toLocaleString("ca-ES"); }

    function esc(text) {
      return String(text == null ? "" : text).replace(/[&<>"']/g, function (ch) {
        return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
      });
    }

    function stripAccents(text) {
      return text.normalize("NFD").replace(new RegExp("[\\u0300-\\u036f]", "g"), "").toLowerCase();
    }

    // Diverses entrades d'un mateix centre amb la mateixa ubicació → un sol punt.
    var groups = {};
    points.forEach(function (p) {
      var key = p.lat.toFixed(6) + "," + p.lng.toFixed(6);
      if (!groups[key]) {
        groups[key] = { lat: p.lat, lng: p.lng, cens: 0, items: [] };
      }
      groups[key].cens += p.cens;
      groups[key].items.push(p);
    });
    var list = Object.keys(groups).map(function (k) { return groups[k]; });

    var values = list.map(function (g) { return g.cens; });
    var min = Math.min.apply(null, values);
    var max = Math.max.apply(null, values);
    function ratio(v) { return max === min ? 1 : (v - min) / (max - min); }

    // Escala del difuminat: vermell clar → vermell corporatiu → granat.
    var stops = [[0, [250, 190, 180]], [0.5, [218, 41, 28]], [1, [109, 19, 12]]];
    function rgbFor(t) {
      for (var i = 1; i < stops.length; i++) {
        if (t <= stops[i][0]) {
          var a = stops[i - 1], b = stops[i];
          var f = (t - a[0]) / (b[0] - a[0]);
          return a[1].map(function (c, j) { return Math.round(c + (b[1][j] - c) * f); });
        }
      }
      return stops[stops.length - 1][1];
    }
    function rgba(rgb, alpha) { return "rgba(" + rgb.join(",") + "," + alpha.toFixed(2) + ")"; }

    var map = L.map(mapEl, {
      scrollWheelZoom: true,
      wheelPxPerZoomLevel: 90,
      zoomSnap: 0.5,
      tap: true,
    });

    L.tileLayer(mapEl.dataset.tilesUrl, {
      maxZoom: 19,
      attribution: mapEl.dataset.tilesAttribution || "",
    }).addTo(map);

    // Capa pròpia per als difuminats, per sota dels punts i sense rebre clics.
    map.createPane("cens-heat");
    map.getPane("cens-heat").style.zIndex = 450;
    map.getPane("cens-heat").style.pointerEvents = "none";

    var HEAT_SIZE = 120; // px: mateix tamany per a tots; el que canvia és el color/intensitat
    var layers = [];

    list.forEach(function (g) {
      var t = ratio(g.cens);
      var rgb = rgbFor(t);
      var alpha = 0.3 + 0.4 * t; // més cens → difuminat més intens
      var heatHtml = '<span class="cens-heat" style="background:radial-gradient(circle,' +
        rgba(rgb, alpha) + " 0%," + rgba(rgb, alpha * 0.55) + " 30%," + rgba(rgb, 0) + ' 70%)"></span>';
      var heat = L.marker([g.lat, g.lng], {
        pane: "cens-heat",
        interactive: false,
        keyboard: false,
        icon: L.divIcon({ className: "cens-heat-icon", html: heatHtml, iconSize: [HEAT_SIZE, HEAT_SIZE] }),
      }).addTo(map);

      var nom = g.items.map(function (p) { return p.col_legi; })
        .filter(function (v, i, arr) { return arr.indexOf(v) === i; }).join(" / ");

      var dot = L.marker([g.lat, g.lng], {
        title: nom + " · " + fmt(g.cens) + " electors",
        riseOnHover: true,
        icon: L.divIcon({
          className: "cens-dot-icon",
          html: '<span class="cens-dot"></span>',
          iconSize: [22, 22],
          iconAnchor: [11, 11],
          popupAnchor: [0, -12],
          tooltipAnchor: [12, 0],
        }),
      }).addTo(map);

      var html = '<div class="cens-map-popup"><strong>' + esc(nom) + "</strong>";
      g.items.forEach(function (p) {
        html += "<p>" + esc(p.lloc) + "<br>" + fmt(p.cens) + " electors · " + p.n_meses +
          (p.n_meses === 1 ? " mesa" : " meses") + "</p>";
      });
      if (g.items.length > 1) {
        html += "<p><strong>Total: " + fmt(g.cens) + " electors</strong></p>";
      }
      if (g.items[0].url) {
        html += '<a href="' + esc(g.items[0].url) + '" target="_blank" rel="noopener noreferrer">Obre a Google Maps</a>';
      }
      html += "</div>";
      dot.bindPopup(html, { maxWidth: 260 });
      dot.bindTooltip(esc(nom), { direction: "right", className: "cens-map-label", permanent: false });

      // Etiqueta per a lectors de pantalla (es torna a posar si el punt es
      // treu i es torna a afegir en filtrar amb el cercador).
      function setAriaLabel() {
        var el = dot.getElement();
        if (el) {
          el.setAttribute("aria-label", nom + ", " + fmt(g.cens) + " electors. Prem Enter per veure'n el detall.");
        }
      }
      dot.on("add", setAriaLabel);

      var text = stripAccents(g.items.map(function (p) {
        return [p.col_legi, p.lloc, p.n_meses, fmt(p.cens)].join(" ");
      }).join(" "));
      layers.push({ heat: heat, dot: dot, text: text, visible: true, nItems: g.items.length, setAriaLabel: setAriaLabel });
    });

    var bounds = L.latLngBounds(list.map(function (g) { return [g.lat, g.lng]; }));
    function recenter() { map.fitBounds(bounds, { padding: [40, 40], maxZoom: 16 }); }
    recenter();
    // Els elements dels punts només existeixen un cop el mapa té vista.
    layers.forEach(function (l) { l.setAriaLabel(); });

    // Noms fixos al costat dels punts quan hi ha prou zoom per llegir-los.
    var LABEL_ZOOM = 16;
    var labelsOn = null;
    function updateLabels() {
      var on = map.getZoom() >= LABEL_ZOOM;
      if (on === labelsOn) { return; }
      labelsOn = on;
      layers.forEach(function (l) {
        var tip = l.dot.getTooltip();
        l.dot.unbindTooltip();
        l.dot.bindTooltip(tip.getContent(), {
          direction: "right", className: "cens-map-label", permanent: on, offset: [4, 0],
        });
        if (on && l.visible) { l.dot.openTooltip(); }
      });
    }
    map.on("zoomend", updateLabels);
    updateLabels();

    // Controls propis: tornar a centrar i pantalla completa.
    var Controls = L.Control.extend({
      options: { position: "topright" },
      onAdd: function () {
        var box = L.DomUtil.create("div", "leaflet-bar cens-map-controls");
        function button(label, title, onClick) {
          var b = L.DomUtil.create("a", "cens-map-btn", box);
          b.href = "#";
          b.setAttribute("role", "button");
          b.setAttribute("title", title);
          b.setAttribute("aria-label", title);
          b.innerHTML = label;
          L.DomEvent.on(b, "click", function (e) { L.DomEvent.preventDefault(e); onClick(b); });
          L.DomEvent.disableClickPropagation(b);
          return b;
        }
        button('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/></svg>',
          "Torna a centrar el mapa", recenter);
        button('<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/></svg>',
          "Pantalla completa", function (b) { toggleFullscreen(b); });
        return box;
      },
    });
    map.addControl(new Controls());

    function toggleFullscreen(btn) {
      var on = !block.classList.contains("is-fullscreen");
      block.classList.toggle("is-fullscreen", on);
      document.body.classList.toggle("cens-map-fullscreen", on);
      if (btn) {
        var label = on ? "Surt de la pantalla completa" : "Pantalla completa";
        btn.setAttribute("title", label);
        btn.setAttribute("aria-label", label);
      }
      setTimeout(function () { map.invalidateSize(); }, 50);
    }
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && block && block.classList.contains("is-fullscreen")) {
        toggleFullscreen(block.querySelector(".cens-map-btn:last-child"));
      }
    });

    // Llegenda.
    var legendBar = document.querySelector(".cens-map-legend__bar");
    if (legendBar) {
      legendBar.style.background = "linear-gradient(90deg," + rgba(rgbFor(0), 0.5) + "," +
        rgba(rgbFor(0.5), 0.8) + "," + rgba(rgbFor(1), 1) + ")";
    }
    var minEl = document.getElementById("cens-map-min");
    var maxEl = document.getElementById("cens-map-max");
    if (minEl) { minEl.textContent = fmt(min); }
    if (maxEl) { maxEl.textContent = fmt(max); }

    // Cercador: amaga/mostra els punts, actualitza el comptador i afegeix
    // el text cercat (?q=) als botons CSV/PDF perquè es descarregui el mateix.
    var search = document.getElementById("cens-search");
    var countEl = document.getElementById("cens-row-count");
    var totalCols = points.length;

    function updateExportLinks(raw) {
      document.querySelectorAll("[data-export-link]").forEach(function (link) {
        var url = new URL(link.href, window.location.href);
        if (raw) { url.searchParams.set("q", raw); } else { url.searchParams.delete("q"); }
        link.href = url.pathname + url.search;
      });
    }

    function applySearch() {
      var raw = search ? search.value.trim() : "";
      var term = stripAccents(raw);
      var visibleCols = 0;
      layers.forEach(function (l) {
        var show = term === "" || l.text.indexOf(term) !== -1;
        if (show && !l.visible) { l.heat.addTo(map); l.dot.addTo(map); }
        if (!show && l.visible) { map.removeLayer(l.heat); map.removeLayer(l.dot); }
        l.visible = show;
        if (show) { visibleCols += l.nItems; }
      });
      if (countEl) { countEl.textContent = visibleCols + " de " + totalCols + " col·legis"; }
      updateExportLinks(raw);
    }

    if (search) { search.addEventListener("input", applySearch); }
    applySearch();
  });
})();
