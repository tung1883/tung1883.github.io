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
      window.mermaid.initialize({ startOnLoad: false, theme: isLight() ? "default" : "dark", securityLevel: "strict", fontFamily: "ui-monospace, Consolas, monospace" });
      return window.mermaid.run({ nodes: Array.prototype.slice.call(nodes) });
    }).catch(function (e) {
      console.error("diagrams failed", e && e.message ? e.message : e);
    });
  }
  drawDiagrams(false);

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
