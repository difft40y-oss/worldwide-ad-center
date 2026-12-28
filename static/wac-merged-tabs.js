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
      ["campaigns", "Live Campaigns", "Approved campaigns running across active slots B1-B6 on WAC (tenders live under the Tenders tab).", ["campaign", "slot", "b1", "b2", "b3", "b4", "b5", "b6"]],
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
  if (tabs && !document.getElementById("wac-merged-tabs")) {
    var h1 = document.querySelector("h1,h2");
    var anchor = h1 ? (h1.closest(".box,.card,main") || h1) : document.body.firstElementChild;
    if (anchor && anchor.parentElement) {
      var bar = document.createElement("div");
      bar.id = "wac-merged-tabs";
      bar.setAttribute("role", "tablist");
      bar.setAttribute("aria-label", "Section tabs");

      var note = document.createElement("div");
      note.id = "wac-merged-tab-note";
      note.style.cssText = "width:100%;font-size:13px;color:#f8fafc;text-align:center;margin-top:8px;";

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
          var active = b.dataset.tab === chosen[0];
          b.setAttribute("aria-selected", active ? "true" : "false");
          b.style.setProperty("background", active ? "#15803d" : "#0f172a", "important");
          b.style.setProperty("color", "#ffffff", "important");
          b.style.setProperty("-webkit-text-fill-color", "#ffffff", "important");
          b.style.setProperty("border", active ? "1px solid #22c55e" : "1px solid #64748b", "important");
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
    }
  }

  function applyAllFixes() {
    var nepalRx = /\b(Nepal|Janakpur|Lumbini|Butwal|Bhairahawa|Sudurpashchim|Dhangadhi|Madhesh|Koshi|Biratnagar|Gandaki|Bagmati|Karnali|Surkhet|Jumla|Kathmandu|Pokhara|PPMO)\b/i;

    document.querySelectorAll("div,section,article,li").forEach(function (card) {
      var t = card.textContent || "";
      if (t.indexOf("BID-") === -1) {
        return;
      }
      var hasInnerBid = Array.prototype.some.call(card.children, function (ch) {
        return (ch.textContent || "").indexOf("BID-") !== -1;
      });
      if (hasInnerBid) {
        return;
      }
      if (p === "/directory" || nepalRx.test(t) || /BID-972(?:17|18|19|20|21|22)/.test(t)) {
        card.style.setProperty("display", "none", "important");
      }
    });

    var seenBids = {};
    document.querySelectorAll("div,section,article").forEach(function (card) {
      if (card.style.display === "none") {
        return;
      }
      var m = (card.textContent || "").match(/\b(BID-\d+)\b/);
      if (!m) {
        return;
      }
      var hasInnerBid = Array.prototype.some.call(card.children, function (ch) {
        return /\bBID-\d+\b/.test(ch.textContent || "");
      });
      if (hasInnerBid) {
        return;
      }
      if (seenBids[m[1]]) {
        card.style.setProperty("display", "none", "important");
      } else {
        seenBids[m[1]] = true;
      }
    });

    document.querySelectorAll('[data-block^="B"],.wac-b1,.wac-b2,.wac-b3,.wac-b4,.wac-b5,.wac-b6,div,section,article').forEach(function (el) {
      var cs = window.getComputedStyle(el);
      if (parseFloat(cs.borderLeftWidth) >= 2 && cs.borderLeftStyle !== "none") {
        el.style.setProperty("border-left", "0px none transparent", "important");
      }
      if (cs.boxShadow && /inset\s+[2-9]px\s+0px/i.test(cs.boxShadow)) {
        el.style.setProperty("box-shadow", "none", "important");
      }
      if (el.children.length === 0 && (el.textContent || "").trim() === "" && el.offsetHeight > 0 && el.offsetHeight <= 64 && parseFloat(cs.borderLeftWidth) >= 1) {
        el.style.setProperty("display", "none", "important");
      }
    });

    document.querySelectorAll('input[type="range"]').forEach(function (rng) {
      if (String(rng.value) === "500" && !rng.dataset.wacDefaulted) {
        rng.dataset.wacDefaulted = "1";
        rng.value = "20";
        rng.dispatchEvent(new Event("input", { bubbles: true }));
        rng.dispatchEvent(new Event("change", { bubbles: true }));
      }
    });

    var seenMenu = {};
    document.querySelectorAll('[role="menu"] a,[role="menu"] button,.menu a,.menu button,[id*="menu" i] a,[id*="menu" i] button').forEach(function (el) {
      var key = ((el.getAttribute("href") || "") + "|" + (el.textContent || "").replace(/\s+/g, " ").trim()).toLowerCase();
      if (key === "|" || key.indexOf("×") !== -1) {
        return;
      }
      if (seenMenu[key]) {
        el.style.setProperty("display", "none", "important");
      } else {
        seenMenu[key] = true;
      }
    });

    document.querySelectorAll("select").forEach(function (sel) {
      sel.style.setProperty("width", "100%", "important");
      sel.style.setProperty("max-width", "100%", "important");
      sel.style.setProperty("display", "block", "important");
      if (sel.dataset.wacOverlayAttached === "1") {
        return;
      }
      sel.dataset.wacOverlayAttached = "1";
      function openSelectOverlay(ev) {
        ev.preventDefault();
        ev.stopPropagation();
        var existing = document.getElementById("wac-lang-modal");
        if (existing) {
          existing.remove();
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
        x.setAttribute("aria-label", "Close selector");
        x.textContent = "×";
        x.style.cssText = "position:fixed;top:12px;right:18px;background:transparent;border:0;box-shadow:none;color:#ffffff;font-size:30px;line-height:1;padding:4px;margin:0;cursor:pointer;z-index:100001;";
        x.onclick = function () {
          ov.remove();
        };
        ov.appendChild(x);

        Array.prototype.slice.call(sel.options).forEach(function (opt) {
          var row = document.createElement("span");
          row.className = "wac-lang-opt";
          row.setAttribute("role", "option");
          row.setAttribute("tabindex", "0");
          var active = opt.value === sel.value;
          row.dataset.selected = active ? "1" : "0";
          row.textContent = opt.textContent;
          row.style.cssText = "display:block;width:100%;margin:0 0 8px 0;padding:13px 14px;border-radius:10px;background:" + (active ? "#15803d" : "#0f172a") + ";color:#ffffff;border:1px solid " + (active ? "#22c55e" : "#334155") + ";text-align:center;font-size:16px;line-height:22px;cursor:pointer;box-sizing:border-box;";
          row.onclick = function () {
            sel.value = opt.value;
            sel.dispatchEvent(new Event("change", { bubbles: true }));
            ov.remove();
          };
          ov.appendChild(row);
        });

        document.body.appendChild(ov);
      }
      sel.addEventListener("mousedown", openSelectOverlay, true);
      sel.addEventListener("touchstart", openSelectOverlay, { capture: true, passive: false });
    });
  }

  applyAllFixes();
  setTimeout(applyAllFixes, 350);
  document.addEventListener("click", function () {
    setTimeout(applyAllFixes, 60);
  });
})();
