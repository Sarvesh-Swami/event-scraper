// Event Scrapper UI - plain JavaScript, no frameworks.
(function () {
  "use strict";
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var form = $("#searchForm");
  var results = [], showDropped = false;
  var sortKey = null, sortDir = 1;
  var FAST = ["devpost", "unstop", "devfolio", "mlh", "dorahacks", "commudle", "hack2skill", "techsnap", "taikai",
              "lablab", "hackclub", "aws_builder", "gdg", "reactor", "luma", "cerebralvalley", "zindi", "codechef", "codeforces"];
  var KIND_LABEL = {};
  var job = null, logSeq = 0, logs = [], pollTimer = null;

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function iso(d) {
    var z = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
    return z.toISOString().slice(0, 10);
  }
  function fmt(d) {
    if (!d) return "";
    var p = d.split("-"), m = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
    return p[2] + " " + m[+p[1] - 1] + " " + p[0];
  }
  function store(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
  function load(k) { try { return JSON.parse(localStorage.getItem(k) || "null"); } catch (e) { return null; } }
  function getJSON(url) {
    return fetch(url).then(function (r) {
      return r.json().then(function (j) { if (!r.ok) throw new Error(j.detail || r.statusText); return j; });
    });
  }

  // ---------------------------------------------------------------- sites
  function loadSites() {
    getJSON("/api/sites").then(function (data) {
      var saved = load("es_sites"), groups = {}, order = [];
      data.sites.forEach(function (s) {
        var c = s.category || "Other";
        if (!groups[c]) { groups[c] = []; order.push(c); }
        groups[c].push(s);
      });
      $("#siteList").innerHTML = order.map(function (c) {
        return '<div class="sitegrp">' + esc(c) + ' <a href="#" data-grp="' + esc(c) + '">toggle</a></div>' +
          groups[c].map(function (s) {
            var on = saved ? saved.indexOf(s.key) >= 0 : FAST.indexOf(s.key) >= 0;
            var note = s.needs_browser && !s.browser_ready ? " (needs Playwright)" : "";
            return '<div class="site-row' + (note ? " nobrowser" : "") + '" data-cat="' + esc(c) + '">' +
              '<label><input type="checkbox" name="site" value="' + esc(s.key) + '"' + (on ? " checked" : "") + "> " +
              '<a href="' + esc(s.homepage) + '" target="_blank">' + esc(s.name) + "</a></label>" +
              '<span class="meth">' + esc(s.method) + esc(note) + "</span></div>";
          }).join("");
      }).join("");
      $$("[data-grp]").forEach(function (a) {
        a.onclick = function (e) {
          e.preventDefault();
          var boxes = $$('.site-row[data-cat="' + a.getAttribute("data-grp") + '"] input');
          var all = boxes.every(function (b) { return b.checked; });
          boxes.forEach(function (b) { b.checked = !all; });
        };
      });
      $("#logSite").innerHTML = '<option value="">All</option><option value="search">search</option>' +
        data.sites.map(function (s) { return '<option value="' + esc(s.key) + '">' + esc(s.name) + "</option>"; }).join("");
      $("#browserNote").textContent = data.browser_available
        ? "Headless browser: available" : "Headless browser: not installed (Homingo limited)";
    }).catch(function () {
      $("#siteList").innerHTML = '<span class="bad">Could not load sites. Is the server running?</span>';
    });
  }
  function setSites(fn) { $$('input[name="site"]').forEach(function (cb) { cb.checked = fn(cb.value); }); }
  $("#selAll").onclick = function (e) { e.preventDefault(); setSites(function () { return true; }); };
  $("#selNone").onclick = function (e) { e.preventDefault(); setSites(function () { return false; }); };
  $("#selFast").onclick = function (e) { e.preventDefault(); setSites(function (k) { return FAST.indexOf(k) >= 0; }); };

  // ----------------------------------------------------------- pick lists
  function buildPick(listEl, groups, name, saved) {
    listEl.innerHTML = groups.map(function (g) {
      return '<div class="grp">' + esc(g.group) + "</div>" + g.items.map(function (it) {
        var on = saved && saved.indexOf(it) >= 0;
        return '<label' + (on ? ' class="on"' : "") + '><input type="checkbox" name="' + name + '" value="' + esc(it) + '"' +
          (on ? " checked" : "") + "> " + esc(it) + "</label>";
      }).join("");
    }).join("");
  }
  function pickValues(name) { return $$('input[name="' + name + '"]:checked').map(function (c) { return c.value; }); }
  function updateCounts() {
    var o = pickValues("org").length + ($("#orgOther").value.trim() ? 1 : 0), l = pickValues("loc").length;
    $("#orgCount").textContent = o ? "(" + o + " selected)" : "";
    $("#locCount").textContent = l ? "(" + l + " selected)" : "";
    $$(".picklist label").forEach(function (lb) { lb.className = lb.firstChild.checked ? "on" : ""; });
  }
  function finder(input, list) {
    input.oninput = function () {
      var q = input.value.toLowerCase();
      $$("label", list).forEach(function (lb) { lb.style.display = lb.textContent.toLowerCase().indexOf(q) >= 0 ? "" : "none"; });
      $$(".grp", list).forEach(function (g) {
        var n = g.nextElementSibling, any = false;
        while (n && n.tagName === "LABEL") { if (n.style.display !== "none") any = true; n = n.nextElementSibling; }
        g.style.display = any ? "" : "none";
      });
    };
  }
  getJSON("/api/options").then(function (o) {
    var savedKinds = load("es_kinds") || ["hackathon"];
    $("#kindList").innerHTML = o.kinds.map(function (k) {
      KIND_LABEL[k.key] = k.label;
      return '<label><input type="checkbox" name="kind" value="' + esc(k.key) + '"' +
        (savedKinds.indexOf(k.key) >= 0 ? " checked" : "") + '> <span class="kind kind-' + esc(k.key) + '">' + esc(k.label) + "</span></label>";
    }).join("");
    buildPick($("#orgList"), o.organizers, "org", load("es_orgs"));
    buildPick($("#locList"), o.locations, "loc", load("es_locs"));
    finder($("#orgFind"), $("#orgList")); finder($("#locFind"), $("#locList"));
    updateCounts();
  });
  $("#orgList").onchange = $("#locList").onchange = updateCounts;
  $("#kindAll").onclick = function (e) { e.preventDefault(); $$('input[name="kind"]').forEach(function (c) { c.checked = true; }); };
  $("#kindHack").onclick = function (e) { e.preventDefault(); $$('input[name="kind"]').forEach(function (c) { c.checked = c.value === "hackathon"; }); };
  $("#orgOther").oninput = updateCounts;
  $("#orgClear").onclick = function (e) { e.preventDefault(); $$('input[name="org"]').forEach(function (c) { c.checked = false; }); $("#orgOther").value = ""; updateCounts(); };
  $("#locClear").onclick = function (e) { e.preventDefault(); $$('input[name="loc"]').forEach(function (c) { c.checked = false; }); updateCounts(); };

  // ---------------------------------------------------------------- dates
  function dateMode(m) {
    $$('input[name="date_mode"]').forEach(function (r) { r.checked = r.value === m; });
    $("#dateAny").style.display = m === "any" ? "" : "none";
    $("#dateDay").style.display = m === "day" ? "" : "none";
    $("#dateRange").style.display = m === "range" ? "" : "none";
    $("#dateMatch").style.display = m === "any" ? "none" : "";
  }
  $$('input[name="date_mode"]').forEach(function (r) { r.onchange = function () { dateMode(r.value); }; });
  $$("[data-day]").forEach(function (a) {
    a.onclick = function (e) {
      e.preventDefault(); var d = new Date(); d.setDate(d.getDate() + parseInt(a.getAttribute("data-day"), 10));
      form.date_on.value = iso(d); dateMode("day");
    };
  });
  $$("[data-range]").forEach(function (a) {
    a.onclick = function (e) {
      e.preventDefault();
      var t = new Date(), from = new Date(t), to = new Date(t), r = a.getAttribute("data-range");
      if (r === "weekend") {
        if (t.getDay() === 0) { from.setDate(t.getDate() - 1); }
        else { from.setDate(t.getDate() + (6 - t.getDay())); to = new Date(from); to.setDate(from.getDate() + 1); }
      } else if (r === "month") {
        from = new Date(t.getFullYear(), t.getMonth(), 1); to = new Date(t.getFullYear(), t.getMonth() + 1, 0);
      } else { to.setDate(t.getDate() + parseInt(r, 10)); }
      form.date_from.value = iso(from); form.date_to.value = iso(to); dateMode("range");
    };
  });

  // --------------------------------------------------------------- search
  function payload() {
    var sites = pickValues("site"), orgs = pickValues("org"), locs = pickValues("loc");
    var kinds = pickValues("kind");
    store("es_sites", sites); store("es_orgs", orgs); store("es_locs", locs); store("es_kinds", kinds);
    var other = $("#orgOther").value.split(",").map(function (s) { return s.trim(); }).filter(Boolean);
    var num = function (v) { return v === "" ? null : Number(v); };
    var mode = $('input[name="date_mode"]:checked').value;
    return {
      sites: sites,
      date_on: mode === "day" ? (form.date_on.value || null) : null,
      date_from: mode === "range" ? (form.date_from.value || null) : null,
      date_to: mode === "range" ? (form.date_to.value || null) : null,
      date_field: form.date_field.value,
      hide_ended: form.hide_ended.checked,
      prize: $('input[name="prize"]:checked').value,
      min_prize_usd: num(form.min_prize_usd.value),
      organizers: orgs.concat(other),
      locations: locs,
      include_online: form.include_online.checked,
      keywords: form.keywords.value,
      mode: form.mode.value,
      kinds: kinds,
      include_unknown: form.include_unknown.checked,
      free_only: form.free_only.checked,
      show_dropped: form.show_dropped.checked,
      refresh: form.refresh.checked,
      max_per_site: num(form.max_per_site.value) || 1000
    };
  }

  form.onsubmit = function (e) {
    e.preventDefault();
    var body = payload();
    if (!body.sites.length) { showMessage("Please tick at least one website.", true); return; }
    if (!body.kinds.length) { showMessage("Tick at least one opportunity type.", true); return; }
    var dm = $('input[name="date_mode"]:checked').value;
    if (dm === "day" && !body.date_on) { showMessage("Pick the day, or choose <i>Any date</i>.", true); return; }
    if (dm === "range" && !body.date_from && !body.date_to) { showMessage("Pick From and/or To, or choose <i>Any date</i>.", true); return; }
    showDropped = body.show_dropped;
    $("#goBtn").disabled = true;
    $("#results").style.display = "none"; $("#csvBtn").disabled = true; $("#count").textContent = "";
    showMessage('<span class="blink">Searching ' + body.sites.length + " site(s)&hellip;</span> watch the progress above.");
    logs = []; logSeq = 0; $("#logView").innerHTML = "";
    fetch("/api/search/start", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail)); return j; }); })
      .then(function (j) {
        job = j.job_id;
        $("#progressBox").style.display = "block"; $("#logBox").style.display = "block";
        $("#logDownload").href = "/api/jobs/" + job + "/log";
        $("#runInfo").textContent = "search " + job;
        poll();
      })
      .catch(function (err) { showMessage("Error: " + esc(err.message), true); $("#goBtn").disabled = false; });
  };

  function poll() {
    clearTimeout(pollTimer);
    getJSON("/api/jobs/" + job + "?log_after=" + logSeq).then(function (s) {
      logSeq = s.log_seq;
      if (s.logs.length) { logs = logs.concat(s.logs); renderLog(s.logs); }
      renderProgress(s);
      if (s.state === "running") { pollTimer = setTimeout(poll, 700); return; }
      $("#goBtn").disabled = false;
      if (s.state === "error") { showMessage("Search failed: " + esc(s.error), true); return; }
      var res = s.result;
      results = res.results.map(function (h, i) { h.n = i + 1; return h; });
      if (res.run_dir) $("#runInfo").textContent = "saved: " + res.run_dir;
      sortKey = null; render();
      var dropped = results.length - res.total;
      $("#count").textContent = "(" + res.total + " found in " + (s.elapsed_ms / 1000).toFixed(1) + "s" +
        (showDropped ? ", plus " + dropped + " filtered out shown in grey" : "") + ")";
    }).catch(function (err) {
      showMessage("Lost contact with the server: " + esc(err.message), true); $("#goBtn").disabled = false;
    });
  }

  // ------------------------------------------------------------ progress
  function renderProgress(s) {
    var pct = s.total_sites ? Math.round(100 * s.finished_sites / s.total_sites) : 0;
    var fill = $("#overallFill");
    fill.style.width = pct + "%"; fill.className = "fill" + (s.state === "done" ? " done" : s.state === "error" ? " error" : "");
    $("#overallText").textContent = "- " + s.finished_sites + " of " + s.total_sites + " sites finished, " +
      (s.elapsed_ms / 1000).toFixed(0) + "s" + (s.state === "done" ? " - DONE" : "");
    $("#siteTable tbody").innerHTML = s.sites.map(function (x) {
      var p = x.total ? Math.min(100, Math.round(100 * x.done / x.total)) : 0, cls = "fill";
      var label = x.total ? x.done + "/" + x.total : "";
      if (x.state === "done") { cls += " done"; p = 100; label = "done"; }
      else if (x.state === "cached") { cls += " cached"; p = 100; label = "from cache"; }
      else if (x.state === "error") { cls += " error"; p = 100; label = "failed"; }
      else if (x.state === "queued") { label = "waiting"; }
      else if (!x.total || x.done === 0 && x.total <= 1) { cls += " busy"; label = label || "working"; }
      var short = x.reported_total != null && x.fetched < x.reported_total && x.state !== "running";
      var reasons = Object.keys(x.dropped || {}).sort(function (a, b) { return x.dropped[b] - x.dropped[a]; })
        .map(function (k) { return esc(k) + ": " + x.dropped[k]; }).join("<br>");
      var notes = (x.error ? '<div class="bad">' + esc(x.error) + "</div>" : "") +
        (x.warnings || []).map(function (w) { return '<div class="warn">! ' + esc(w) + "</div>"; }).join("");
      return "<tr><td><b>" + esc(x.name) + "</b></td>" +
        '<td><div class="bar"><div class="' + cls + '" style="width:' + p + '%"></div><div class="txt">' + esc(label) + "</div></div>" +
        '<div class="stage" title="' + esc(x.stage) + '">' + esc(x.stage) + "</div></td>" +
        '<td class="num">' + (x.reported_total == null ? '<span class="unk">n/a</span>' : x.reported_total) + "</td>" +
        '<td class="num' + (short ? " short" : "") + '">' + x.fetched + "</td>" +
        '<td class="num"><b>' + (s.state === "done" ? x.matched : "&hellip;") + "</b></td>" +
        '<td class="reasons">' + (reasons || "&nbsp;") + "</td>" +
        '<td class="num">' + (x.elapsed_ms ? (x.elapsed_ms / 1000).toFixed(1) + "s" : "") + "</td>" +
        "<td>" + (notes || "&nbsp;") + "</td></tr>";
    }).join("");
  }

  // ----------------------------------------------------------------- log
  function logLine(l) {
    return '<span class="t">' + l.t + '</span> <span class="' + l.level + '">' + (l.level === "INFO" ? "" : l.level + " ") +
      '</span><span class="site">[' + esc(l.site) + "]</span> " + '<span class="' + l.level + '">' + esc(l.msg) + "</span>";
  }
  function logVisible(l) {
    var site = $("#logSite").value;
    if (site && l.site !== site) return false;
    if ($("#logWarn").checked && l.level === "INFO") return false;
    if (!$("#logHttp").checked && /^GET /.test(l.msg)) return false;
    return true;
  }
  function renderLog(newLines) {
    var v = $("#logView");
    var html = (newLines || logs).filter(logVisible).map(logLine).join("\n");
    if (newLines) { if (html) v.insertAdjacentHTML("beforeend", (v.innerHTML ? "\n" : "") + html); }
    else v.innerHTML = html;
    $("#logCount").textContent = "(" + logs.length + " lines)";
    if ($("#logFollow").checked) v.scrollTop = v.scrollHeight;
  }
  $("#logSite").onchange = $("#logWarn").onchange = $("#logHttp").onchange = function () { renderLog(); };
  $("#logToggle").onclick = function (e) {
    e.preventDefault(); var v = $("#logView"), hid = v.style.display === "none";
    v.style.display = hid ? "" : "none"; this.textContent = hid ? "hide" : "show";
  };

  // ---------------------------------------------------------- results grid
  function showMessage(html, isErr) {
    var m = $("#message"); m.style.display = "block"; m.className = "message" + (isErr ? " err" : ""); m.innerHTML = html;
  }
  function visible() {
    var q = ($("#quickFilter").value || "").toLowerCase();
    var rows = results.filter(function (h) {
      if (!q) return true;
      return [h.title, h.organizer, h.source_name, h.location, h.drop_reason, (h.themes || []).join(" ")]
        .join(" ").toLowerCase().indexOf(q) >= 0;
    });
    if (sortKey) {
      rows.sort(function (a, b) {
        var x = a[sortKey], y = b[sortKey];
        if (Array.isArray(x)) x = x.join(","); if (Array.isArray(y)) y = y.join(",");
        if (x == null || x === "") return 1; if (y == null || y === "") return -1;
        return (x > y ? 1 : x < y ? -1 : 0) * sortDir;
      });
    }
    return rows;
  }
  function prizeCell(h) {
    if (h.has_prize === true) return '<span class="yes">' + esc(h.prize_text || "Yes") + "</span>" +
      (h.prize_usd ? '<div class="desc">~$' + Math.round(h.prize_usd).toLocaleString() + "</div>" : "");
    if (h.has_prize === false) return '<span class="no">None</span>';
    return '<span class="unk">unknown</span>';
  }
  function render() {
    var rows = visible();
    $("#csvBtn").disabled = !rows.length;
    $("#results").className = "grid" + (showDropped ? " showdrop" : "");
    if (!results.length) {
      $("#results").style.display = "none";
      showMessage("Nothing matched. Check <b>Filtered out (why)</b> in the Site Report, or tick <i>Also list filtered-out items</i> to see them.");
      return;
    }
    $("#message").style.display = "none";
    $("#results").style.display = "table";
    $$("#results th").forEach(function (th) {
      th.className = (th.getAttribute("data-k") === "drop_reason" ? "dropcol " : "") +
        (th.getAttribute("data-k") === sortKey ? (sortDir > 0 ? "asc" : "desc") : "");
    });
    $("#results tbody").innerHTML = rows.map(function (h) {
      var dates = h.start_date ? fmt(h.start_date) + (h.end_date && h.end_date !== h.start_date ? " &ndash; " + fmt(h.end_date) : "") : '<span class="unk">unknown</span>';
      var place = [h.mode, h.location].filter(Boolean).map(esc).join(" / ") || '<span class="unk">unknown</span>';
      var themes = (h.themes || []).slice(0, 5).map(function (t) { return '<span class="badge">' + esc(t) + "</span>"; }).join("");
      var extra = [];
      if (h.is_free === true) extra.push("Free");
      if (h.is_free === false) extra.push("Paid");
      if (h.registrations) extra.push(h.registrations + " registered");
      if (h.status) extra.push(h.status);
      if (h.also_on && h.also_on.length) extra.push("also on " + h.also_on.join(", "));
      return '<tr' + (h.drop_reason ? ' class="dropped"' : "") + "><td>" + h.n + '</td><td class="title">' +
        (h.url ? '<a href="' + esc(h.url) + '" target="_blank">' + esc(h.title) + "</a>" : esc(h.title)) +
        (h.description ? '<div class="desc">' + esc(h.description.slice(0, 160)) + "</div>" : "") +
        (extra.length ? '<div class="desc">' + esc(extra.join(" · ")) + "</div>" : "") +
        '</td><td><span class="kind kind-' + esc(h.kind) + '">' + esc((KIND_LABEL[h.kind] || h.kind || "").split(/[ ,&]/)[0]) + "</span>" +
        "</td><td>" + (esc(h.organizer) || '<span class="unk">?</span>') + "</td><td>" + esc(h.source_name) +
        "</td><td>" + dates + "</td><td>" + (h.deadline ? fmt(h.deadline) : '<span class="unk">-</span>') +
        "</td><td>" + place + "</td><td>" + prizeCell(h) + "</td><td>" + themes +
        '</td><td class="dropcol">' + esc(h.drop_reason || "") + "</td></tr>";
    }).join("");
  }
  $$("#results th").forEach(function (th) {
    th.onclick = function () {
      var k = th.getAttribute("data-k");
      if (sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = 1; }
      render();
    };
  });
  $("#quickFilter").oninput = render;

  // ------------------------------------------------------------------ CSV
  $("#csvBtn").onclick = function () {
    var cols = ["title", "kind", "organizer", "source_name", "start_date", "end_date", "deadline", "mode", "location",
                "has_prize", "prize_text", "prize_usd", "is_free", "themes", "also_on", "url", "drop_reason"];
    var q = function (v) { v = Array.isArray(v) ? v.join("; ") : (v == null ? "" : String(v)); return '"' + v.replace(/"/g, '""') + '"'; };
    var lines = [cols.join(",")].concat(visible().map(function (h) { return cols.map(function (c) { return q(h[c]); }).join(","); }));
    var blob = new Blob(["﻿" + lines.join("\r\n")], { type: "text/csv" });
    var a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = "hackathons-" + iso(new Date()) + ".csv"; a.click();
  };

  $("#clearCache").onclick = function (e) {
    e.preventDefault();
    fetch("/api/cache", { method: "DELETE" }).then(function (r) { return r.json(); })
      .then(function (j) { alert("Cache cleared (" + j.cleared + " entries)."); });
  };
  form.onreset = function () { setTimeout(function () { dateMode("any"); updateCounts(); }, 0); };

  loadSites();
})();
