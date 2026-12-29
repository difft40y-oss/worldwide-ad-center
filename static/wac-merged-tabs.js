(function () {
  var cfg = {
    "/status": [
      ["status", "Status", "Enter an AD, BID, MSG, or BLK ID to check live status and dates only.", ["status", "lookup", "id"]],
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
      note.style.cssText = "width:100%;font-size:13px;line-height:19px;opacity:1;color:#f8fafc;text-align:center;margin-top:8px;";

      var btns = [];
      var panels = Array.prototype.slice.call(document.querySelectorAll(".box,.card,section")).filter(function (el) {
        return el !== bar && el !== anchor && !el.contains(bar) && !anchor.contains(el) && !el.querySelector('a[href="/terms"],input,form,select,textarea');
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
          b.style.setProperty("background-image", "none", "important");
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
        note.style.setProperty("color", "#f8fafc", "important");
        note.style.setProperty("-webkit-text-fill-color", "#f8fafc", "important");
        note.style.setProperty("opacity", "1", "important");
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
      var langSel = document.querySelector('select'); var hdrBox = langSel ? langSel.closest('.box,.card') : null; if (hdrBox && hdrBox.parentElement) { hdrBox.parentElement.insertBefore(bar, hdrBox.nextSibling); } else { anchor.parentElement.insertBefore(bar, anchor.nextSibling); }

      var qp = new URLSearchParams(location.search).get("tab") || "";
      if (qp === "credits") {
        qp = "payments";
      }
      activate(qp || tabs[0][0], false);
    }
  }

  function refineAccountDesk() {
    var desk = document.getElementById("wac-auth-desk");
    if (!desk) {
      return;
    }
    desk.style.setProperty("position", "relative", "important");
    desk.style.setProperty("background", "#064e3b", "important");
    desk.style.setProperty("background-color", "#064e3b", "important");
    desk.style.setProperty("color", "#ffffff", "important");
    desk.style.setProperty("padding-top", "38px", "important");

    if (!document.getElementById("wac-auth-close-x")) {
      var cx = document.createElement("span");
      cx.id = "wac-auth-close-x";
      cx.setAttribute("role", "button");
      cx.setAttribute("tabindex", "0");
      cx.setAttribute("aria-label", "Close account panel");
      cx.textContent = "×";
      cx.style.cssText = "position:absolute;top:8px;right:14px;background:transparent;border:0;box-shadow:none;color:#ffffff;font-size:26px;line-height:1;padding:2px 4px;margin:0;cursor:pointer;z-index:5;";
      cx.onclick = function () {
        desk.style.setProperty("display", "none", "important");
      };
      desk.appendChild(cx);
    }

    var pwTab = document.getElementById("wacTabPw");
    var pwCur = document.getElementById("wacAuthPw");
    var pwNew = document.getElementById("wacAuthPwNew");
    var emInp = document.getElementById("wacAuthEmail");
    var subBtn = document.getElementById("wacAuthSubmit");
    var msgEl = document.getElementById("wacAuthMsg");

    if (pwCur && !localStorage.getItem("wac_adv_email") && /Current password/i.test(pwCur.placeholder || "")) {
      pwCur.placeholder = "Set password (min 8 chars)";
      if (pwNew) {
        pwNew.placeholder = "Confirm password (min 8 chars)";
      }
      if (subBtn && /Update Password/i.test(subBtn.textContent || "")) {
        subBtn.textContent = "Save Password & Create Account";
      }
    }

    if (pwTab && pwCur && pwNew && subBtn && !pwTab.dataset.wacSmartPw) {
      pwTab.dataset.wacSmartPw = "1";
      pwTab.addEventListener("click", function () {
        if (!localStorage.getItem("wac_adv_email")) {
          pwCur.placeholder = "Set password (min 8 chars)";
          pwNew.placeholder = "Confirm password (min 8 chars)";
          subBtn.textContent = "Save Password & Create Account";
        }
      });
      subBtn.addEventListener("click", function (ev) {
        if (!localStorage.getItem("wac_adv_email") && subBtn.textContent === "Save Password & Create Account") {
          ev.stopImmediatePropagation();
          var em = emInp ? (emInp.value || "").trim() : "";
          var p1 = pwCur.value || "";
          var p2 = pwNew.value || "";
          if (em.indexOf("@") === -1) {
            if (msgEl) {
              msgEl.textContent = "Enter a valid email address first.";
            }
            return;
          }
          if (p1.length < 8 || p1 !== p2) {
            if (msgEl) {
              msgEl.textContent = "Enter matching passwords (at least 8 characters).";
            }
            return;
          }
          fetch("/api/v1/auth/signup", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email: em, password: p1 })
          }).then(function (r) {
            return r.json().then(function (d) {
              return { ok: r.ok, d: d };
            });
          }).then(function (res) {
            if (!res.ok) {
              if (msgEl) {
                msgEl.textContent = res.d.detail || "Could not create account.";
              }
              return;
            }
            localStorage.setItem("wac_adv_token", res.d.token || "");
            localStorage.setItem("wac_adv_email", res.d.email || em);
            subBtn.textContent = "Sign Out";
            if (msgEl) {
              msgEl.textContent = "registered: " + (res.d.email || em);
            }
          });
        }
      }, true);
    }
  }

  function styleBidModalDark() {
    var modal = document.getElementById("bidModal");
    if (!modal) {
      return;
    }
    modal.style.setProperty("background", "rgba(2, 6, 23, 0.92)", "important");
    modal.style.setProperty("background-color", "rgba(2, 6, 23, 0.92)", "important");
    var card = modal.firstElementChild;
    if (card) {
      card.style.setProperty("background", "#0f172a", "important");
      card.style.setProperty("background-color", "#0f172a", "important");
      card.style.setProperty("color", "#ffffff", "important");
      card.style.setProperty("border", "1px solid #38bdf8", "important");
      card.style.setProperty("text-align", "center", "important");
      card.style.setProperty("padding-left", "18px", "important");
      card.style.setProperty("padding-right", "18px", "important");
    }
    var cnt = document.getElementById("bmContact");
    if (cnt) {
      cnt.style.setProperty("background", "#020617", "important");
      cnt.style.setProperty("background-color", "#020617", "important");
      cnt.style.setProperty("color", "#5eead4", "important");
      cnt.style.setProperty("-webkit-text-fill-color", "#5eead4", "important");
      cnt.style.setProperty("word-break", "normal", "important");
      cnt.style.setProperty("overflow-wrap", "break-word", "important");
      cnt.style.setProperty("text-align", "center", "important");
    }
    modal.querySelectorAll("button,a").forEach(function (el) {
      var tx = (el.textContent || "").trim();
      if (tx === "×") {
        el.style.setProperty("background", "transparent", "important");
        el.style.setProperty("border", "0", "important");
        el.style.setProperty("box-shadow", "none", "important");
        el.style.setProperty("color", "#ffffff", "important");
        el.style.setProperty("-webkit-text-fill-color", "#ffffff", "important");
        return;
      }
      el.style.setProperty("background", "#15803d", "important");
      el.style.setProperty("background-color", "#15803d", "important");
      el.style.setProperty("background-image", "none", "important");
      el.style.setProperty("color", "#ffffff", "important");
      el.style.setProperty("-webkit-text-fill-color", "#ffffff", "important");
      el.style.setProperty("text-align", "center", "important");
    });
    if (card && !document.getElementById("bmDisclaimer")) {
      var disc = document.createElement("p");
      disc.id = "bmDisclaimer";
      disc.textContent = "WAC is not the issuer. Verify directly with the issuing organization.";
      disc.style.cssText = "font-size:12px;line-height:18px;color:#cbd5e1;margin:10px 0 0 0;text-align:center;";
      card.appendChild(disc);
    }
  }

  function applyAllFixes() {
    refineAccountDesk();
    styleBidModalDark();

    var noteEl = document.getElementById("wac-merged-tab-note");
    if (noteEl) {
      noteEl.style.setProperty("color", "#f8fafc", "important");
      noteEl.style.setProperty("-webkit-text-fill-color", "#f8fafc", "important");
      noteEl.style.setProperty("opacity", "1", "important");
    }

    document.querySelectorAll("div,span,h2,h3,strong,b").forEach(function (el) {
      if (el.children.length === 0 && (el.textContent || "").trim() === "Menu") {
        var box = el.closest("div.box,div");
        if (box && (box.textContent || "").indexOf("INSTANT ALERTS") !== -1) {
          el.textContent = "Alerts";
        }
      }
    });

    var nepalRx = /\b(Nepal|Janakpur|Lumbini|Butwal|Bhairahawa|Sudurpashchim|Dhangadhi|Madhesh|Koshi|Biratnagar|Gandaki|Bagmati|Karnali|Surkhet|Jumla|Kathmandu|Pokhara|PPMO)\b|BID-972(?:17|18|19|20|21|22)/i;
    document.querySelectorAll("div,section,article,li").forEach(function (card) {
      var t = card.textContent || "";
      if (t.indexOf("BID-") === -1 && !/Deadline:\s*\d{4}-\d{2}-\d{2}/.test(t)) {
        return;
      }
      var hasInner = Array.prototype.some.call(card.children, function (ch) {
        var ct = ch.textContent || "";
        return ct.indexOf("BID-") !== -1 || /Deadline:\s*\d{4}-\d{2}-\d{2}/.test(ct);
      });
      if (hasInner) {
        return;
      }
      if (p === "/directory" || nepalRx.test(t)) {
        card.style.setProperty("display", "none", "important");
      }
    });

    var seenBids = {};
    document.querySelectorAll("div,section,article,li").forEach(function (card) {
      if (card.style.display === "none") {
        return;
      }
      var m = (card.textContent || "").match(/\b(BID-\d+)\b/);
      if (!m) {
        return;
      }
      var hasInner = Array.prototype.some.call(card.children, function (ch) {
        return /\bBID-\d+\b/.test(ch.textContent || "");
      });
      if (hasInner) {
        return;
      }
      if (seenBids[m[1]]) {
        card.style.setProperty("display", "none", "important");
      } else {
        seenBids[m[1]] = true;
      }
    });

    if (p !== "/") {
      var seenBlocks = {};
      document.querySelectorAll("div,section,article").forEach(function (el) {
        var m = (el.textContent || "").trim().match(/^(B[1-6])\s*-\s*(Top Home|Mid Directory|Side Guide|Bottom Home|Category Spotlight|Footer Showcase)/);
        if (!m) {
          return;
        }
        if (seenBlocks[m[1]]) {
          el.style.setProperty("display", "none", "important");
        } else {
          seenBlocks[m[1]] = true;
        }
      });
    }

    var seenMenu = {};
    document.querySelectorAll("a,button").forEach(function (el) {
      if (!el.closest('[role="menu"],.menu,[id*="menu" i],[id*="drawer" i]')) {
        return;
      }
      var label = (el.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
      var href = (el.getAttribute("href") || "").trim().toLowerCase();
      if (!label || label === "×" || label === "x" || label === "menu" || label === "alerts") {
        return;
      }
      var key = href ? href : label;
      if (seenMenu[key]) {
        el.style.setProperty("display", "none", "important");
      } else {
        seenMenu[key] = true;
      }
    });

    document.querySelectorAll("option").forEach(function (opt) {
      if (/\bNPR\b/i.test((opt.value || "") + " " + (opt.textContent || ""))) {
        opt.remove();
      }
    });

    document.querySelectorAll("select").forEach(function (sel) {
      sel.style.setProperty("width", "100%", "important");
      sel.style.setProperty("max-width", "100%", "important");
      sel.style.setProperty("margin-left", "auto", "important");
      sel.style.setProperty("margin-right", "auto", "important");
      sel.style.setProperty("display", "block", "important");

      if (sel.dataset.wacTapOnly === "1") {
        return;
      }
      sel.dataset.wacTapOnly = "1";

      var sx = 0;
      var sy = 0;
      var moved = false;

      function openSelectOverlay() {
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
          if (/\bNPR\b/i.test((opt.value || "") + " " + (opt.textContent || ""))) {
            return;
          }
          var row = document.createElement("span");
          row.className = "wac-lang-opt";
          row.setAttribute("role", "option");
          row.setAttribute("tabindex", "0");
          var active = opt.value === sel.value;
          row.dataset.selected = active ? "1" : "0";
          row.textContent = opt.textContent;
          row.style.cssText = "display:block;width:100%;max-width:340px;margin:0 auto 8px auto;padding:13px 14px;border-radius:10px;background:" + (active ? "#15803d" : "#0f172a") + ";color:#ffffff;border:1px solid " + (active ? "#22c55e" : "#334155") + ";text-align:center;font-size:16px;line-height:22px;cursor:pointer;box-sizing:border-box;";
          row.onclick = function () {
            sel.value = opt.value;
            sel.dispatchEvent(new Event("change", { bubbles: true }));
            ov.remove();
          };
          ov.appendChild(row);
        });

        document.body.appendChild(ov);
      }

      sel.addEventListener("touchstart", function (ev) {
        if (ev.touches && ev.touches[0]) {
          sx = ev.touches[0].clientX;
          sy = ev.touches[0].clientY;
          moved = false;
        }
      }, { passive: true });

      sel.addEventListener("touchmove", function (ev) {
        if (ev.touches && ev.touches[0]) {
          if (Math.abs(ev.touches[0].clientX - sx) > 10 || Math.abs(ev.touches[0].clientY - sy) > 10) {
            moved = true;
          }
        }
      }, { passive: true });

      sel.addEventListener("touchend", function (ev) {
        if (!moved) {
          ev.preventDefault();
          ev.stopPropagation();
          openSelectOverlay();
        }
      }, { passive: false });

      sel.addEventListener("mousedown", function (ev) {
        if (window.matchMedia && window.matchMedia("(pointer: fine)").matches) {
          ev.preventDefault();
          ev.stopPropagation();
          openSelectOverlay();
        }
      });
    });
  }

  applyAllFixes();
  setTimeout(applyAllFixes, 350);
  document.addEventListener("click", function () {
    setTimeout(applyAllFixes, 60);
  });
})();


(function () {
  var cp = location.pathname || "/";
  while (cp.length > 1 && cp.charAt(cp.length - 1) === "/") {
    cp = cp.slice(0, -1);
  }
  if (cp !== "/contact" || document.getElementById("wac-contact-type")) {
    return;
  }
  var form = document.querySelector("form");
  if (!form) {
    return;
  }
  var sel = document.createElement("select");
  sel.id = "wac-contact-type";
  sel.name = "inquiry_type";
  sel.setAttribute("aria-label", "Inquiry Category");
  [
    ["general", "General"],
    ["agency", "Agency"],
    ["partnership", "Partnership"],
    ["complaint", "Complaint"],
    ["suggestion", "Suggestion"]
  ].forEach(function (pair) {
    var opt = document.createElement("option");
    opt.value = pair[0];
    opt.textContent = pair[1];
    sel.appendChild(opt);
  });
  var qt = (new URLSearchParams(location.search).get("type") || "general").toLowerCase();
  sel.value = ["general", "agency", "partnership", "complaint", "suggestion"].indexOf(qt) !== -1 ? qt : "general";
  sel.style.cssText = "display:block;width:100%;min-height:54px;margin:0 0 12px 0;font-size:16px;text-align:center;text-align-last:center;box-sizing:border-box;";
  form.insertBefore(sel, form.firstChild);
})();

/* WAC_B4_B5_HAIRLINE_UNIFIED */
(function () {
  var sheet1Colors = {
    B1: "#eab308",
    B2: "#fb923c",
    B3: "#38bdf8",
    B4: "#a78bfa",
    B5: "#10b981",
    B6: "#fb7185"
  };

  function applyUnifiedPass() {
    var cx = document.getElementById("wac-auth-close-x");
    if (cx) {
      cx.style.setProperty("background", "transparent", "important");
      cx.style.setProperty("background-color", "transparent", "important");
      cx.style.setProperty("background-image", "none", "important");
      cx.style.setProperty("border", "0", "important");
      cx.style.setProperty("box-shadow", "none", "important");
      cx.style.setProperty("color", "#ffffff", "important");
      cx.style.setProperty("-webkit-text-fill-color", "#ffffff", "important");
      cx.style.setProperty("min-width", "0", "important");
      cx.style.setProperty("min-height", "0", "important");
      cx.style.setProperty("width", "auto", "important");
      cx.style.setProperty("height", "auto", "important");
      cx.style.setProperty("padding", "2px 4px", "important");
    }

    var matchedCards = [];
    document.querySelectorAll("div,section,article").forEach(function (el) {
      var head = (el.firstElementChild && el.firstElementChild.textContent || "").trim();
      var m = head.match(/^(B[1-6])\s*-/);
      if (!m) {
        return;
      }
      var hasMatchingAncestor = matchedCards.some(function (prev) {
        return prev.contains(el);
      });
      if (hasMatchingAncestor) {
        return;
      }
      matchedCards.push(el);
      el.dataset.wacHairlineCode = m[1];
    });

    document.querySelectorAll("div,section,article").forEach(function (el) {
      el.style.setProperty("border-left", "0px none transparent", "important");
      el.style.setProperty("border-left-width", "0px", "important");
    });

    matchedCards.forEach(function (card) {
      var code = card.dataset.wacHairlineCode;
      var col = sheet1Colors[code];
      if (!col) {
        return;
      }
      card.querySelectorAll("*").forEach(function (ch) {
        ch.style.setProperty("border-left", "0px none transparent", "important");
        ch.style.setProperty("border-left-width", "0px", "important");
      });
      card.style.setProperty("border-left", "0.5px solid " + col, "important");
    });

    var cp = location.pathname || "/";
    while (cp.length > 1 && cp.charAt(cp.length - 1) === "/") {
      cp = cp.slice(0, -1);
    }
    if (cp === "/contact" && !document.getElementById("wac-contact-type")) {
      var form = document.querySelector("form");
      if (form) {
        var sel = document.createElement("select");
        sel.id = "wac-contact-type";
        sel.name = "inquiry_type";
        sel.setAttribute("aria-label", "Inquiry Category");
        [
          ["general", "General"],
          ["agency", "Agency"],
          ["partnership", "Partnership"],
          ["complaint", "Complaint"],
          ["suggestion", "Suggestion"]
        ].forEach(function (pair) {
          var opt = document.createElement("option");
          opt.value = pair[0];
          opt.textContent = pair[1];
          sel.appendChild(opt);
        });
        var qt = (new URLSearchParams(location.search).get("type") || "general").toLowerCase();
        sel.value = ["general", "agency", "partnership", "complaint", "suggestion"].indexOf(qt) !== -1 ? qt : "general";
        sel.style.cssText = "display:block;width:100%;min-height:54px;margin:0 0 12px 0;font-size:16px;text-align:center;text-align-last:center;box-sizing:border-box;";
        form.insertBefore(sel, form.firstChild);
      }
    }
  }

  applyUnifiedPass();
  setTimeout(applyUnifiedPass, 380);
  setTimeout(applyUnifiedPass, 750);
})();

/* WAC_DARK_BG_NPR_AND_CARD_ONLY_HAIRLINE */
(function () {
  var cardColors = {
    B1: "#eab308",
    B2: "#fb923c",
    B3: "#38bdf8",
    B4: "#a78bfa",
    B5: "#10b981",
    B6: "#fb7185"
  };

  function applyCardOnlyHairline() {
    document.querySelectorAll("div,section,article").forEach(function (el) {
      el.removeAttribute("data-wac-hairline-code");
      el.style.setProperty("border-left", "0px none transparent", "important");
      el.style.setProperty("border-left-width", "0px", "important");
    });

    Object.keys(cardColors).forEach(function (code) {
      var titleRx = new RegExp("^" + code + "\\s*-\\s+");
      var candidates = Array.prototype.slice.call(document.querySelectorAll("div,section,article")).filter(function (el) {
        var txt = (el.textContent || "").trim();
        if (!titleRx.test(txt)) {
          return false;
        }
        if (txt.indexOf("Ad Spaces & Live Tariffs") !== -1) {
          return false;
        }
        var blockHits = txt.match(/\bB[1-6]\s*-\s+/g) || [];
        return blockHits.length === 1;
      });
      var card = candidates.find(function (el) {
        return el.querySelector("a,button");
      }) || candidates[candidates.length - 1];

      if (card) {
        card.setAttribute("data-wac-hairline-code", code);
        card.style.setProperty("border-left", "0.5px solid " + cardColors[code], "important");
      }
    });
  }

  function fixDarkFrameAndNpr() {
    document.documentElement.style.setProperty("background", "#000000", "important");
    document.documentElement.style.setProperty("background-color", "#000000", "important");
    document.body.style.setProperty("background", "#000000", "important");
    document.body.style.setProperty("background-color", "#000000", "important");
    document.body.style.setProperty("background-image", "none", "important");

    document.querySelectorAll("div,section,main,footer").forEach(function (el) {
      if (el.id === "wac-auth-desk" || el.closest("#wac-auth-desk")) {
        return;
      }
      var cs = window.getComputedStyle(el);
      var bg = cs.backgroundColor || "";
      var m = bg.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)/);
      if (m) {
        var r = parseInt(m[1], 10);
        var g = parseInt(m[2], 10);
        var b = parseInt(m[3], 10);
        if (r > 180 && g > 180 && b > 180) {
          el.style.setProperty("background", "#000000", "important");
          el.style.setProperty("background-color", "#000000", "important");
          el.style.setProperty("background-image", "none", "important");
        }
      }
      if ((cs.backgroundImage || "").indexOf("gradient") !== -1 && ((cs.backgroundImage || "").indexOf("226, 232, 240") !== -1 || (cs.backgroundImage || "").indexOf("236, 253, 245") !== -1)) {
        el.style.setProperty("background", "#000000", "important");
        el.style.setProperty("background-image", "none", "important");
      }
    });

    document.querySelectorAll("footer,footer *,.box a").forEach(function (el) {
      var tx = (el.textContent || "").trim();
      if (tx === "Read Disclaimer" || tx === "Our Promise" || tx === "About WAC" || tx === "Ads Policy" || tx === "Privacy" || tx === "Terms") {
        var box = el.closest("div,footer");
        if (box) {
          box.style.setProperty("background", "#000000", "important");
          box.style.setProperty("background-image", "none", "important");
        }
        el.style.setProperty("color", "#5eead4", "important");
        el.style.setProperty("-webkit-text-fill-color", "#5eead4", "important");
      }
    });

    var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false);
    var n;
    while ((n = walker.nextNode())) {
      if (n.nodeValue && /\bNPR\b/i.test(n.nodeValue)) {
        n.nodeValue = n.nodeValue
          .replace(/≈\s*[\d,.]+\s*NPR\s*\([^)]*\)/gi, "= €3.75 EUR (USD Master Reference)")
          .replace(/\bNPR\b/gi, "USD");
      }
    }

    applyCardOnlyHairline();

    document.querySelectorAll("h1,h2,h3,p,li,[data-wac-hairline-code] *").forEach(function (el) {
      if (el.closest(".legal-body") && el.tagName === "P") {
        return;
      }
      el.style.setProperty("text-align", "center", "important");
      el.style.setProperty("margin-left", "auto", "important");
      el.style.setProperty("margin-right", "auto", "important");
    });
  }

  fixDarkFrameAndNpr();
  setTimeout(fixDarkFrameAndNpr, 250);
  setTimeout(fixDarkFrameAndNpr, 800);
  document.addEventListener("change", function () {
    setTimeout(fixDarkFrameAndNpr, 40);
  });
})();

/* WAC_FINAL_WALKTHROUGH_FIX */
(function () {
  function runFinalWalkthroughFixes() {
    var badTenderRx = /BID-972(?:17|18|19|20|21|22)|\b(Biratnagar|Koshi Province|Bagmati Province|Kathmandu Valley|Butwal-Bhairahawa|Lumbini Province|Janakpur|Madhesh Province|Dhangadhi|Sudurpashchim Province|Surkhet-Jumla|Karnali Province)\b/i;
    document.querySelectorAll("div,section,article,li").forEach(function (el) {
      var t = el.textContent || "";
      if (!badTenderRx.test(t)) {
        return;
      }
      var childAlsoMatches = Array.prototype.some.call(el.children, function (ch) {
        return badTenderRx.test(ch.textContent || "");
      });
      if (!childAlsoMatches) {
        el.style.setProperty("display", "none", "important");
      }
    });

    document.querySelectorAll("input[placeholder]").forEach(function (inp) {
      var ph = inp.getAttribute("placeholder") || "";
      if (ph.indexOf("2026-12-05") !== -1) {
        inp.setAttribute("placeholder", "Bid Deadline (e.g. 2027-01-30, 12:00 PM UTC)");
      }
      if (ph.indexOf("Estimated Monthly Client Spend") !== -1) {
        inp.setAttribute("placeholder", "Monthly Client Spend (e.g. 500 USD)");
      }
    });

    var rng = document.querySelector('input[type="range"]');
    if (rng && !rng.dataset.wacWalkthroughInit) {
      rng.dataset.wacWalkthroughInit = "1";
      rng.value = "20";
      rng.dispatchEvent(new Event("input", { bubbles: true }));
      rng.dispatchEvent(new Event("change", { bubbles: true }));
    }

    document.querySelectorAll("div,p,span").forEach(function (el) {
      if (el.children.length > 0) {
        return;
      }
      var txt = el.textContent || "";
      var m = txt.match(/\$\s*([\d,]+(?:\.\d{2})?)\s*USD\s*\|\s*€\s*[\d,]+(?:\.\d{2})?\s*EUR/);
      if (m) {
        el.textContent = "$" + m[1] + " USD | €" + m[1] + " EUR";
      }
    });
  }

  runFinalWalkthroughFixes();
  setTimeout(runFinalWalkthroughFixes, 300);
  setTimeout(runFinalWalkthroughFixes, 700);
  document.addEventListener("input", function () {
    setTimeout(runFinalWalkthroughFixes, 30);
  });
})();

/* WAC_GUARD_CARDS_B1_B6 */
(function () {
  var slotSpecs = {
    B1: {
      color: "#eab308",
      desc: "Global Top Home Banner — Open to commercial brands, agencies, and public notices"
    },
    B2: {
      color: "#fb923c",
      desc: "Mid Directory Placement — Open to worldwide businesses, B2B services, and institutions"
    },
    B3: {
      color: "#38bdf8",
      desc: "Side Guide Placement — Open to education, events, travel, and international campaigns"
    },
    B4: {
      color: "#a78bfa",
      desc: "Bottom Home Placement — Open to startups, regional offers, and community announcements"
    },
    B5: {
      color: "#10b981",
      desc: "Category Spotlight (35 Sectors) — Open to sector sponsors and product launches"
    },
    B6: {
      color: "#fb7185",
      desc: "Global Footer Showcase — Open to brand awareness and multi-language campaigns"
    }
  };

  function guardBlockCardsAndPolish() {
    document.querySelectorAll("footer a, .box a").forEach(function (a) {
      var tx = (a.textContent || "").trim();
      if (
        tx === "Read Disclaimer" ||
        tx === "Our Promise" ||
        tx === "About WAC" ||
        tx === "Ads Policy" ||
        tx === "Privacy" ||
        tx === "Terms"
      ) {
        a.style.setProperty("text-decoration", "none", "important");
        a.style.setProperty("border-bottom", "0", "important");
        a.style.setProperty("color", "#e2e8f0", "important");
        a.style.setProperty("-webkit-text-fill-color", "#e2e8f0", "important");
        a.style.setProperty("display", "inline-block", "important");
        a.style.setProperty("padding", "8px 10px", "important");
        var fbox = a.closest("div,footer");
        if (fbox) {
          fbox.style.setProperty("padding-top", "16px", "important");
          fbox.style.setProperty("padding-bottom", "16px", "important");
          fbox.style.setProperty("text-align", "center", "important");
        }
      }
    });

    document.querySelectorAll("div,section,article").forEach(function (el) {
      el.removeAttribute("data-wac-hairline-code");
      el.style.setProperty("border-left-width", "0px", "important");
      el.style.setProperty("border-left-style", "none", "important");
    });

    Object.keys(slotSpecs).forEach(function (code) {
      var spec = slotSpecs[code];
      var titleRx = new RegExp("^" + code + "\\s*-\\s+");
      var candidates = Array.prototype.slice.call(document.querySelectorAll("div,section,article")).filter(function (el) {
        var txt = (el.textContent || "").trim();
        if (!titleRx.test(txt)) {
          return false;
        }
        if (txt.indexOf("Ad Spaces & Live Tariffs") !== -1) {
          return false;
        }
        var hits = txt.match(/\bB[1-6]\s*-\s+/g) || [];
        return hits.length === 1;
      });
      var card = candidates.find(function (el) {
        return el.querySelector("a,button");
      }) || candidates[candidates.length - 1];

      if (!card) {
        return;
      }

      card.querySelectorAll("*").forEach(function (ch) {
        ch.style.setProperty("border-left", "0px none transparent", "important");
        if (ch.tagName !== "A" && ch.tagName !== "BUTTON") {
          ch.style.setProperty("border", "0px none transparent", "important");
          ch.style.setProperty("box-shadow", "none", "important");
        }
        ch.style.setProperty("text-align", "center", "important");
        ch.style.setProperty("margin-left", "auto", "important");
        ch.style.setProperty("margin-right", "auto", "important");
        ch.style.setProperty("padding-left", "0px", "important");
        ch.style.setProperty("padding-right", "0px", "important");
        ch.style.setProperty("text-indent", "0px", "important");
      });

      Array.prototype.slice.call(card.childNodes).forEach(function (node) {
        if (node.nodeType === 3 && (node.nodeValue || "").trim()) {
          var wrap = document.createElement("div");
          wrap.textContent = node.nodeValue.trim();
          wrap.style.cssText = "display:block;width:100%;text-align:center;margin:4px 0;padding:0;";
          card.replaceChild(wrap, node);
        }
      });

      var walker = document.createTreeWalker(card, NodeFilter.SHOW_TEXT, null, false);
      var tn;
      while ((tn = walker.nextNode())) {
        if (tn.nodeValue && tn.nodeValue.indexOf("• ") !== -1) {
          tn.nodeValue = spec.desc;
        }
      }

      card.setAttribute("data-wac-hairline-code", code);
      card.style.setProperty("display", "block", "important");
      card.style.setProperty("width", "100%", "important");
      card.style.setProperty("padding", "20px 18px", "important");
      card.style.setProperty("margin", "14px 0", "important");
      card.style.setProperty("border-radius", "14px", "important");
      card.style.setProperty("border", "0.5px solid " + spec.color, "important");
      card.style.setProperty("border-left", "0.5px solid " + spec.color, "important");
      card.style.setProperty("box-shadow", "none", "important");
      card.style.setProperty("background", "#000000", "important");
      card.style.setProperty("text-align", "center", "important");
      card.style.setProperty("box-sizing", "border-box", "important");
    });

    document.querySelectorAll("select").forEach(function (sel) {
      sel.style.setProperty("padding-left", "14px", "important");
      sel.style.setProperty("padding-right", "32px", "important");
      sel.style.setProperty("text-overflow", "ellipsis", "important");
      sel.style.setProperty("overflow", "hidden", "important");
      sel.style.setProperty("white-space", "nowrap", "important");
      sel.style.setProperty("box-sizing", "border-box", "important");
    });

    document.querySelectorAll('input[type="range"]').forEach(function (rng) {
      rng.style.setProperty("accent-color", "#e2e8f0", "important");
      rng.style.setProperty("width", "100%", "important");
      rng.style.setProperty("margin", "12px 0", "important");
    });
  }

  guardBlockCardsAndPolish();
  setTimeout(guardBlockCardsAndPolish, 320);
  setTimeout(guardBlockCardsAndPolish, 850);
})();

/* WAC_EXPELL_BLUE_AND_CENTER_TEXT */
(function () {
  function expellBlueLines() {
    document.querySelectorAll("a, button").forEach(function (el) {
      el.style.setProperty("text-decoration", "none", "important");
      el.style.setProperty("text-decoration-line", "none", "important");
      var cs = window.getComputedStyle(el);
      var col = cs.color || "";
      if (/56,\s*189,\s*248|94,\s*234,\s*212|34,\s*211,\s*238|59,\s*130,\s*246|96,\s*165,\s*250/.test(col)) {
        el.style.setProperty("color", "#e2e8f0", "important");
        el.style.setProperty("-webkit-text-fill-color", "#e2e8f0", "important");
      }
    });

    document.querySelectorAll("div,section,article,footer,hr").forEach(function (el) {
      if (el.getAttribute("data-wac-hairline-code") === "B3") {
        return;
      }
      var cs = window.getComputedStyle(el);
      ["borderTopColor", "borderRightColor", "borderBottomColor", "borderLeftColor"].forEach(function (prop) {
        var val = cs[prop] || "";
        if (/56,\s*189,\s*248|94,\s*234,\s*212|34,\s*211,\s*238|59,\s*130,\s*246|96,\s*165,\s*250/.test(val)) {
          var cssProp = prop.replace(/[A-Z]/g, function (m) {
            return "-" + m.toLowerCase();
          });
          el.style.setProperty(cssProp, "rgba(226, 232, 240, 0.25)", "important");
        }
      });
    });

    document.querySelectorAll("[data-wac-hairline-code] > div").forEach(function (ch) {
      ch.style.setProperty("display", "block", "important");
      ch.style.setProperty("width", "100%", "important");
      ch.style.setProperty("text-align", "center", "important");
      ch.style.setProperty("margin-left", "0", "important");
      ch.style.setProperty("margin-right", "0", "important");
    });
  }

  expellBlueLines();
  setTimeout(expellBlueLines, 350);
  setTimeout(expellBlueLines, 900);
})();

/* WAC_FINAL_CENTER_TEAL_AND_SUBPAGE_STUB */
(function () {
  function finalVisualPolish() {
    var curPath = location.pathname || "/";
    while (curPath.length > 1 && curPath.charAt(curPath.length - 1) === "/") {
      curPath = curPath.slice(0, -1);
    }

    document.querySelectorAll("footer a, .box a").forEach(function (a) {
      var tx = (a.textContent || "").trim();
      if (
        tx === "Read Disclaimer" ||
        tx === "Our Promise" ||
        tx === "About WAC" ||
        tx === "Ads Policy" ||
        tx === "Privacy" ||
        tx === "Terms" ||
        tx.indexOf("See More") === 0
      ) {
        a.style.setProperty("color", "#e2e8f0", "important");
        a.style.setProperty("-webkit-text-fill-color", "#e2e8f0", "important");
        a.style.setProperty("text-decoration", "none", "important");
      }
    });

    document.querySelectorAll("div,footer,hr").forEach(function (el) {
      var tx = (el.textContent || "").trim();
      if (tx.indexOf("System: Operational") !== -1 || tx.indexOf("All rights reserved") !== -1) {
        el.style.setProperty("border-color", "rgba(226, 232, 240, 0.25)", "important");
      }
    });

    if (curPath !== "/") {
      document.querySelectorAll("div,section,article").forEach(function (el) {
        var tx = (el.textContent || "").replace(/\s+/g, " ").trim();
        if (/^Book B[1-6] Now\s*→?$/i.test(tx)) {
          el.style.setProperty("display", "none", "important");
        }
      });
    }

    document.querySelectorAll("[data-wac-hairline-code] *").forEach(function (el) {
      el.style.setProperty("text-align", "center", "important");
      el.style.setProperty("justify-content", "center", "important");
      el.style.setProperty("align-items", "center", "important");
      if (el.tagName === "A" || el.tagName === "BUTTON") {
        el.style.setProperty("display", "flex", "important");
        el.style.setProperty("width", "100%", "important");
      } else {
        el.style.setProperty("display", "block", "important");
        el.style.setProperty("width", "100%", "important");
      }
      el.style.setProperty("margin-left", "auto", "important");
      el.style.setProperty("margin-right", "auto", "important");
      el.style.setProperty("padding-left", "0px", "important");
      el.style.setProperty("padding-right", "0px", "important");
    });
  }

  finalVisualPolish();
  setTimeout(finalVisualPolish, 350);
  setTimeout(finalVisualPolish, 900);
})();

/* WAC_ALL_BATCHES_FINAL_SWEEP */
(function () {
  function runAllBatchesFinalSweep() {
    var nepalTenderRx = /BID-972(?:17|18|19|20|21|22)|\b(Biratnagar|Koshi Province|Bagmati Province|Kathmandu Valley|Butwal-Bhairahawa|Lumbini Province|Janakpur|Madhesh Province|Dhangadhi|Sudurpashchim Province|Surkhet-Jumla|Karnali Province)\b/i;

    document.querySelectorAll("div,section,article").forEach(function (el) {
      var txt = el.textContent || "";
      if (!nepalTenderRx.test(txt)) {
        return;
      }
      var bidHits = txt.match(/BID-\d+/g) || [];
      if (bidHits.length === 1 && (txt.indexOf("Issued by:") !== -1 || txt.indexOf("View Official Source") !== -1 || txt.indexOf("Deadline:") !== -1)) {
        el.style.setProperty("display", "none", "important");
      }
    });

    document.querySelectorAll("div,span,h2,h3,strong,b").forEach(function (el) {
      if (el.children.length === 0 && (el.textContent || "").trim() === "Menu") {
        var pop = el.closest("div");
        if (pop && pop.parentElement && (pop.parentElement.textContent || "").indexOf("INSTANT ALERTS") !== -1) {
          el.textContent = "Alerts";
        }
      }
    });

    document.querySelectorAll("button,span").forEach(function (el) {
      var tx = (el.textContent || "").trim();
      if (tx === "×" || tx === "✕") {
        el.style.setProperty("background", "transparent", "important");
        el.style.setProperty("background-color", "transparent", "important");
        el.style.setProperty("background-image", "none", "important");
        el.style.setProperty("border", "0", "important");
        el.style.setProperty("box-shadow", "none", "important");
        el.style.setProperty("color", "#ffffff", "important");
        el.style.setProperty("-webkit-text-fill-color", "#ffffff", "important");
      }
    });

    document.querySelectorAll("footer a, .box a, [role='menu'] a, [role='menu'] button").forEach(function (el) {
      el.style.setProperty("text-align", "center", "important");
      el.style.setProperty("justify-content", "center", "important");
      el.style.setProperty("text-decoration", "none", "important");
      var tx = (el.textContent || "").trim();
      if (
        tx === "Read Disclaimer" ||
        tx === "Our Promise" ||
        tx === "About WAC" ||
        tx === "Ads Policy" ||
        tx === "Privacy" ||
        tx === "Terms"
      ) {
        el.style.setProperty("color", "#e2e8f0", "important");
        el.style.setProperty("-webkit-text-fill-color", "#e2e8f0", "important");
      }
    });

    var isLegal = ["/privacy", "/terms", "/disclaimer", "/ads-policy"].indexOf(location.pathname) !== -1;
    if (!isLegal) {
      document.querySelectorAll("p").forEach(function (p) {
        p.style.setProperty("text-align", "center", "important");
      });
    }
  }

  runAllBatchesFinalSweep();
  setTimeout(runAllBatchesFinalSweep, 300);
  setTimeout(runAllBatchesFinalSweep, 800);
  document.addEventListener("click", function () {
    setTimeout(runAllBatchesFinalSweep, 50);
  });
})();

/* WAC_ONE_SHOT_FINAL_POLISH */
(function () {
  function runOneShotPolish() {
    var cur = location.pathname || "/";
    while (cur.length > 1 && cur.charAt(cur.length - 1) === "/") {
      cur = cur.slice(0, -1);
    }

    if (cur !== "/" && cur !== "/advertise" && cur !== "/advertise/booking") {
      document.querySelectorAll("[data-wac-hairline-code], div, section, article").forEach(function (el) {
        var txt = (el.textContent || "").trim();
        if (/^B[1-6]\s*-\s*(Top Home|Mid Directory|Side Guide|Bottom Home|Category Spotlight|Footer Showcase)/.test(txt)) {
          var hits = txt.match(/\bB[1-6]\s*-\s+/g) || [];
          if (hits.length === 1) {
            el.style.setProperty("display", "none", "important");
          }
        }
      });
    }

    var seenMenuText = {};
    document.querySelectorAll("div, nav, ul").forEach(function (box) {
      var bt = box.textContent || "";
      if (bt.indexOf("35 Global Sectors") === -1 && bt.indexOf("Partner Trust Badge") === -1) {
        return;
      }
      box.querySelectorAll("a, button").forEach(function (item) {
        var tx = (item.textContent || "").replace(/[^\w\s/&+-]/g, "").replace(/\s+/g, " ").trim().toLowerCase();
        if (!tx || tx === "x" || tx === "menu" || tx === "alerts") {
          return;
        }
        if (seenMenuText[tx]) {
          item.style.setProperty("display", "none", "important");
        } else {
          seenMenuText[tx] = true;
        }
      });
    });

    var modal = document.getElementById("wac-lang-modal");
    if (modal) {
      modal.style.setProperty("inset", "auto", "important");
      modal.style.setProperty("top", "50%", "important");
      modal.style.setProperty("left", "50%", "important");
      modal.style.setProperty("transform", "translate(-50%, -50%)", "important");
      modal.style.setProperty("width", "calc(100vw - 32px)", "important");
      modal.style.setProperty("max-width", "340px", "important");
      modal.style.setProperty("max-height", "62vh", "important");
      modal.style.setProperty("overflow-y", "auto", "important");
      modal.style.setProperty("border-radius", "14px", "important");
      modal.style.setProperty("border", "0.5px solid rgba(226, 232, 240, 0.35)", "important");
      modal.style.setProperty("padding", "42px 14px 14px 14px", "important");
      modal.style.setProperty("box-shadow", "0 18px 48px rgba(0, 0, 0, 0.85)", "important");
      var closeX = document.getElementById("wac-lang-close-bare");
      if (closeX) {
        closeX.style.setProperty("position", "absolute", "important");
        closeX.style.setProperty("top", "8px", "important");
        closeX.style.setProperty("right", "14px", "important");
      }
      modal.querySelectorAll(".wac-lang-opt").forEach(function (row) {
        row.style.setProperty("padding", "9px 10px", "important");
        row.style.setProperty("margin", "0 auto 6px auto", "important");
        row.style.setProperty("font-size", "14px", "important");
        row.style.setProperty("line-height", "19px", "important");
        row.style.setProperty("text-align", "center", "important");
      });
    }

    var footerLabels = [
      "Read Disclaimer",
      "Our Promise",
      "About WAC",
      "Ads Policy",
      "Privacy",
      "Terms"
    ];
    document.querySelectorAll("a").forEach(function (a) {
      var tx = (a.textContent || "").trim();
      if (footerLabels.indexOf(tx) !== -1) {
        a.style.setProperty("color", "#e2e8f0", "important");
        a.style.setProperty("-webkit-text-fill-color", "#e2e8f0", "important");
        a.style.setProperty("text-decoration", "none", "important");
        a.style.setProperty("border", "0", "important");
        a.style.setProperty("padding", "6px 10px", "important");
        a.style.setProperty("display", "inline-block", "important");
        a.style.setProperty("text-align", "center", "important");
        var wrap = a.parentElement;
        if (wrap) {
          wrap.style.setProperty("display", "flex", "important");
          wrap.style.setProperty("flex-wrap", "wrap", "important");
          wrap.style.setProperty("justify-content", "center", "important");
          wrap.style.setProperty("align-items", "center", "important");
          wrap.style.setProperty("gap", "6px 12px", "important");
          wrap.style.setProperty("padding", "12px 14px", "important");
          wrap.style.setProperty("border-color", "rgba(226, 232, 240, 0.22)", "important");
        }
      }
    });

    document.querySelectorAll("*").forEach(function (el) {
      if (el.getAttribute("data-wac-hairline-code")) {
        return;
      }
      var cs = window.getComputedStyle(el);
      ["borderTopColor", "borderRightColor", "borderBottomColor", "borderLeftColor"].forEach(function (prop) {
        var v = cs[prop] || "";
        if (/56,\s*189,\s*248|94,\s*234,\s*212|45,\s*212,\s*191|20,\s*184,\s*166|34,\s*211,\s*238|59,\s*130,\s*246|96,\s*165,\s*250/.test(v)) {
          var cssProp = prop.replace(/[A-Z]/g, function (m) {
            return "-" + m.toLowerCase();
          });
          el.style.setProperty(cssProp, "rgba(226, 232, 240, 0.22)", "important");
        }
      });
    });

    var isLegal = ["/privacy", "/terms", "/disclaimer", "/ads-policy"].indexOf(cur) !== -1;
    document.querySelectorAll("h1,h2,h3,h4,p,div,span,li,label,button,a,td,th").forEach(function (el) {
      if (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT") {
        return;
      }
      if (isLegal && el.tagName === "P" && (el.textContent || "").trim().length > 90) {
        el.style.setProperty("text-align", "left", "important");
        return;
      }
      el.style.setProperty("text-align", "center", "important");
    });
  }

  runOneShotPolish();
  setTimeout(runOneShotPolish, 280);
  setTimeout(runOneShotPolish, 750);
  document.addEventListener("click", function () {
    setTimeout(runOneShotPolish, 30);
  });
  document.addEventListener("touchend", function () {
    setTimeout(runOneShotPolish, 30);
  });
})();

/* WAC_FOUR_SHOT_POLISH */
(function () {
  function fixFourShotItems() {
    document.querySelectorAll("option").forEach(function (opt) {
      var tx = (opt.textContent || "").trim();
      if (/^USD\s*[—-]\s*Local Currency/i.test(tx)) {
        opt.remove();
      }
    });

    var walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, null, false);
    var tn;
    while ((tn = walker.nextNode())) {
      if (tn.nodeValue && /511\.88\s*USD/i.test(tn.nodeValue)) {
        tn.nodeValue = "$3.75 USD = €3.75 EUR (USD Master Reference)";
      }
    }

    document.querySelectorAll('a[href="/"] svg').forEach(function (svg) {
      svg.style.setProperty("display", "inline-block", "important");
      svg.style.setProperty("visibility", "visible", "important");
      svg.style.setProperty("opacity", "1", "important");
      svg.style.setProperty("width", "54px", "important");
      svg.style.setProperty("height", "24px", "important");
      svg.style.setProperty("flex", "0 0 54px", "important");
      var a = svg.closest('a[href="/"]');
      if (a) {
        a.style.setProperty("display", "inline-flex", "important");
        a.style.setProperty("width", "auto", "important");
        a.style.setProperty("flex", "0 0 auto", "important");
      }
    });

    document.querySelectorAll('a[href="/directory"]').forEach(function (dirA) {
      var navRow = dirA.parentElement;
      if (navRow && navRow.querySelector('a[href="/tenders"]') && navRow.querySelector('a[href="/agencies"]')) {
        var curEl = navRow;
        while (curEl && curEl !== document.body) {
          if (curEl.style.display === "none") {
            curEl.style.setProperty("display", curEl === navRow ? "flex" : "block", "important");
          }
          curEl = curEl.parentElement;
        }
        navRow.style.setProperty("display", "flex", "important");
        navRow.style.setProperty("gap", "6px", "important");
        navRow.style.setProperty("width", "100%", "important");
      }
    });

    var fNames = ["Read Disclaimer", "Our Promise", "About WAC", "Ads Policy", "Privacy", "Terms"];
    var fLinks = Array.prototype.slice.call(document.querySelectorAll("a")).filter(function (a) {
      return fNames.indexOf((a.textContent || "").trim()) !== -1;
    });
    if (fLinks.length >= 4 && fLinks[0].parentElement) {
      var fWrap = fLinks[0].parentElement;
      fWrap.style.setProperty("display", "grid", "important");
      fWrap.style.setProperty("grid-template-columns", "repeat(3, minmax(0, 1fr))", "important");
      fWrap.style.setProperty("gap", "10px 6px", "important");
      fWrap.style.setProperty("align-items", "center", "important");
      fWrap.style.setProperty("justify-items", "center", "important");
      fLinks.forEach(function (a) {
        a.style.setProperty("width", "100%", "important");
        a.style.setProperty("padding", "6px 2px", "important");
        a.style.setProperty("font-size", "13px", "important");
        a.style.setProperty("text-align", "center", "important");
        a.style.setProperty("white-space", "nowrap", "important");
      });
    }
  }

  fixFourShotItems();
  setTimeout(fixFourShotItems, 320);
  setTimeout(fixFourShotItems, 850);
})();
