(function () {
  var cfg = {
    "/status": [
      ["status", "Status", "Enter an AD, BID, MSG, or BLK ID to check live status and dates only (no private names, emails, or payment references shown publicly).", ["status", "lookup", "id"]],
      ["badge", "Trust Badge", "Verify an active WAC partner badge ID against approved display campaigns across slots B1-B6.", ["badge", "trust", "verify"]],
      ["track", "Track My Ad", "Track booking workflow stage: Submit, Admin Approve, Pay, Admin Verify, Publish.", ["track", "workflow", "publish"]]
    ],
    "/advertiser-portal": [
      ["ads", "My Ads", "Active display slots B1-B6 ($2.25 to $3.75 USD/EUR per day; default 20 verified actions = $50 USD).", ["b1", "b2", "b3", "b4", "b5", "b6"]],
      ["renew", "Renew", "Extend an approved campaign before expiry and re-confirm slot dates.", ["renew", "extend", "expiry"]],
      ["payments", "Ad Credits & Payments", "Payment instructions (PayPal, Wise, Western Union, SWIFT) are sent privately after Admin approval.", ["payment", "credit", "wise", "paypal", "swift"]],
      ["receipts", "Receipts", "Download booking summaries and private invoice records after Admin payment verification.", ["receipt", "invoice", "ledger"]]
    ],
    "/directory": [
      ["campaigns", "Live Campaigns", "Approved campaigns running across active slots B1-B6 on WAC.", ["campaign", "slot", "b1", "b2", "b3", "b4", "b5", "b6"]],
      ["sectors", "35 Sectors", "Browse global categories indexed 01 through 35.", ["01.", "02.", "03.", "sector", "directory"]],
      ["brands", "Brands", "Listed partner brands, institutions, and grant programs.", ["brand", "grant", "outreach", "partner"]]
    ],
    "/editor": [
      ["ai", "AI Banner", "Draft short headline and CTA copy for active WAC display blocks B1-B6.", ["headline", "copy", "generate", "ai"]],
      ["editor", "Editor", "Create, edit, save, and prepare JPG, PNG, or MP4 banners (max 5 MB).", ["editor", "banner", "canvas", "save"]],
      ["gallery", "Gallery", "Supported on-site placements: B1 Top Home, B2 Mid Directory, B3 Side Guide, B4 Bottom Home, B5 Category Spotlight, B6 Footer Showcase.", ["gallery", "b1", "b2", "b3", "b4", "b5", "b6"]]
    ],
    "/guide": [
      ["how", "How It Works", "Workflow order: Submit, Admin Approve, Pay, Admin Verify, Publish.", ["step", "submit", "approve", "publish"]],
      ["strategies", "Strategies", "Default 20 actions = $50 USD ($2.50 per verified click) with free unlimited impressions on WAC.", ["strategy", "strategies", "click", "ctr"]],
      ["faq", "FAQ", "Answers on booking review, private payment instructions, refunds, and Phase 2 publisher waitlist.", ["faq", "question", "refund", "policy"]]
    ]
  };

  var p = location.pathname || "/";
  while (p.length > 1 && p.charAt(p.length - 1) === "/") {
    p = p.slice(0, -1);
  }
  var tabs = cfg[p];
  if (!tabs || document.getElementById("wac-merged-tabs")) {
    return;
  }

  var h1 = document.querySelector("h1,h2");
  var anchor = h1 ? (h1.closest(".box,.card,main") || h1) : document.body.firstElementChild;
  if (!anchor || !anchor.parentElement) {
    return;
  }

  var bar = document.createElement("div");
  bar.id = "wac-merged-tabs";
  bar.setAttribute("role", "tablist");
  bar.setAttribute("aria-label", "Section tabs");

  var note = document.createElement("div");
  note.id = "wac-merged-tab-note";

  var btns = [];
  var panels = Array.prototype.slice.call(document.querySelectorAll(".box,.card,section")).filter(function (el) {
    return el !== bar && el !== anchor && !el.contains(bar) && !anchor.contains(el) && !el.querySelector('a[href="/terms"]');
  });

  function activate(key, push) {
    var chosen = tabs[0];
    tabs.forEach(function (t) {
      if (t[0] === key) {
        chosen = t;
      }
    });
    btns.forEach(function (b) {
      b.setAttribute("aria-selected", b.dataset.tab === chosen[0] ? "true" : "false");
    });
    var matched = 0;
    if (panels.length >= 2) {
      panels.forEach(function (el) {
        var txt = (el.textContent || "").toLowerCase();
        var hit = chosen[3].some(function (kw) {
          return txt.indexOf(kw) !== -1;
        });
        if (hit) {
          matched++;
        }
        el.dataset.wacHit = hit ? "1" : "0";
      });
      panels.forEach(function (el) {
        if (matched > 0 && el.dataset.wacHit === "0") {
          el.classList.add("wac-tab-hidden");
        } else {
          el.classList.remove("wac-tab-hidden");
        }
      });
    }
    note.textContent = chosen[1] + " — " + chosen[2];
    if (push && window.history && history.replaceState) {
      var u = new URL(location.href);
      u.searchParams.set("tab", chosen[0]);
      history.replaceState(null, "", u.toString());
    }
  }

  tabs.forEach(function (t) {
    var b = document.createElement("button");
    b.type = "button";
    b.className = "wac-mtab";
    b.dataset.tab = t[0];
    b.setAttribute("role", "tab");
    b.textContent = t[1];
    b.onclick = function () {
      activate(t[0], true);
    };
    btns.push(b);
    bar.appendChild(b);
  });

  bar.appendChild(note);
  anchor.parentElement.insertBefore(bar, anchor.nextSibling);

  var qp = new URLSearchParams(location.search).get("tab") || "";
  if (qp === "credits") {
    qp = "payments";
  }
  activate(qp || tabs[0][0], false);
})();

(function () {
  function applySheet1Inline() {
    var desk = document.getElementById("wac-auth-desk");
    if (desk) {
      desk.style.setProperty("background", "#064e3b", "important");
      desk.style.setProperty("background-color", "#064e3b", "important");
      desk.style.setProperty("color", "#ffffff", "important");
      desk.querySelectorAll("input").forEach(function (inp) {
        inp.style.setProperty("background", "#ffffff", "important");
        inp.style.setProperty("background-color", "#ffffff", "important");
        inp.style.setProperty("color", "#000000", "important");
        inp.style.setProperty("-webkit-text-fill-color", "#000000", "important");
      });
      desk.querySelectorAll("button").forEach(function (btn) {
        btn.style.setProperty("background", "#15803d", "important");
        btn.style.setProperty("background-color", "#15803d", "important");
        btn.style.setProperty("color", "#ffffff", "important");
        btn.style.setProperty("-webkit-text-fill-color", "#ffffff", "important");
      });
    }

    var pad = window.innerWidth >= 1024 ? "24px" : "18px";
    var isLegal = ["/privacy", "/terms", "/disclaimer", "/ads-policy"].indexOf(location.pathname) !== -1;
    document.querySelectorAll(".card,.box,.panel,.modal,.drawer,.menu,.form-card,.ad-space,.sector-card,.tender-card,.agency-card,.guide-card,.trust-card,.portal-card,.admin-card").forEach(function (el) {
      el.style.setProperty("padding-left", pad, "important");
      el.style.setProperty("padding-right", pad, "important");
      el.style.setProperty("text-align", "center", "important");
    });
    if (isLegal) {
      document.querySelectorAll("p").forEach(function (p) {
        if ((p.textContent || "").trim().length > 90) {
          p.style.setProperty("text-align", "left", "important");
        }
      });
    }

    var colors = {
      B1: "#eab308",
      B2: "#fb923c",
      B3: "#38bdf8",
      B4: "#a78bfa",
      B5: "#10b981",
      B6: "#fb7185"
    };
    document.querySelectorAll("div,section,article").forEach(function (el) {
      var head = (el.firstElementChild && el.firstElementChild.textContent || "").trim();
      Object.keys(colors).forEach(function (code) {
        if (head.indexOf(code + " - ") === 0) {
          el.style.setProperty("border-left", "6px solid " + colors[code], "important");
        }
      });
    });
  }

  applySheet1Inline();
  setTimeout(applySheet1Inline, 300);
  window.addEventListener("resize", applySheet1Inline);
})();
