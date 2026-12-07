/* Behaviour for the static blog pages: theme toggle, diagrams, quizzes, contents highlight.
 * The text itself is already in the HTML (see tools/build-blog.py), so nothing here is needed to read a post.
 */
(function () {
  "use strict";

  var MERMAID = "https://cdn.jsdelivr.net/npm/mermaid@11.4.0/dist/mermaid.min.js";

  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; });
  }
  function inline(s) {
    return esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  }
  function isLight() { return document.documentElement.getAttribute("data-theme") === "light"; }

  /* ---------- theme ---------- */
  var themeBtn = document.getElementById("theme-toggle");
  function syncThemeBtn() { if (themeBtn) themeBtn.innerHTML = isLight() ? "&#9789;" : "&#9728;"; }
  syncThemeBtn();
  if (themeBtn) {
    themeBtn.addEventListener("click", function () {
      var light = isLight();
      if (light) document.documentElement.removeAttribute("data-theme");
      else document.documentElement.setAttribute("data-theme", "light");
      try { localStorage.setItem("theme", light ? "dark" : "light"); } catch (e) {}
      syncThemeBtn();
      if (window.drawWallpaper) window.drawWallpaper();
      drawDiagrams(true);
    });
  }

  /* ---------- draw figures when they scroll into view ---------- */
  var seen = new IntersectionObserver(function (es) {
    es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("on"); seen.unobserve(e.target); } });
  }, { threshold: 0.2 });
  document.querySelectorAll("figure, .river").forEach(function (f) { seen.observe(f); });

  /* ---------- diagrams (Mermaid is loaded only when a page has one) ---------- */
  var mermaidReady = null;
  function drawDiagrams(redraw) {
    var nodes = document.querySelectorAll("pre.mermaid");
    if (!nodes.length) return;
    if (!mermaidReady) {
      mermaidReady = new Promise(function (resolve, reject) {
        var s = document.createElement("script");
        s.src = MERMAID; s.async = true;
        s.onload = resolve; s.onerror = function () { reject(new Error("could not load mermaid")); };
        document.head.appendChild(s);
      });
    }
    mermaidReady.then(function () {
      nodes.forEach(function (n) {
        if (!n.hasAttribute("data-src")) n.setAttribute("data-src", n.textContent);
        else if (redraw) { n.textContent = n.getAttribute("data-src"); n.removeAttribute("data-processed"); }
      });
      window.mermaid.initialize({ startOnLoad: false, theme: "base", themeVariables: isLight()
        ? { background: "#f8f7f2", primaryColor: "#edf1ff", xyChart: { plotColorPalette: "#1f3d9e,#b8432a,#23744a" }, primaryBorderColor: "#1f3d9e", primaryTextColor: "#101521", lineColor: "#1f3d9e", secondaryColor: "#fffefa", tertiaryColor: "#f3f3ee" }
        : { darkMode: true, background: "#111110", primaryColor: "#1d2133", xyChart: { plotColorPalette: "#8ea5e8,#e08b72,#79b994" }, primaryBorderColor: "#8ea5e8", primaryTextColor: "#d1cfc8", lineColor: "#8ea5e8", secondaryColor: "#1c1c1a", tertiaryColor: "#232320" }, securityLevel: "strict", themeCSS: ".edgeLabel,.edgeLabel .labelBkg,.edgeLabel div,.edgeLabel span{background:transparent!important}.edgeLabel rect{fill:transparent!important}.edgeLabel p{background:var(--bg)!important;color:var(--blue)!important;fill:var(--blue)!important;font-style:italic;font-size:14px;padding:0 3px}.loopText,.loopText>tspan{paint-order:stroke;stroke:var(--bg);stroke-width:6px;stroke-linejoin:round;font-style:italic}", flowchart: { useMaxWidth: false, wrappingWidth: 200, nodeSpacing: 26, rankSpacing: 30, padding: 8, subGraphTitleMargin: { top: 4, bottom: 16 } }, sequence: { useMaxWidth: false, wrap: true, width: 160, actorMargin: 24, boxMargin: 6, messageMargin: 26 }, xyChart: { width: 560, height: 320 }, state: { useMaxWidth: false }, fontFamily: "system-ui, 'Segoe UI', Roboto, sans-serif", fontSize: "16px" });
      return window.mermaid.run({ nodes: Array.prototype.slice.call(nodes) }).then(function () {
        /* Prefer the flatter drawing: try a vertical chart left-to-right, and a too-wide one top-to-bottom. */
        var tries = [];
        nodes.forEach(function (n) {
          var svg = n.querySelector("svg"), src = n.getAttribute("data-src"), alt = null;
          if (!svg || !svg.viewBox.baseVal || n.hasAttribute("data-turned")) return;
          var cw = Math.min(n.clientWidth, 680), w = svg.viewBox.baseVal.width, h = svg.viewBox.baseVal.height;
          var m = /^\s*(flowchart|graph)\s+(LR|TB|TD|BT)/.exec(src);
          if (m && m[2] !== "LR") alt = src.replace(m[0], m[1] + " LR");
          else if (m && w * 0.75 > cw) alt = src.replace(m[0], m[1] + " TB");
          else if (/^\s*stateDiagram-v2/.test(src) && !/^\s*direction /m.test(src)) alt = src.replace("stateDiagram-v2", "stateDiagram-v2\n    direction LR");
          n.setAttribute("data-turned", "");
          if (!alt) return;
          tries.push({ n: n, src: src, alt: alt, html: n.innerHTML, w: w, h: h, cw: cw, wasWide: !!m && m[2] === "LR" });
          n.textContent = alt; n.removeAttribute("data-processed");
        });
        if (!tries.length) return;
        function keepOld(t) { t.n.innerHTML = t.html; t.n.setAttribute("data-processed", "true"); }
        return window.mermaid.run({ nodes: tries.map(function (t) { return t.n; }) }).then(function () {
          tries.forEach(function (t) {
            var svg = t.n.querySelector("svg"), w = svg.viewBox.baseVal.width, h = svg.viewBox.baseVal.height;
            var before = t.h * Math.min(0.9, t.cw / t.w), after = h * Math.min(0.9, t.cw / w);
            if (t.wasWide || (w * 0.72 <= t.cw && after < before * 0.75)) t.n.setAttribute("data-src", t.alt);
            else keepOld(t);
          });
        });
      }).then(function () { nodes.forEach(addIcons); nodes.forEach(fit); nodes.forEach(clearTitles); });
    }).catch(function (e) {
      console.error("diagrams failed", e && e.message ? e.message : e);
    });
  }
  drawDiagrams(false);

  /* Keep diagram text readable: never shrink below 85%, never taller than needed, scroll instead. Click to enlarge. */
  /* A line entering a group must not run through the group's title: slide the title along the top edge to a free spot,
     or, if the whole edge is crossed, set it just above the group. */
  function clearTitles(n) {
    var paths = Array.prototype.slice.call(n.querySelectorAll("path.flowchart-link, g.edgePaths path"));
    var boxes = Array.prototype.slice.call(n.querySelectorAll("g.node, g.edgeLabel"));
    function crossed(label) {
      var b = label.getBoundingClientRect();
      if (!b.width) return false;
      var covered = boxes.some(function (el) {
        var r = el.getBoundingClientRect();
        return r.width && r.left < b.right && r.right > b.left && r.top < b.bottom - 2 && r.bottom > b.top + 2;
      });
      return covered || paths.some(function (path) {
        var len = path.getTotalLength(), m = path.getScreenCTM();
        for (var d = 0; d <= len; d += 2) {
          var q = path.getPointAtLength(d).matrixTransform(m);
          if (q.x > b.left - 2 && q.x < b.right + 2 && q.y > b.top + 2 && q.y < b.bottom - 2) return true;
        }
        return false;
      });
    }
    n.querySelectorAll("g.cluster").forEach(function (c) {
      var label = c.querySelector("g.cluster-label"), rect = c.querySelector("rect");
      var at = label && label.transform.baseVal.consolidate();
      if (!at || !rect || !crossed(label)) return;
      var home = at.matrix.e, y = at.matrix.f, size = label.getBBox();
      var left = rect.x.baseVal.value + 8, right = rect.x.baseVal.value + rect.width.baseVal.value - size.width - 8;
      var spots = [];
      for (var x = left; x < right; x += 1) spots.push(x);
      if (right >= left) spots.push(right);
      spots.sort(function (a, z) { return Math.abs(a - home) - Math.abs(z - home); });
      var rows = [y, rect.y.baseVal.value - size.height - 1];
      for (var r = 0; r < rows.length; r++) {
        for (var i = 0; i < spots.length; i++) {
          label.setAttribute("transform", "translate(" + spots[i] + ", " + rows[r] + ")");
          if (!crossed(label)) return;
        }
      }
      label.setAttribute("transform", "translate(" + home + ", " + y + ")");
    });
  }

  function addIcons(n) {
    var icons = JSON.parse(n.getAttribute("data-icons") || "{}");
    n.querySelectorAll("g.node").forEach(function (g) {
      var m = /flowchart-(.+)-\d+$/.exec(g.id), d = m && icons[m[1]], label = g.querySelector("g.label");
      if (!d || !label || g.querySelector(".nicon")) return;
      var box = label.getBBox(), at = label.transform.baseVal.consolidate();
      var y = (at ? at.matrix.f : 0) + box.y;
      var p = document.createElementNS("http://www.w3.org/2000/svg", "path");
      p.setAttribute("class", "nicon");
      p.setAttribute("d", d);
      p.setAttribute("transform", "translate(-11," + (y - 1) + ") scale(.92)");
      g.appendChild(p);
    });
  }
  function fit(n) {
    var svg = n.querySelector("svg");
    if (!svg || !svg.viewBox.baseVal) return;
    var w = svg.viewBox.baseVal.width, h = svg.viewBox.baseVal.height, big = n.classList.contains("big");
    var s = big ? Math.max(1, Math.min(1.8, (window.innerWidth - 64) / w, (window.innerHeight - 64) / h)) : Math.min(0.9, Math.max(0.7, Math.min(n.clientWidth, w > h * 1.6 ? 680 : 580) / w), Math.max(0.8, 480 / h));
    svg.style.maxWidth = "none";
    svg.setAttribute("width", w * s);
    svg.setAttribute("height", h * s);
    if (!n.onclick) n.onclick = function () { n.classList.toggle("big"); fit(n); };
  }
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") document.querySelectorAll("pre.mermaid.big").forEach(function (n) { n.classList.remove("big"); fit(n); });
  });

  /* ---------- quizzes ---------- */
  (function () {
    var nodes = document.querySelectorAll(".quiz");
    if (!nodes.length) return;
    var summary = document.querySelector(".quiz-score");
    var state = { answered: 0, correct: 0, total: nodes.length };
    function update() { if (summary) summary.textContent = state.answered + " / " + state.total + " answered · " + state.correct + " correct"; }
    nodes.forEach(function (node, i) {
      var q;
      try { q = JSON.parse(node.getAttribute("data-q")); } catch (e) { node.textContent = "(bad quiz block)"; return; }
      var name = "q" + i;
      var html = '<div class="quiz-q"><span class="quiz-n">Q' + (i + 1) + ".</span> " + inline(q.q) + '</div><ul class="quiz-opts">';
      q.options.forEach(function (o, k) {
        html += '<li><label><input type="radio" name="' + name + '" value="' + k + '"> <span>' + inline(o) + "</span></label></li>";
      });
      html += '</ul><div class="quiz-actions"><button type="button" class="quiz-check">check</button></div><div class="quiz-why" hidden></div>';
      node.innerHTML = html;
      var done = false;
      node.querySelector(".quiz-check").addEventListener("click", function () {
        if (done) return;
        var picked = node.querySelector("input:checked");
        if (!picked) return;
        done = true;
        var k = Number(picked.value), right = k === q.answer;
        state.answered++; if (right) state.correct++;
        node.querySelectorAll("li").forEach(function (li, idx) {
          if (idx === q.answer) li.classList.add("right");
          else if (idx === k) li.classList.add("wrong");
        });
        node.querySelectorAll("input").forEach(function (inp) { inp.disabled = true; });
        var why = node.querySelector(".quiz-why");
        why.hidden = false;
        why.innerHTML = "<strong>" + (right ? "Correct." : "Not quite.") + "</strong> " + inline(q.why || "");
        node.querySelector(".quiz-check").disabled = true;
        update();
      });
    });
    update();
  })();

  /* ---------- contents: highlight the section being read ---------- */
  (function () {
    var side = document.querySelector(".side-toc .post-toc");
    if (!side || !("IntersectionObserver" in window)) return;
    var links = {};
    side.querySelectorAll("a[href^='#']").forEach(function (a) { links[a.getAttribute("href").slice(1)] = a; });
    var heads = Array.prototype.slice.call(document.querySelectorAll(".post-body h2")).filter(function (h) { return links[h.id]; });
    var obs = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        Object.keys(links).forEach(function (id) { links[id].classList.toggle("on", id === en.target.id); });
      });
    }, { rootMargin: "0px 0px -70% 0px" });
    heads.forEach(function (h) { obs.observe(h); });
  })();
})();
