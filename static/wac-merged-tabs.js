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
      var dirA = document.querySelector('a[href="/directory"]'); var hdrBox = dirA ? dirA.closest('.box,.card') : null; if (hdrBox && hdrBox.parentElement) { hdrBox.parentElement.insertBefore(bar, hdrBox.nextSibling); } else { anchor.parentElement.insertBefore(bar, anchor.nextSibling); }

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
      if (/\bNPR\b|Nepali|नेपाली/i.test((opt.value || "") + " " + (opt.textContent || ""))) {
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
        ov.style.cssText = "position:fixed;top:50%;left:50%;transform:translate(-50%,-50%);width:calc(100vw - 44px);max-width:310px;max-height:56vh;z-index:100000;background:#020617;overflow-y:auto;border:0.5px solid rgba(226,232,240,0.35);border-radius:14px;padding:38px 12px 12px 12px;box-shadow:0 16px 42px rgba(0,0,0,0.88);box-sizing:border-box;";

        var x = document.createElement("span");
        x.id = "wac-lang-close-bare";
        x.setAttribute("role", "button");
        x.setAttribute("tabindex", "0");
        x.setAttribute("aria-label", "Close selector");
        x.textContent = "×";
        x.style.cssText = "position:absolute;top:6px;right:12px;background:transparent;border:0;box-shadow:none;color:#ffffff;font-size:24px;line-height:1;padding:2px 4px;margin:0;cursor:pointer;z-index:100001;";
        x.onclick = function () {
          ov.remove();
        };
        ov.appendChild(x);

        Array.prototype.slice.call(sel.options).forEach(function (opt) {
          if (/\bNPR\b|Nepali|नेपाली/i.test((opt.value || "") + " " + (opt.textContent || ""))) {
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


/* WAC_SINGLE_AUTHORITATIVE_PASS */
(function () {
  var slotSpecs = {
    B1: { color: "#eab308", desc: "Global Top Home Banner — Open to commercial brands, agencies, and public notices" },
    B2: { color: "#fb923c", desc: "Mid Directory Placement — Open to worldwide businesses, B2B services, and institutions" },
    B3: { color: "#38bdf8", desc: "Side Guide Placement — Open to education, events, travel, and international campaigns" },
    B4: { color: "#a78bfa", desc: "Bottom Home Placement — Open to startups, regional offers, and community announcements" },
    B5: { color: "#10b981", desc: "Category Spotlight (35 Sectors) — Open to sector sponsors and product launches" },
    B6: { color: "#fb7185", desc: "Global Footer Showcase — Open to brand awareness and multi-language campaigns" }
  };

  var nepalProvinceRx = /(Sudurpashchim Province|Karnali Province|Madhesh Province|Koshi Province|Bagmati Province|Lumbini Province|Surkhet-Jumla|Janakpur Agro-Cold|Biratnagar River|Dhangadhi Technical|Kathmandu Valley Smart|Butwal-Bhairahawa)/i;

  function runAuthoritativePass() {
    document.querySelectorAll("div,section,article,li").forEach(function (el) {
      var txt = el.textContent || "";
      if (!nepalProvinceRx.test(txt)) {
        return;
      }
      var childMatches = Array.prototype.some.call(el.children, function (ch) {
        return nepalProvinceRx.test(ch.textContent || "");
      });
      if (!childMatches && (txt.indexOf("Issued by:") !== -1 || txt.indexOf("View Official Source") !== -1 || txt.indexOf("Deadline:") !== -1)) {
        el.style.setProperty("display", "none", "important");
      }
    });

    Object.keys(slotSpecs).forEach(function (code) {
      var spec = slotSpecs[code];
      var rx = new RegExp("^" + code + "\\s*-\\s+");
      var matches = Array.prototype.slice.call(document.querySelectorAll("div,section,article")).filter(function (el) {
        var t = (el.textContent || "").trim();
        if (!rx.test(t) || t.indexOf("Ad Spaces & Live Tariffs") !== -1) {
          return false;
        }
        return (t.match(/\bB[1-6]\s*-\s+/g) || []).length === 1;
      });
      var card = matches.find(function (el) {
        return el.querySelector("a,button");
      }) || matches[matches.length - 1];
      if (card) {
        card.setAttribute("data-wac-hairline-code", code);
        card.style.setProperty("border", "0.5px solid " + spec.color, "important");
        card.style.setProperty("border-radius", "14px", "important");
        card.style.setProperty("padding", "20px 18px", "important");
        card.style.setProperty("margin", "14px 0", "important");
        card.style.setProperty("background", "#000000", "important");
        card.style.setProperty("text-align", "center", "important");
      }
    });

    var fNames = ["Read Disclaimer", "Our Promise", "About WAC", "Ads Policy", "Privacy", "Terms"];
    var fLinks = Array.prototype.slice.call(document.querySelectorAll("a")).filter(function (a) {
      return fNames.indexOf((a.textContent || "").trim()) !== -1 && !a.closest("main");
    });
    if (fLinks.length === 6) {
      var grid = fLinks[0].parentElement;
      if (grid) {
        grid.style.setProperty("display", "grid", "important");
        grid.style.setProperty("grid-template-columns", "repeat(3, minmax(0, 1fr))", "important");
        grid.style.setProperty("gap", "10px 6px", "important");
        grid.style.setProperty("justify-items", "center", "important");
        grid.style.setProperty("align-items", "center", "important");
        grid.style.setProperty("padding", "14px 8px", "important");
        fLinks.forEach(function (a) {
          a.style.setProperty("display", "inline-flex", "important");
          a.style.setProperty("justify-content", "center", "important");
          a.style.setProperty("width", "auto", "important");
          a.style.setProperty("padding", "4px 6px", "important");
          a.style.setProperty("font-size", "13px", "important");
          a.style.setProperty("color", "#2dd4bf", "important");
          a.style.setProperty("-webkit-text-fill-color", "#2dd4bf", "important");
          a.style.setProperty("text-decoration", "none", "important");
          a.style.setProperty("white-space", "nowrap", "important");
        });
      }
    }
  }

  runAuthoritativePass();
  setTimeout(runAuthoritativePass, 350);
})();

/* WAC_GLOBAL_DEDUPE_AND_NEPAL_TENDER_HIDE */
(function () {
  var nepalRx = /(Sudurpashchim|Dhangadhi|Karnali|Surkhet-Jumla|Madhesh|Janakpur|Koshi Water|Biratnagar|Bagmati Urban|Kathmandu Valley|Lumbini Infrastructure|Butwal-Bhairahawa)/i;

  function removeDuplicatesEverywhere() {
    document.querySelectorAll("button, a").forEach(function (btn) {
      var tx = (btn.textContent || "").trim();
      if (tx !== "View Official Source" && tx !== "View Notice Contact" && tx !== "Open Notice") {
        return;
      }
      var card = btn.parentElement;
      while (card && card !== document.body) {
        var ct = card.textContent || "";
        if (ct.indexOf("Issued by:") !== -1 || ct.indexOf("Deadline:") !== -1) {
          break;
        }
        card = card.parentElement;
      }
      if (!card || card === document.body) {
        return;
      }
      if (nepalRx.test(card.textContent || "")) {
        card.style.setProperty("display", "none", "important");
      }
    });

    var seenCardText = {};
    document.querySelectorAll("main div, main section, main article, body > div > div").forEach(function (el) {
      if (el.style.display === "none") {
        return;
      }
      if (!el.querySelector("a, button")) {
        return;
      }
      if (el.querySelectorAll("a, button").length > 2) {
        return;
      }
      var sig = (el.textContent || "").replace(/\s+/g, " ").trim().toLowerCase();
      if (sig.length < 35 || sig.length > 420) {
        return;
      }
      if (seenCardText[sig]) {
        el.style.setProperty("display", "none", "important");
      } else {
        seenCardText[sig] = true;
      }
    });
  }

  removeDuplicatesEverywhere();
  setTimeout(removeDuplicatesEverywhere, 280);
  setTimeout(removeDuplicatesEverywhere, 750);
})();

/* WAC_KEEP_ONLY_UNIQUE_THREE_DOTS_ITEMS */
(function () {
  var dupLabels = [
    "35 Global Sectors",
    "Advertising Strategies",
    "Complaints & Suggestions",
    "Track Application / Ad ID",
    "Partner Trust Badge"
  ];

  function pruneThreeDotsMenu() {
    document.querySelectorAll("div, nav, ul").forEach(function (box) {
      var bt = box.textContent || "";
      if (bt.indexOf("Hiring & Brand Ambassadors") === -1 && bt.indexOf("Brands, Grants & Outreach") === -1) {
        return;
      }
      box.querySelectorAll("a, button").forEach(function (el) {
        var tx = (el.textContent || "").replace(/\s+/g, " ").trim();
        var isDup = dupLabels.some(function (lbl) {
          return tx.indexOf(lbl) !== -1;
        });
        if (isDup) {
          el.style.setProperty("display", "none", "important");
        }
      });
    });
  }

  pruneThreeDotsMenu();
  setTimeout(pruneThreeDotsMenu, 250);
  document.addEventListener("click", function () {
    setTimeout(pruneThreeDotsMenu, 30);
  });
})();

/* WAC_FINAL_THREE_POLISH */
(function () {
  function applyFinalThree() {
    document.querySelectorAll("div,section,article").forEach(function (el) {
      if (el.id === "wac-merged-tabs" || el.id === "wac-lang-modal") {
        return;
      }
      if (el.querySelector("input,textarea,select,button,a,img,svg")) {
        return;
      }
      if ((el.textContent || "").trim() === "" && el.offsetHeight >= 24 && el.offsetHeight <= 90) {
        el.style.setProperty("display", "none", "important");
      }
    });

    document.querySelectorAll('input[type="number"], input[value="50"]').forEach(function (inp) {
      if (String(inp.value || "").trim() === "50") {
        inp.style.setProperty("text-align", "center", "important");
      }
    });

    document.querySelectorAll("input[placeholder]").forEach(function (inp) {
      var ph = inp.getAttribute("placeholder") || "";
      if (ph.indexOf("Monthly Client Spend") !== -1) {
        inp.setAttribute("placeholder", "Monthly Spend (e.g. 500 USD)");
      }
    });

    var ov = document.getElementById("wac-lang-modal");
    if (ov) {
      ov.style.setProperty("inset", "auto", "important");
      ov.style.setProperty("top", "50%", "important");
      ov.style.setProperty("left", "50%", "important");
      ov.style.setProperty("transform", "translate(-50%, -50%)", "important");
      ov.style.setProperty("width", "calc(100vw - 44px)", "important");
      ov.style.setProperty("max-width", "310px", "important");
      ov.style.setProperty("height", "auto", "important");
      ov.style.setProperty("max-height", "56vh", "important");
      ov.style.setProperty("overflow-y", "auto", "important");
      ov.style.setProperty("background", "#020617", "important");
      ov.style.setProperty("background-color", "#020617", "important");
      ov.style.setProperty("border", "0.5px solid rgba(226, 232, 240, 0.35)", "important");
      ov.style.setProperty("border-radius", "14px", "important");
      ov.style.setProperty("padding", "36px 12px 12px 12px", "important");
      ov.style.setProperty("box-shadow", "0 16px 42px rgba(0, 0, 0, 0.88)", "important");
      var cx = document.getElementById("wac-lang-close-bare");
      if (cx) {
        cx.style.setProperty("position", "absolute", "important");
        cx.style.setProperty("top", "6px", "important");
        cx.style.setProperty("right", "12px", "important");
        cx.style.setProperty("font-size", "24px", "important");
      }
      ov.querySelectorAll(".wac-lang-opt").forEach(function (row) {
        row.style.setProperty("padding", "8px 10px", "important");
        row.style.setProperty("margin", "0 auto 5px auto", "important");
        row.style.setProperty("font-size", "14px", "important");
        row.style.setProperty("line-height", "18px", "important");
      });
    }
  }

  applyFinalThree();
  setTimeout(applyFinalThree, 260);
  document.addEventListener("click", function () {
    setTimeout(applyFinalThree, 25);
  });
  document.addEventListener("touchend", function () {
    setTimeout(applyFinalThree, 25);
  });
})();


/* WAC_REMAINING_FOUR_POLISH */
(function () {
  function fixRemainingFour() {
    document.querySelectorAll("div,section,article").forEach(function (el) {
      if (el.id === "wac-merged-tabs" || el.id === "wac-lang-modal" || el.id === "bidModal") {
        return;
      }
      var hasVisibleControl = Array.prototype.some.call(
        el.querySelectorAll("input,textarea,select,button,a,img,svg"),
        function (ctrl) {
          return window.getComputedStyle(ctrl).display !== "none" && ctrl.offsetHeight > 0;
        }
      );
      if (!hasVisibleControl && (el.innerText || "").trim() === "" && el.getBoundingClientRect().height >= 16) {
        el.style.setProperty("display", "none", "important");
      }
    });

    var bm = document.getElementById("bidModal");
    if (bm) {
      bm.querySelectorAll("span,div").forEach(function (el) {
        if ((el.textContent || "").trim() === "PROCUREMENT & BID DESK") {
          el.style.setProperty("background", "#1e293b", "important");
          el.style.setProperty("background-color", "#1e293b", "important");
          el.style.setProperty("color", "#f8fafc", "important");
          el.style.setProperty("-webkit-text-fill-color", "#f8fafc", "important");
          el.style.setProperty("border", "0.5px solid rgba(226,232,240,0.3)", "important");
        }
      });
    }

    document.querySelectorAll("option,.wac-lang-opt").forEach(function (el) {
      if ((el.textContent || "").indexOf("Social Feed, Stories & Reels") !== -1) {
        el.textContent = el.textContent.replace(
          "3. Social Feed, Stories & Reels",
          "3. Sponsored Feed Card (On WAC Directory & Home)"
        );
      }
    });
  }

  fixRemainingFour();
  setTimeout(fixRemainingFour, 280);
  document.addEventListener("click", function () {
    setTimeout(fixRemainingFour, 25);
  });
  document.addEventListener("touchend", function () {
    setTimeout(fixRemainingFour, 25);
  });
})();

/* WAC_TINY_THREE_FINAL_POLISH */
(function () {
  function tinyFinalPolish() {
    document.querySelectorAll("input[placeholder]").forEach(function (inp) {
      var ph = inp.getAttribute("placeholder") || "";
      if (ph.indexOf("Search keyword") !== -1) {
        inp.setAttribute("placeholder", "Search keyword...");
      }
    });

    var cx = document.getElementById("wac-lang-close-bare");
    var ov = document.getElementById("wac-lang-modal");
    if (cx && ov) {
      ov.style.setProperty("padding-top", "0px", "important");
      if (!document.getElementById("wac-lang-sticky-top")) {
        var hdr = document.createElement("div");
        hdr.id = "wac-lang-sticky-top";
        hdr.style.cssText = "position:sticky;top:0;z-index:100005;display:flex;justify-content:flex-end;align-items:center;background:#020617;padding:10px 4px 8px 4px;margin:0 0 6px 0;";
        cx.style.setProperty("position", "static", "important");
        hdr.appendChild(cx);
        ov.insertBefore(hdr, ov.firstChild);
      }
    }

    document.querySelectorAll("span,div,p,small").forEach(function (el) {
      if (el.children.length === 0 && /BID-\d+/.test(el.textContent || "")) {
        el.style.setProperty("white-space", "nowrap", "important");
      }
    });
  }

  tinyFinalPolish();
  setTimeout(tinyFinalPolish, 250);
  document.addEventListener("click", function () {
    setTimeout(tinyFinalPolish, 25);
  });
  document.addEventListener("touchend", function () {
    setTimeout(tinyFinalPolish, 25);
  });
})();


/* WAC_FOOTER_LIME_RUNTIME */
(function () {
  function applyLimeCopy() {
    document.querySelectorAll("div,p,span,small,footer").forEach(function (el) {
      if (el.children.length > 0) {
        return;
      }
      var tx = (el.textContent || "").trim();
      if (tx.indexOf("2026 Worldwide Ad Center") !== -1 && tx.indexOf("All rights reserved") !== -1) {
        el.style.setProperty("color", "#bef264", "important");
        el.style.setProperty("-webkit-text-fill-color", "#bef264", "important");
        el.style.setProperty("text-shadow", "0 0 8px rgba(190,242,100,0.55)", "important");
      }
    });
    document.querySelectorAll("input[placeholder]").forEach(function (inp) {
      if ((inp.getAttribute("placeholder") || "").indexOf("Number of Active Client Brands") !== -1) {
        inp.setAttribute("placeholder", "Active Client Brands (e.g. 5)");
      }
    });
  }
  applyLimeCopy();
  setTimeout(applyLimeCopy, 250);
})();


/* WAC_RESTORE_SYSTEM_OK_RUNTIME */
(function () {
  function restoreSysOk() {
    document.querySelectorAll("div,p,span,small,footer").forEach(function (el) {
      if (el.children.length > 0) {
        return;
      }
      var tx = (el.textContent || "").trim();
      if (tx.indexOf("System: Operational") !== -1) {
        el.style.setProperty("color", "#22c55e", "important");
        el.style.setProperty("-webkit-text-fill-color", "#22c55e", "important");
      }
    });
  }
  restoreSysOk();
  setTimeout(restoreSysOk, 250);
})();


/* WAC_EQ_BACK_MAIN_HUB */
(function () {
  document.querySelectorAll("a,button").forEach(function (el) {
    var tx = (el.textContent || "").trim();
    if (tx.indexOf("Back") !== -1 || tx.indexOf("Main Hub") !== -1) {
      el.classList.add("wac-eq-nav-btn");
    }
  });
})();

/* WAC_ADD_PEOPLES_VOICE_MENU_LINK */
(function () {
  function ensureCreatorsMenuLink() {
    document.querySelectorAll("div, nav, ul").forEach(function (box) {
      var bt = box.textContent || "";
      if (bt.indexOf("Hiring & Brand Ambassadors") === -1) {
        return;
      }
      if (box.querySelector('a[href="/creators"]')) {
        return;
      }
      var ref = Array.prototype.find.call(box.querySelectorAll("a"), function (a) {
        return (a.textContent || "").indexOf("Hiring & Brand Ambassadors") !== -1;
      });
      if (!ref || !ref.parentElement) {
        return;
      }
      var pv = ref.cloneNode(true);
      pv.setAttribute("href", "/creators");
      pv.innerHTML = '<svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" style="margin-right:8px;flex:0 0 18px;"><rect x="9" y="3" width="6" height="11" rx="3" fill="#38bdf8"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M8 21h8" stroke="#bef264" stroke-width="2" fill="none" stroke-linecap="round"/></svg><span>People\'s Voice</span>';
      pv.style.setProperty("display", ref.style.display || "flex", "important");
      ref.parentElement.appendChild(pv);
    });
  }
  ensureCreatorsMenuLink();
  setTimeout(ensureCreatorsMenuLink, 250);
  document.addEventListener("click", function () {
    setTimeout(ensureCreatorsMenuLink, 25);
  });
})();


/* WAC_STATUS_TAB_BELOW_HEADER_FIX */
(function () {
  function fixStatusPlacement() {
    var bar = document.getElementById("wac-merged-tabs");
    if (!bar) {
      return;
    }
    var dirLink = document.querySelector('a[href="/directory"]');
    var hdr = dirLink ? dirLink.closest(".box,.card") : null;
    if (hdr && hdr.parentElement && (bar.compareDocumentPosition(hdr) & Node.DOCUMENT_POSITION_FOLLOWING)) {
      hdr.parentElement.insertBefore(bar, hdr.nextSibling);
    }
    document.querySelectorAll(".wac-tab-hidden").forEach(function (el) {
      if (el.querySelector("input, form, select, textarea, button")) {
        el.classList.remove("wac-tab-hidden");
      }
    });
  }
  fixStatusPlacement();
  setTimeout(fixStatusPlacement, 220);
  setTimeout(fixStatusPlacement, 600);
})();

/* WAC_EXPLICIT_ENGLISH_RESET */
(function () {
  function resetTranslatorToEnglish() {
    try {
      Object.keys(localStorage).forEach(function (k) {
        if (/wac_lang|lang|cache|trans|i18n/i.test(k) && k.indexOf("wac_adv_") !== 0) {
          localStorage.removeItem(k);
        }
      });
      localStorage.setItem("wac_lang", "en");
    } catch (e) {}
  }

  if (new URLSearchParams(location.search).get("lang") === "en") {
    resetTranslatorToEnglish();
  }

  document.addEventListener("click", function (ev) {
    var row = ev.target && ev.target.closest ? ev.target.closest(".wac-lang-opt") : null;
    if (row && (row.textContent || "").indexOf("English") !== -1) {
      ev.preventDefault();
      ev.stopPropagation();
      resetTranslatorToEnglish();
      var u = new URL(location.href);
      u.searchParams.set("lang", "en");
      location.replace(u.toString());
    }
  }, true);

  function seatMergedTabsAfterControls() {
    var bar = document.getElementById("wac-merged-tabs");
    if (!bar) {
      return;
    }
    var ctrl = document.querySelector("select");
    if (!ctrl) {
      return;
    }
    var row = ctrl.parentElement;
    while (row && row.parentElement && row.parentElement.tagName !== "BODY" && row.textContent.indexOf("WORLDWIDE AD CENTER") === -1) {
      if (row.parentElement.textContent.indexOf("WORLDWIDE AD CENTER") !== -1) {
        break;
      }
      row = row.parentElement;
    }
    if (row && row.parentElement && row.nextElementSibling !== bar) {
      row.parentElement.insertBefore(bar, row.nextElementSibling);
    }
  }

  seatMergedTabsAfterControls();
  setTimeout(seatMergedTabsAfterControls, 150);
  setTimeout(seatMergedTabsAfterControls, 450);
})();

/* WAC_CENTER_THREE_DOT_DRAWER */
(function () {
  function matchStatusAndDrawerStyle() {
    var bar = document.getElementById("wac-merged-tabs");
    if (bar) {
      bar.querySelectorAll("a, button").forEach(function (btn) {
        var isActive = btn.classList.contains("active") || btn.getAttribute("aria-selected") === "true";
        btn.style.setProperty("background", "#000000", "important");
        btn.style.setProperty("background-color", "#000000", "important");
        btn.style.setProperty("color", "#ffffff", "important");
        btn.style.setProperty(
          "border",
          isActive ? "0.5px solid #22c55e" : "0.5px solid rgba(226, 232, 240, 0.22)",
          "important"
        );
      });
    }

    document.querySelectorAll("a").forEach(function (a) {
      if ((a.textContent || "").indexOf("Brands, Grants & Outreach") === -1) {
        return;
      }
      var panel = a.parentElement;
      while (panel && panel !== document.body) {
        var cs = window.getComputedStyle(panel);
        if (cs.position === "fixed" || cs.position === "absolute") {
          panel.style.setProperty("position", "fixed", "important");
          panel.style.setProperty("top", "50%", "important");
          panel.style.setProperty("left", "50%", "important");
          panel.style.setProperty("right", "auto", "important");
          panel.style.setProperty("bottom", "auto", "important");
          panel.style.setProperty("transform", "translate(-50%, -50%)", "important");
          panel.style.setProperty("width", "calc(100vw - 44px)", "important");
          panel.style.setProperty("max-width", "310px", "important");
          panel.style.setProperty("box-sizing", "border-box", "important");
          break;
        }
        panel = panel.parentElement;
      }
    });
  }

  matchStatusAndDrawerStyle();
  setTimeout(matchStatusAndDrawerStyle, 150);
  document.addEventListener("click", function () {
    setTimeout(matchStatusAndDrawerStyle, 10);
    setTimeout(matchStatusAndDrawerStyle, 80);
  });
})();
