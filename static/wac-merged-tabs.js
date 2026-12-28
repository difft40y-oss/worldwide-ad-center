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

(function () {
  function fixScreenshotFindings() {
    document.querySelectorAll(".wac-mtab").forEach(function (b) {
      var active = b.getAttribute("aria-selected") === "true";
      b.style.setProperty("background", active ? "#15803d" : "#0f172a", "important");
      b.style.setProperty("background-color", active ? "#15803d" : "#0f172a", "important");
      b.style.setProperty("background-image", "none", "important");
      b.style.setProperty("color", "#ffffff", "important");
      b.style.setProperty("-webkit-text-fill-color", "#ffffff", "important");
      b.style.setProperty("border", active ? "1px solid #22c55e" : "1px solid #64748b", "important");
    });

    var note = document.getElementById("wac-merged-tab-note");
    if (note) {
      note.style.setProperty("color", "#f8fafc", "important");
      note.style.setProperty("-webkit-text-fill-color", "#f8fafc", "important");
      note.style.setProperty("text-align", "center", "important");
      note.style.setProperty("margin-top", "8px", "important");
    }

    var nowMs = Date.now();
    document.querySelectorAll("div,section,article").forEach(function (card) {
      var txt = card.textContent || "";
      if (txt.indexOf("BID-") === -1 || txt.indexOf("Deadline:") === -1) {
        return;
      }
      if (card.querySelectorAll("div").length > 6) {
        return;
      }
      var m = txt.match(/Deadline:\s*(\d{4}-\d{2}-\d{2})(?:,\s*(\d{1,2}:\d{2})\s*(AM|PM))?/i);
      if (m) {
        var parts = m[1].split("-");
        var hr = 23;
        var mn = 59;
        if (m[2]) {
          var hm = m[2].split(":");
          hr = parseInt(hm[0], 10);
          mn = parseInt(hm[1], 10);
          if (m[3] && m[3].toUpperCase() === "PM" && hr < 12) {
            hr += 12;
          }
          if (m[3] && m[3].toUpperCase() === "AM" && hr === 12) {
            hr = 0;
          }
        }
        var offsetMin = /UTC/i.test(txt) ? 0 : 345;
        var dueUtc = Date.UTC(parseInt(parts[0], 10), parseInt(parts[1], 10) - 1, parseInt(parts[2], 10), hr, mn) - offsetMin * 60000;
        if (dueUtc < nowMs) {
          card.style.setProperty("display", "none", "important");
          return;
        }
        if (!/(UTC|NPT|GMT)/i.test(m[0])) {
          card.querySelectorAll("*").forEach(function (n) {
            if (n.children.length === 0 && /Deadline:\s*\d{4}-\d{2}-\d{2}/.test(n.textContent || "") && !/(UTC|NPT|GMT)/i.test(n.textContent || "")) {
              n.textContent = n.textContent.trim() + " NPT (UTC+5:45)";
            }
          });
        }
      }
      card.querySelectorAll("button,a").forEach(function (btn) {
        if ((btn.textContent || "").trim() === "View Official Source") {
          var cnt = btn.getAttribute("data-cnt") || "";
          if (cnt.indexOf("http") !== 0) {
            btn.textContent = "View Notice Contact";
          }
        }
      });
    });

    var modal = document.getElementById("bidModal");
    if (modal) {
      modal.style.setProperty("background", "rgba(2, 6, 23, 0.90)", "important");
      var inner = modal.firstElementChild;
      if (inner) {
        inner.style.setProperty("background", "#0f172a", "important");
        inner.style.setProperty("background-color", "#0f172a", "important");
        inner.style.setProperty("color", "#ffffff", "important");
        inner.style.setProperty("text-align", "center", "important");
        inner.style.setProperty("padding-left", "18px", "important");
        inner.style.setProperty("padding-right", "18px", "important");
      }
      var cntBox = document.getElementById("bmContact");
      if (cntBox) {
        cntBox.style.setProperty("background", "#020617", "important");
        cntBox.style.setProperty("color", "#5eead4", "important");
        cntBox.style.setProperty("-webkit-text-fill-color", "#5eead4", "important");
        cntBox.style.setProperty("word-break", "normal", "important");
        cntBox.style.setProperty("overflow-wrap", "anywhere", "important");
        cntBox.style.setProperty("text-align", "center", "important");
      }
      modal.querySelectorAll("button,a").forEach(function (el) {
        if ((el.textContent || "").trim() === "×") {
          return;
        }
        el.style.setProperty("background", "#15803d", "important");
        el.style.setProperty("background-image", "none", "important");
        el.style.setProperty("color", "#ffffff", "important");
        el.style.setProperty("-webkit-text-fill-color", "#ffffff", "important");
        el.style.setProperty("text-align", "center", "important");
      });
      if (inner && !document.getElementById("bmDisclaimer")) {
        var disc = document.createElement("p");
        disc.id = "bmDisclaimer";
        disc.textContent = "WAC is not the issuer. Verify terms and deadlines directly with the issuing organization.";
        disc.style.cssText = "font-size:12px;color:#cbd5e1;margin:10px 0 0 0;text-align:center;";
        inner.appendChild(disc);
      }
    }

    document.querySelectorAll(".wac-b1 *,.wac-b2 *,.wac-b3 *,.wac-b4 *,.wac-b5 *,.wac-b6 *").forEach(function (ch) {
      ch.style.setProperty("text-align", "center", "important");
      ch.style.setProperty("margin-left", "0", "important");
      ch.style.setProperty("text-indent", "0", "important");
    });
  }

  fixScreenshotFindings();
  setTimeout(fixScreenshotFindings, 350);
  document.addEventListener("click", function () {
    setTimeout(fixScreenshotFindings, 40);
  });
})();

(function () {
  function applySixRefinements() {
    var blockColors = {
      "wac-b1": "#eab308",
      "wac-b2": "#fb923c",
      "wac-b3": "#38bdf8",
      "wac-b4": "#a78bfa",
      "wac-b5": "#10b981",
      "wac-b6": "#fb7185"
    };
    Object.keys(blockColors).forEach(function (cls) {
      document.querySelectorAll("." + cls).forEach(function (el) {
        el.style.setProperty("border-left", "0.5px solid " + blockColors[cls], "important");
      });
    });

    var path = location.pathname || "/";
    while (path.length > 1 && path.charAt(path.length - 1) === "/") {
      path = path.slice(0, -1);
    }
    if (path !== "/") {
      var seenBlocks = {};
      document.querySelectorAll(".wac-b1,.wac-b2,.wac-b3,.wac-b4,.wac-b5,.wac-b6").forEach(function (el) {
        var codeMatch = (el.textContent || "").match(/\b(B[1-6])\s*-/);
        var code = codeMatch ? codeMatch[1] : el.className;
        if (seenBlocks[code]) {
          el.style.setProperty("display", "none", "important");
        } else {
          seenBlocks[code] = true;
        }
      });
    }

    var seenMenuKeys = {};
    document.querySelectorAll('[role="menu"] a,[role="menu"] button,.menu a,.menu button,[id*="menu" i] a,[id*="menu" i] button').forEach(function (item) {
      var txt = (item.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
      var href = (item.getAttribute("href") || "").trim().toLowerCase();
      var key = href || txt;
      if (!key || key === "×" || key === "x" || txt === "menu") {
        return;
      }
      if (seenMenuKeys[key]) {
        item.style.setProperty("display", "none", "important");
      } else {
        seenMenuKeys[key] = true;
      }
    });

    document.querySelectorAll("select").forEach(function (sel) {
      var txt = sel.textContent || "";
      if (txt.indexOf("English") === -1) {
        return;
      }
      if (sel.parentElement && !sel.parentElement.querySelector(".wac-lang-close")) {
        var xBtn = document.createElement("button");
        xBtn.type = "button";
        xBtn.className = "wac-lang-close";
        xBtn.setAttribute("aria-label", "Close language menu");
        xBtn.textContent = "×";
        xBtn.style.cssText = "min-width:44px;min-height:44px;padding:0 10px;margin-left:6px;background:#0f172a;color:#ffffff;border:1px solid #64748b;border-radius:8px;font-size:20px;line-height:1;cursor:pointer;flex-shrink:0;";
        xBtn.onclick = function () {
          sel.blur();
          if (document.activeElement && document.activeElement.blur) {
            document.activeElement.blur();
          }
        };
        sel.parentElement.insertBefore(xBtn, sel.nextSibling);
      }
    });

    var nepalTerms = /\b(Nepal|Lumbini|Butwal|Bhairahawa|Sudurpashchim|Dhangadhi|Madhesh|Koshi|Biratnagar|Gandaki|Bagmati|Karnali|Surkhet|Jumla|Kathmandu|Pokhara|PPMO)\b/i;
    document.querySelectorAll("div,section,article").forEach(function (card) {
      var t = card.textContent || "";
      if (t.indexOf("BID-") !== -1 && nepalTerms.test(t) && card.querySelectorAll("div").length <= 6) {
        card.style.setProperty("display", "none", "important");
      }
    });

    document.querySelectorAll("option").forEach(function (opt) {
      if (/\bNPR\b/i.test((opt.value || "") + " " + (opt.textContent || ""))) {
        opt.remove();
      }
    });
    var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false);
    var node;
    while ((node = walker.nextNode())) {
      if (node.nodeValue && /\bNPR\b/i.test(node.nodeValue)) {
        node.nodeValue = node.nodeValue
          .replace(/≈\s*[\d,.]+\s*NPR\s*\([^)]*\)/gi, "(USD Master Reference)")
          .replace(/\bNPR\b/gi, "USD");
      }
    }
  }

  applySixRefinements();
  setTimeout(applySixRefinements, 350);
  document.addEventListener("click", function () {
    setTimeout(applySixRefinements, 60);
  });
})();

(function () {
  function applyCleanScreenshotFixes() {
    document.querySelectorAll(".wac-lang-close").forEach(function (el) {
      el.remove();
    });

    document.querySelectorAll('[data-block^="B"],.wac-b1,.wac-b2,.wac-b3,.wac-b4,.wac-b5,.wac-b6').forEach(function (el) {
      el.style.setProperty("border-left", "none", "important");
      el.style.setProperty("border-left-width", "0px", "important");
      el.querySelectorAll("*").forEach(function (ch) {
        ch.style.setProperty("border-left", "none", "important");
        ch.style.setProperty("border-left-width", "0px", "important");
      });
      if ((el.textContent || "").trim() === "") {
        el.style.setProperty("display", "none", "important");
      }
    });

    var nepalRx = /\b(Nepal|Janakpur|Lumbini|Butwal|Bhairahawa|Sudurpashchim|Dhangadhi|Madhesh|Koshi|Biratnagar|Gandaki|Bagmati|Karnali|Surkhet|Jumla|Kathmandu|Pokhara|PPMO)\b/i;
    document.querySelectorAll("div,section,article").forEach(function (card) {
      var t = card.textContent || "";
      if (t.indexOf("BID-") === -1 || !nepalRx.test(t)) {
        return;
      }
      var hasChildBid = Array.prototype.some.call(card.children, function (ch) {
        return (ch.textContent || "").indexOf("BID-") !== -1;
      });
      if (!hasChildBid) {
        card.style.setProperty("display", "none", "important");
      }
    });

    document.querySelectorAll("div,span,h2,h3,strong,b").forEach(function (el) {
      if (el.children.length === 0 && (el.textContent || "").trim() === "Menu") {
        var box = el.closest("div.box,div");
        if (box && (box.textContent || "").indexOf("INSTANT ALERTS") !== -1) {
          el.textContent = "Alerts";
        }
      }
    });

    document.querySelectorAll("select").forEach(function (sel) {
      if ((sel.textContent || "").indexOf("English") === -1) {
        return;
      }
      sel.style.setProperty("width", "100%", "important");
      sel.style.setProperty("max-width", "100%", "important");
      sel.style.setProperty("display", "block", "important");
      if (sel.dataset.wacCustomLang === "1") {
        return;
      }
      sel.dataset.wacCustomLang = "1";
      function openCustomLangOverlay(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        if (document.getElementById("wac-lang-modal")) {
          return;
        }
        var ov = document.createElement("div");
        ov.id = "wac-lang-modal";
        ov.setAttribute("role", "dialog");
        ov.setAttribute("aria-modal", "true");
        ov.style.cssText = "position:fixed;inset:0;z-index:99999;background:rgba(2,6,23,0.96);overflow-y:auto;padding:56px 18px 28px 18px;box-sizing:border-box;";

        var closeX = document.createElement("button");
        closeX.type = "button";
        closeX.setAttribute("aria-label", "Close language menu");
        closeX.textContent = "×";
        closeX.style.cssText = "position:fixed;top:14px;right:18px;background:transparent !important;background-color:transparent !important;border:0 !important;box-shadow:none !important;color:#ffffff !important;-webkit-text-fill-color:#ffffff !important;font-size:28px;line-height:1;min-width:0 !important;min-height:0 !important;padding:4px 6px !important;margin:0;cursor:pointer;z-index:100000;";
        closeX.onclick = function () {
          ov.remove();
        };
        ov.appendChild(closeX);

        Array.prototype.slice.call(sel.options).forEach(function (opt) {
          var row = document.createElement("button");
          row.type = "button";
          var selected = opt.value === sel.value;
          row.textContent = opt.textContent;
          row.style.cssText = "display:block;width:100%;margin:0 0 8px 0;padding:12px 14px;border-radius:10px;text-align:center;font-size:16px;cursor:pointer;border:1px solid " + (selected ? "#22c55e" : "#334155") + ";background:" + (selected ? "#15803d" : "#0f172a") + ";color:#ffffff;-webkit-text-fill-color:#ffffff;";
          row.onclick = function () {
            sel.value = opt.value;
            sel.dispatchEvent(new Event("change", { bubbles: true }));
            ov.remove();
          };
          ov.appendChild(row);
        });

        document.body.appendChild(ov);
      }
      sel.addEventListener("mousedown", openCustomLangOverlay);
      sel.addEventListener("touchstart", openCustomLangOverlay, { passive: false });
    });
  }

  applyCleanScreenshotFixes();
  setTimeout(applyCleanScreenshotFixes, 380);
  document.addEventListener("click", function () {
    setTimeout(applyCleanScreenshotFixes, 80);
  });
})();

(function () {
  function stripLeftPaintAndEmptyShells() {
    document.querySelectorAll("div,section,article").forEach(function (el) {
      var cs = window.getComputedStyle(el);
      if (parseFloat(cs.borderLeftWidth) >= 3 && cs.borderLeftStyle !== "none") {
        el.style.setProperty("border-left", "0px none transparent", "important");
      }
      if (el.children.length === 0 && (el.textContent || "").trim() === "" && parseFloat(cs.borderLeftWidth) >= 2) {
        el.style.setProperty("display", "none", "important");
      }
    });

    document.querySelectorAll("select").forEach(function (sel) {
      if ((sel.textContent || "").indexOf("English") === -1) {
        return;
      }
      if (sel.dataset.wacSpanLang === "1") {
        return;
      }
      sel.dataset.wacSpanLang = "1";
      function openBareLangSheet(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        var old = document.getElementById("wac-lang-modal");
        if (old) {
          old.remove();
        }
        var ov = document.createElement("div");
        ov.id = "wac-lang-modal";
        ov.setAttribute("role", "dialog");
        ov.setAttribute("aria-modal", "true");
        ov.style.cssText = "position:fixed;inset:0;z-index:100000;background:#020617;overflow-y:auto;padding:56px 18px 28px 18px;box-sizing:border-box;";

        var x = document.createElement("span");
        x.id = "wac-lang-close-bare";
        x.setAttribute("role", "button");
        x.setAttribute("tabindex", "0");
        x.setAttribute("aria-label", "Close language menu");
        x.textContent = "×";
        x.onclick = function () {
          ov.remove();
        };
        ov.appendChild(x);

        Array.prototype.slice.call(sel.options).forEach(function (opt) {
          var row = document.createElement("span");
          row.className = "wac-lang-opt";
          row.setAttribute("role", "option");
          row.setAttribute("tabindex", "0");
          row.dataset.selected = opt.value === sel.value ? "1" : "0";
          row.textContent = opt.textContent;
          row.onclick = function () {
            sel.value = opt.value;
            sel.dispatchEvent(new Event("change", { bubbles: true }));
            ov.remove();
          };
          ov.appendChild(row);
        });
        document.body.appendChild(ov);
      }
      sel.addEventListener("mousedown", openBareLangSheet, true);
      sel.addEventListener("touchstart", openBareLangSheet, { capture: true, passive: false });
    });
  }

  stripLeftPaintAndEmptyShells();
  setTimeout(stripLeftPaintAndEmptyShells, 420);
})();
