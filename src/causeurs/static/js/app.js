/* Les Causeurs: the little the pages need beyond htmx. No library, no build step.
   Toasts (decision 4), the confirm dialog, the builder's sliders, colour and defaults, local times,
   the new salon's line on listen calls, the settings' questions and tabs, and the live
   salon page with its message box and its menus. */
(function () {
  "use strict";

  var TITLES = { ok: "Done", warning: "Not done", error: "Error" };

  function iconFor(kind) {
    var template = document.getElementById("toast-icons");
    var found = template && template.content.querySelector('[data-kind="' + kind + '"] svg');
    return found ? found.cloneNode(true) : document.createTextNode("");
  }

  function closeToast(card) {
    if (card.classList.contains("leaving")) return;
    card.classList.add("leaving");
    card.addEventListener("animationend", function () { card.remove(); });
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) card.remove();
  }

  /* A toast: text only, never markup, so nothing in it can become HTML. It takes the place of one
     that says the same, so that saving field after field does not cover the page. */
  function showToast(kind, text, title) {
    if (!TITLES[kind]) kind = "error";
    document.querySelectorAll("#toasts .toast-" + kind).forEach(function (old) {
      if (old.querySelector(".toast-text").textContent === text) old.remove();
    });
    var card = document.createElement("div");
    card.className = "toast-card toast-" + kind;
    card.setAttribute("role", kind === "error" ? "alert" : "status");
    var head = document.createElement("div");
    head.className = "toast-head";
    head.appendChild(iconFor(kind));
    head.appendChild(document.createTextNode(title || TITLES[kind]));
    var close = document.createElement("button");
    close.type = "button";
    close.className = "x";
    close.setAttribute("aria-label", "Close");
    close.appendChild(iconFor("close"));
    close.addEventListener("click", function () { closeToast(card); });
    head.appendChild(close);
    var body = document.createElement("div");
    body.className = "toast-text";
    body.textContent = text;
    card.appendChild(head);
    card.appendChild(body);
    if (kind !== "error") {
      var rail = document.createElement("div");
      rail.className = "toast-rail";
      var bar = document.createElement("div");
      bar.className = "toast-bar";
      bar.addEventListener("animationend", function () { closeToast(card); });
      rail.appendChild(bar);
      card.appendChild(rail);
    }
    document.getElementById("toasts").appendChild(card);
  }

  /* A request that fails says so; an agent's field says it in its own words. */
  function failed(event) {
    var detail = event.detail;
    if (detail.requestConfig.verb === "get" || detail.elt.matches("#builder [hx-put]")) return;
    showToast("error", "The app did not answer, so nothing may have changed. Try again.");
  }
  ["htmx:sendError", "htmx:responseError", "htmx:timeout"].forEach(function (name) { document.addEventListener(name, failed); });

  document.addEventListener("toast", function (event) {
    showToast(event.detail.kind, event.detail.text, event.detail.title);
  });

  /* The confirm dialog: go runs only when its button is pressed, never on Cancel or Escape. It is
     given whether the choice was ticked, when the question comes with one. */
  function ask(title, text, action, go, choice) {
    var dialog = document.getElementById("confirm");
    dialog.querySelector("#confirm-title").textContent = title;
    dialog.querySelector(".confirm-text").textContent = text;
    var button = dialog.querySelector(".confirm-go");
    var box = dialog.querySelector(".confirm-choice");
    box.checked = false;
    box.parentNode.hidden = !choice;
    box.nextElementSibling.textContent = choice || "";
    button.textContent = action;
    dialog.querySelector('[value="cancel"]').onclick = function () { dialog.close(); };
    button.onclick = function () {
      dialog.close();
      go(box.checked);
    };
    dialog.showModal();
    dialog.querySelector('[value="cancel"]').focus();
  }

  /* It takes the place of the browser's own for every hx-confirm. */
  document.addEventListener("htmx:confirm", function (event) {
    var question = event.detail.question;
    if (!question) return;
    event.preventDefault();
    var source = event.detail.elt;
    ask(source.dataset.confirmTitle || "Are you sure?", question, source.dataset.confirmLabel || "Go ahead", function (chosen) {
      if (chosen) source.dataset.chosen = "yes"; else delete source.dataset.chosen;
      event.detail.issueRequest(true);
    }, source.dataset.confirmChoice);
  });
  document.addEventListener("htmx:configRequest", function (event) {
    var source = event.detail.elt;
    if (source.dataset.chosen) event.detail.parameters[source.dataset.choiceName] = "yes";
  });

  /* A setting the server asks about first: its row is already back to the stored value, so only
     going ahead has anything to do, and it sends the same change confirmed. */
  document.addEventListener("ask", function (event) {
    var asked = event.detail;
    ask(asked.title, asked.text, asked.action, function () {
      htmx.ajax("PUT", asked.url, {
        target: document.getElementById(asked.row),
        swap: "outerHTML",
        values: { value: asked.value, confirmed: "yes" }
      });
    });
  });

  /* Tabs that scroll sideways on a phone start with the current one in view. */
  function showCurrentTab() {
    document.querySelectorAll(".tabs").forEach(function (tabs) {
      var current = tabs.querySelector('[aria-current="page"]');
      if (current) tabs.scrollLeft = current.offsetLeft - (tabs.clientWidth - current.offsetWidth) / 2;
    });
  }

  /* Times are stored in UTC; show them in the reader's own time, as the style guide writes them. */
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  function two(n) { return (n < 10 ? "0" : "") + n; }
  function localTimes(root) {
    root.querySelectorAll("time[datetime]").forEach(function (el) {
      var when = new Date(el.getAttribute("datetime"));
      if (isNaN(when)) return;
      var now = new Date();
      var clock = two(when.getHours()) + ":" + two(when.getMinutes());
      var today = when.toDateString() === now.toDateString();
      var text = el.hasAttribute("data-clock") ? clock + ":" + two(when.getSeconds()) : today ? clock : when.getDate() + " " + MONTHS[when.getMonth()] + " " + when.getFullYear() + " " + clock;
      if (el.textContent !== text) el.textContent = text;
    });
  }

  /* The builder: each slider shows its number, a colour choice repaints what wears it,
     and "Reset to default" puts the default back in its field, as if it were typed there. */
  document.addEventListener("input", function (event) {
    var el = event.target;
    if (el.type === "range") {
      var out = document.querySelector('output[for="' + el.id + '"]');
      if (out) out.textContent = el.value;
    }
    if (el.name === "hue") {
      document.querySelectorAll("[data-hue-target]").forEach(function (part) {
        part.className = part.className.replace(/\bhue-[a-z]+\b/, "hue-" + el.value);
      });
    }
  });
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-reset]");
    if (!button) return;
    var field = document.getElementById(button.dataset.reset);
    if (field) {
      var same = valueOf(field) === button.dataset.default;
      if (field.type === "checkbox") field.checked = button.dataset.default === "on";
      else field.value = button.dataset.default;
      field.focus();
      field.dispatchEvent(new Event("input", { bubbles: true }));
      if (!same) field.dispatchEvent(new Event("change", { bubbles: true }));
    }
  });
  /* A field that was refused because the agent had changed it is sent again as it is. */
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-save]");
    if (!button) return;
    var field = document.getElementById(button.dataset.save);
    field.focus();
    field.dispatchEvent(new Event("change", { bubbles: true }));
  });
  /* Undo lets go of what is half written in its field: pressing it does not leave the field, and
     the field holds no edit when it is drawn again, for either would save that text. */
  document.addEventListener("mousedown", function (event) {
    if (event.target.closest("[data-undo]")) event.preventDefault();
  });
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-undo]");
    if (!button) return;
    var field = document.getElementById(button.dataset.undo);
    field.value = field.defaultValue;
  });
  /* A switch is on or off; its value is what it sends when it is on. */
  function valueOf(field) {
    return field.type === "checkbox" ? (field.checked ? "on" : "off") : field.value.trim();
  }
  /* The link, and the badge by the label, are there only while the field differs from the default. */
  function showResets() {
    document.querySelectorAll("[data-reset]").forEach(function (button) {
      var value = valueOf(document.getElementById(button.dataset.reset));
      var number = value !== "" && Number(value.replace(/[\s,]/g, "")) === Number(button.dataset.default);
      button.hidden = value === button.dataset.default || number;
      var badge = document.querySelector('[data-changed="' + button.dataset.reset + '"]');
      if (badge) badge.hidden = button.hidden;
    });
  }
  document.addEventListener("input", showResets);
  document.addEventListener("change", showResets);

  /* An agent's fields save as they are left, one at a time. A field's default is the value that is
     stored, so a field that differs from it is not saved: refused, on its way, or still being typed.
     A new agent's fields all differ until it is created. A switch sends "off" from a hidden field
     and, when it is on, "on" after it: the last one counts, and the hidden field never changes. */
  function stored(input, value) {
    if (input.type === "hidden") return;
    if (input.type === "checkbox") { input.defaultChecked = value === "on"; return; }
    if (input.type === "radio") input.defaultChecked = input.value === value;
    else if (input.options) Array.prototype.forEach.call(input.options, function (o) { o.defaultSelected = o.value === value; });
    else input.defaultValue = value;
  }
  function differs(input) {
    if (input.type === "radio" || input.type === "checkbox") return input.checked !== input.defaultChecked;
    if (input.options) return Array.prototype.some.call(input.options, function (o) { return o.selected && !o.defaultSelected; });
    return input.value !== input.defaultValue;
  }
  /* A link pressed while a field is on its way waits for the answer, then goes where it points. */
  var next = null;
  document.addEventListener("change", function (event) {
    var field = event.target.closest("#builder [hx-put]");
    if (field) field.dataset.saving = "yes";
  });
  document.addEventListener("click", function (event) {
    var link = event.target.closest("a[href]");
    if (!link || link.origin !== location.origin || link.getAttribute("href")[0] === "#") return;
    if (event.ctrlKey || event.metaKey || event.shiftKey || !document.querySelector("#builder [data-saving]")) return;
    event.preventDefault();
    next = link.href;
  });
  /* The text a field was showing goes along, so that a newer one by the agent is not lost. */
  document.addEventListener("htmx:configRequest", function (event) {
    var field = event.detail.elt;
    var input = field.matches("#builder [hx-put]") && field.querySelector("textarea, input[type=range]");
    if (input) event.detail.parameters.seen = input.defaultValue;
  });
  function inputsOf(root) { return Array.prototype.slice.call(root.querySelectorAll("[name]")); }
  document.addEventListener("htmx:afterRequest", function (event) {
    var field = event.detail.elt;
    if (!field.matches("#builder [hx-put]")) return;
    delete field.dataset.saving;
    if (!event.detail.successful) {
      next = null;
      showToast("error", "The app did not confirm the change, so it may not be saved. Change the field again.");
      return;
    }
    var refused = field.querySelector(".said .err") !== null;
    var newer = field.querySelector("[data-newer]");
    inputsOf(field).forEach(function (input) {
      if (input.classList.contains("field")) input.classList.toggle("bad", refused);
      if (refused) {
        input.setAttribute("aria-invalid", "true");
        if (newer) stored(input, newer.dataset.default);
      } else {
        input.removeAttribute("aria-invalid");
        stored(input, String(event.detail.requestConfig.formData.getAll(input.name).pop()));
      }
    });
    if (refused) next = null;
    if (next && !document.querySelector("#builder [data-saving]")) location.href = next;
  });
  window.addEventListener("beforeunload", function (event) {
    var root = document.getElementById("builder");
    if (root && (root.hasAttribute("data-unsaved") || inputsOf(root).some(differs))) event.preventDefault();
  });

  /* The new salon: the line under the cast says what the picked agents cost in listen calls. */
  function castNote() {
    var note = document.querySelector("[data-cast-note]");
    if (!note) return;
    var count = document.querySelectorAll('input[name="cast"]:checked').length;
    var most = parseInt(document.getElementById("f-max_agents").value, 10);
    var text = note.querySelector("span");
    text.textContent = "";
    note.classList.toggle("over", !isNaN(most) && count > most);
    if (count === 0) {
      text.textContent = "Pick at least two agents.";
      return;
    }
    var head = document.createElement("b");
    head.textContent = count + (isNaN(most) ? "" : " of " + most) + (count === 1 && isNaN(most) ? " agent." : " agents.");
    var agents = count === 1 ? "1 agent" : count + " agents";
    var calls = count === 1 ? "1 listen call" : count + " listen calls";
    text.appendChild(head);
    text.appendChild(document.createTextNode(" Every agent listens to every message: with " + agents + ", each message costs " + calls + "."));
  }
  document.addEventListener("change", function (event) {
    if (event.target.name === "cast") castNote();
  });
  document.addEventListener("input", function (event) {
    if (event.target.id === "f-max_agents") castNote();
  });

  /* The salon page follows its stream. The page itself remembers the last number it saw: when the
     extension opens a fresh connection after a refused one, the browser sends no Last-Event-ID, so
     the number goes in the URL; without it, messages would show twice. */
  function live() { return document.getElementById("live"); }
  var source = null;
  htmx.createEventSource = function (url) {
    var page = live();
    var after = page ? page.dataset.last : "0";
    source = new EventSource(url.split("?")[0] + "?after=" + after);
    source.addEventListener("toast", function (event) {
      var toast = JSON.parse(event.data);
      showToast(toast.kind, toast.text, toast.title);
    });
    return source;
  };
  /* A page that is left closes its stream at once. The browser may keep the page for the back
     button, and its stream with it, and it opens only a few connections to one host: the next
     page's requests would wait for one. A page that comes back is loaded again. */
  window.addEventListener("pagehide", function () { if (source) source.close(); });
  window.addEventListener("pageshow", function (event) { if (event.persisted && source) location.reload(); });

  /* New messages scroll into view only for a reader who is at the end. Whether they are is known
     from their last scroll, not from where the list stands now: a notice above it or the typing
     line below changes its height, and that must not look like scrolling away. */
  var NEAR = 48;
  var following = true;
  var observed = null;
  var resized = new ResizeObserver(function () { if (following) toEnd(); });
  function messages() { return document.getElementById("messages"); }
  function button() { return document.querySelector(".to-end"); }
  function toEnd() {
    var list = messages();
    if (!list) return;
    following = true;
    list.scrollTop = list.scrollHeight;
    button().hidden = true;
  }
  function followList() {
    var list = messages();
    if (list === observed) return;
    resized.disconnect();
    observed = list;
    if (!list) return;
    resized.observe(list);
    toEnd();
  }
  document.addEventListener("scroll", function (event) {
    var list = messages();
    if (!list || event.target !== list) return;
    following = list.scrollHeight - list.scrollTop - list.clientHeight <= NEAR;
    if (following) button().hidden = true;
  }, true);
  document.addEventListener("click", function (event) {
    if (event.target.closest(".to-end")) toEnd();
  });

  /* What floats beside the button that opens it: the emoji, the invitations, an agent's menu. Each
     is in the page once, outside what the stream draws again, so that it stays open. "of" in its
     requests stands for the message or the agent it was opened on. */
  var GAP = 8;
  function place(pop, opener) {
    var at = opener.getBoundingClientRect();
    var menu = pop.classList.contains("pop-menu");
    var left = menu ? at.right - pop.offsetWidth : at.left;
    var above = at.top - pop.offsetHeight - GAP;
    var below = at.bottom + GAP;
    var fits = below + pop.offsetHeight + GAP <= window.innerHeight;
    pop.style.left = Math.max(GAP, Math.min(left, window.innerWidth - pop.offsetWidth - GAP)) + "px";
    pop.style.top = Math.max(GAP, (menu && fits) || above < GAP ? below : above) + "px";
  }
  function show(pop, id) {
    var opener = document.getElementById(id);
    if (!opener) return;
    pop.dataset.by = id;
    if (!pop.matches(":popover-open")) pop.showPopover();
    place(pop, opener);
    var first = pop.querySelector("button:not([hidden]), a");
    if (first) first.focus();
  }
  function anyEmoji(pop, wanted) {
    pop.querySelector("[data-few]").hidden = wanted;
    pop.querySelector("[data-any]").hidden = !wanted;
    if (wanted) pop.querySelector("input").value = "";
    if (wanted) pop.querySelector("input").focus();
  }
  document.addEventListener("click", function (event) {
    var opener = event.target.closest("[popovertarget]");
    if (!opener) return;
    event.preventDefault();
    var pop = document.getElementById(opener.getAttribute("popovertarget"));
    if (!pop) return;
    if (pop.matches(":popover-open") && pop.dataset.by === opener.id) {
      pop.hidePopover();
      return;
    }
    pop.dataset.of = opener.dataset.of || "";
    if (opener.dataset.fetch) {
      htmx.ajax("GET", opener.dataset.fetch, { target: pop, swap: "innerHTML" }).then(function () { show(pop, opener.id); });
      return;
    }
    if (pop.id === "react") anyEmoji(pop, false);
    var snooze = pop.querySelector("[data-snooze]");
    if (snooze) {
      snooze.hidden = opener.dataset.snoozed === "yes";
      pop.querySelector("a").href = opener.closest(".seat").querySelector(".seat-who").href;
    }
    show(pop, opener.id);
  });
  document.addEventListener("click", function (event) {
    var pop = event.target.closest("#react");
    if (!pop) return;
    if (event.target.closest("[data-any-emoji]")) {
      anyEmoji(pop, true);
      place(pop, document.getElementById(pop.dataset.by) || pop);
    }
    if (event.target.closest("[data-few-emoji]")) {
      anyEmoji(pop, false);
      place(pop, document.getElementById(pop.dataset.by) || pop);
    }
  });
  document.addEventListener("htmx:configRequest", function (event) {
    var pop = event.detail.elt.closest("[popover]");
    if (pop) event.detail.path = event.detail.path.replace("/of", "/" + pop.dataset.of);
  });

  /* The message box. Enter sends, except where the keyboard is on the screen: there it makes a new
     line, as Shift+Enter does everywhere, and the button sends. */
  var names = [];
  var picked = 0;
  var sent = { text: "", quote: "" };
  function box() { return document.getElementById("say-text"); }
  function grow() {
    var text = box();
    text.style.height = "auto";
    text.style.height = text.scrollHeight + "px";
  }
  function dropReply() {
    var form = document.getElementById("say-form");
    form.elements.quote.value = "";
    form.querySelector(".say-reply").hidden = true;
  }
  document.addEventListener("click", function (event) {
    if (event.target.closest("[data-drop-reply]")) {
      dropReply();
      box().focus();
    }
    var button = event.target.closest("[data-reply]");
    var form = document.getElementById("say-form");
    if (!button || !form) return;
    var message = button.closest(".msg");
    var reply = form.querySelector(".say-reply");
    var hue = message.className.match(/\bhue-[a-z]+\b/);
    reply.className = "say-reply small" + (hue ? " " + hue[0] : "");
    reply.querySelector("b").textContent = button.getAttribute("aria-label");
    reply.querySelector("p").textContent = message.querySelector(".message, .emoji, .remark").textContent;
    form.elements.quote.value = button.dataset.reply;
    reply.hidden = false;
    box().focus();
  });

  /* Whether the server did what was asked: a refusal leaves the page as it is, and says so. What is
     written, or picked to reply to, while a message is on its way is for the next one. */
  function done(detail) { return detail.successful && !detail.xhr.getResponseHeader("HX-Reswap"); }
  document.addEventListener("htmx:beforeRequest", function (event) {
    if (event.detail.elt.id === "say-form") sent = { text: box().value, quote: event.detail.elt.elements.quote.value };
  });
  document.addEventListener("htmx:afterRequest", function (event) {
    if (!done(event.detail)) return;
    var pop = event.detail.elt.closest("[popover]");
    if (pop && pop.matches(":popover-open")) pop.hidePopover();
    if (event.detail.elt.id !== "say-form") return;
    var text = box();
    if (text.value.indexOf(sent.text) === 0) text.value = text.value.slice(sent.text.length);
    if (event.detail.elt.elements.quote.value === sent.quote) dropReply();
    grow();
    toEnd();
  });

  /* Typing @ offers the agents who can answer, read from the Side bar: not the snoozed, nor those
     out of tokens. */
  function asked() {
    var text = box();
    var found = text.value.slice(0, text.selectionStart).match(/(?:^|[^\p{L}\p{N}_])@([^@\n]*)$/u);
    return found ? found[1].toLowerCase() : null;
  }
  function closeNames() {
    names = [];
    document.getElementById("say-names").hidden = true;
    box().removeAttribute("aria-activedescendant");
  }
  function mark(index) {
    picked = (index + names.length) % names.length;
    document.querySelectorAll("#say-names [role=option]").forEach(function (option, at) {
      option.setAttribute("aria-selected", at === picked ? "true" : "false");
      if (at === picked) option.scrollIntoView({ block: "nearest" });
    });
    box().setAttribute("aria-activedescendant", "say-name-" + picked);
  }
  function offerNames() {
    var typed = asked();
    if (typed === null) return closeNames();
    var seats = Array.from(document.querySelectorAll("#seats [data-names]")).filter(function (seat) {
      var name = seat.dataset.names.toLowerCase();
      return name.indexOf(typed) === 0 || name.split(" ").some(function (word) { return word.indexOf(typed) === 0; });
    });
    if (!seats.length) return closeNames();
    var list = document.getElementById("say-names");
    list.textContent = "";
    names = seats.map(function (seat, index) {
      var option = document.createElement("div");
      option.id = "say-name-" + index;
      option.className = "dropdown-item person " + seat.querySelector(".seat-who").className.replace("seat-who", "");
      option.setAttribute("role", "option");
      var avatar = seat.querySelector(".avatar").cloneNode(true);
      avatar.classList.add("sm");
      var words = document.createElement("span");
      words.className = "person-words";
      var name = document.createElement("span");
      name.className = "voice-name voice";
      name.textContent = seat.dataset.names;
      var role = document.createElement("span");
      role.className = "small muted";
      role.textContent = seat.dataset.role;
      words.append(name, role);
      option.append(avatar, words);
      list.append(option);
      return seat.dataset.names;
    });
    list.hidden = false;
    mark(0);
  }
  function pick(index) {
    var text = box();
    var end = text.selectionStart;
    var start = text.value.slice(0, end).lastIndexOf("@");
    text.setRangeText("@" + names[index] + " ", start, end, "end");
    closeNames();
    grow();
    text.focus();
  }
  document.addEventListener("input", function (event) {
    if (event.target.id !== "say-text") return;
    grow();
    offerNames();
  });
  document.addEventListener("mousedown", function (event) {
    if (event.target.closest("#say-names")) event.preventDefault();
  });
  document.addEventListener("click", function (event) {
    var option = event.target.closest("#say-names [role=option]");
    if (option) pick(Array.from(option.parentNode.children).indexOf(option));
  });
  document.addEventListener("focusout", function (event) {
    if (event.target.id === "say-text" && names.length) closeNames();
  });
  document.addEventListener("keydown", function (event) {
    if (event.isComposing) return;
    if (event.key === "Enter" && event.target.matches(".salon-field textarea")) {
      event.preventDefault();
      event.target.blur();
      return;
    }
    if (event.target.id !== "say-text") return;
    if (names.length && ["ArrowDown", "ArrowUp", "Enter", "Tab", "Escape"].indexOf(event.key) >= 0) {
      event.preventDefault();
      if (event.key === "ArrowDown") mark(picked + 1);
      else if (event.key === "ArrowUp") mark(picked - 1);
      else if (event.key === "Escape") closeNames();
      else pick(picked);
      return;
    }
    if (event.key === "Enter" && !event.shiftKey && !window.matchMedia("(pointer: coarse)").matches) {
      event.preventDefault();
      event.target.form.requestSubmit();
    }
  });

  /* A button that opens a panel for one field's sake puts the cursor there. */
  document.addEventListener("shown.bs.offcanvas", function (event) {
    var wanted = event.relatedTarget && event.relatedTarget.dataset.focus;
    if (wanted) document.getElementById(wanted).select();
  });

  /* The salon dashboard. Its insides are asked for each time it opens; while it is open, each
     item of the page's stream asks, at most once a second, for the figures and for the lines
     newer than the newest shown. When more came than a page holds, the server sends the newest
     page in the list's place. Closed, it asks for nothing. */
  var PACE = 1000;
  var asking = false;
  var askAgain = false;
  var soon = null;
  function dashboard() { return document.getElementById("dashboard"); }
  function streamLines() { return document.getElementById("stream-lines"); }
  function showTab() {
    var selected = document.querySelector('#dashboard [role="tab"][aria-selected="true"]');
    document.querySelectorAll("#dashboard .dash-tab").forEach(function (pane) {
      pane.hidden = !selected || pane.id !== selected.dataset.dashTab;
    });
  }
  function linesUrl(list, extra) {
    return dashboard().dataset.base + "/stream?groups=" + encodeURIComponent(list.dataset.groups) + (extra || "");
  }
  function refresh() {
    var panel = dashboard();
    var list = streamLines();
    if (!panel || !panel.classList.contains("show") || !list) return;
    if (asking) {
      askAgain = true;
      return;
    }
    asking = true;
    var newest = list.querySelector("[data-cursor]");
    Promise.all([
      htmx.ajax("GET", panel.dataset.base + "/figures", { target: "#dash-figures", swap: "innerHTML" }),
      htmx.ajax("GET", linesUrl(list, newest ? "&after=" + newest.dataset.cursor : ""), { source: list, target: list, swap: newest ? "afterbegin" : "innerHTML" })
    ]).finally(function () {
      asking = false;
      if (askAgain) {
        askAgain = false;
        later();
      }
    });
  }
  function later() {
    if (soon) return;
    soon = setTimeout(function () {
      soon = null;
      refresh();
    }, PACE);
  }
  document.addEventListener("show.bs.offcanvas", function (event) {
    var panel = event.target;
    if (panel.id !== "dashboard") return;
    htmx.ajax("GET", panel.dataset.base + "/dashboard", { target: "#dashboard-body", swap: "innerHTML" }).then(showTab);
  });
  document.addEventListener("click", function (event) {
    var tab = event.target.closest("#dashboard [role=tab]");
    if (tab) {
      tab.parentNode.querySelectorAll("[role=tab]").forEach(function (each) {
        each.setAttribute("aria-selected", each === tab ? "true" : "false");
      });
      showTab();
      return;
    }
    var filter = event.target.closest("#dashboard .filter");
    var list = streamLines();
    if (!filter || !list) return;
    filter.parentNode.querySelectorAll(".filter").forEach(function (each) {
      each.setAttribute("aria-pressed", each === filter ? "true" : "false");
    });
    list.dataset.groups = filter.dataset.groups;
    htmx.ajax("GET", linesUrl(list), { source: list, target: list, swap: "innerHTML" });
  });
  document.addEventListener("htmx:sseMessage", later);

  function lost(shown) {
    var line = document.querySelector(".lost");
    if (line) line.hidden = !shown;
  }
  document.addEventListener("htmx:sseOpen", function () { lost(false); });
  document.addEventListener("htmx:sseError", function () { lost(true); });
  document.addEventListener("htmx:sseBeforeMessage", function (event) {
    var page = live();
    if (page && event.detail.lastEventId) page.dataset.last = event.detail.lastEventId;
  });
  document.addEventListener("htmx:sseMessage", function (event) {
    if (!messages()) return;
    localTimes(document);
    if (following) toEnd();
    else if (event.detail.type === "message") button().hidden = false;
  });

  document.addEventListener("DOMContentLoaded", function () { localTimes(document); castNote(); showCurrentTab(); followList(); showResets(); });
  /* A part drawn again: one that is the same stays, so its movement and the focus go on; a new one
     has its times put right before it is seen. The message box stays until the salon ends, locked
     while nobody would hear, and a field of the Salon settings as long as the cursor is in it. */
  function lockBox(fresh) {
    var wanted = fresh.querySelector("#say-box");
    if (!wanted) return;
    document.getElementById("say-box").disabled = wanted.disabled;
    box().placeholder = wanted.querySelector("textarea").placeholder;
    if (wanted.disabled) closeNames();
  }
  document.addEventListener("htmx:oobBeforeSwap", function (event) {
    var shown = event.detail.target;
    var fresh = event.detail.fragment.firstElementChild;
    localTimes(event.detail.fragment);
    if (shown.isEqualNode(fresh)) event.detail.shouldSwap = false;
    if (fresh.matches(".cut") && document.getElementById(fresh.id)) event.detail.shouldSwap = false;
    if (shown.id === "say" && shown.dataset.open === fresh.dataset.open) {
      event.detail.shouldSwap = false;
      lockBox(fresh);
    }
    if (shown.matches(".salon-field") && shown.contains(document.activeElement)) event.detail.shouldSwap = false;
  });
  document.addEventListener("htmx:oobAfterSwap", function () {
    localTimes(document);
    var title = document.getElementById("salon-title");
    if (title) document.title = title.textContent + " · Les Causeurs";
  });
  /* An overview left open past midnight: yesterday's times get their date, also when no tile changed. */
  document.addEventListener("htmx:afterRequest", function (event) {
    if (event.target.id === "tiles-poll") localTimes(document);
  });
  document.addEventListener("htmx:afterSettle", function () { localTimes(document); castNote(); followList(); showResets(); });
})();
