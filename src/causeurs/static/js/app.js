/* Les Causeurs: the little the pages need beyond htmx. No library, no build step.
   Toasts (decision 4), the confirm dialog, the builder's sliders, colour and defaults, local times,
   the new salon's line on listen calls, and the settings' questions and tabs. */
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

  /* A toast: text only, never markup, so nothing in it can become HTML. */
  function showToast(kind, text) {
    if (!TITLES[kind]) kind = "error";
    var card = document.createElement("div");
    card.className = "toast-card toast-" + kind;
    card.setAttribute("role", kind === "error" ? "alert" : "status");
    var head = document.createElement("div");
    head.className = "toast-head";
    head.appendChild(iconFor(kind));
    head.appendChild(document.createTextNode(TITLES[kind]));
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

  document.addEventListener("toast", function (event) {
    showToast(event.detail.kind, event.detail.text);
  });

  /* The confirm dialog: go runs only when its button is pressed, never on Cancel or Escape. */
  function ask(title, text, action, go) {
    var dialog = document.getElementById("confirm");
    dialog.querySelector("#confirm-title").textContent = title;
    dialog.querySelector(".confirm-text").textContent = text;
    var button = dialog.querySelector(".confirm-go");
    button.textContent = action;
    dialog.querySelector('[value="cancel"]').onclick = function () { dialog.close(); };
    button.onclick = function () {
      dialog.close();
      go();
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
    ask(source.dataset.confirmTitle || "Are you sure?", question, source.dataset.confirmLabel || "Go ahead", function () {
      event.detail.issueRequest(true);
    });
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
      el.textContent = today ? clock : when.getDate() + " " + MONTHS[when.getMonth()] + " " + when.getFullYear() + " " + clock;
    });
  }

  /* The builder: each slider shows its number, a colour choice repaints the avatar,
     and "Reset to default" puts the default back in its field. */
  document.addEventListener("input", function (event) {
    var el = event.target;
    if (el.type === "range") {
      var out = document.querySelector('output[for="' + el.id + '"]');
      if (out) out.textContent = el.value;
    }
    if (el.name === "hue") {
      var head = document.querySelector("[data-hue-target]");
      if (head) {
        head.className = head.className.replace(/\bhue-[a-z]+\b/, "hue-" + el.value);
      }
    }
  });
  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-reset]");
    if (!button) return;
    var field = document.getElementById(button.dataset.reset);
    if (field) {
      field.value = button.dataset.default;
      field.focus();
    }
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

  document.addEventListener("DOMContentLoaded", function () { localTimes(document); castNote(); showCurrentTab(); });
  document.addEventListener("htmx:afterSettle", function () { localTimes(document); castNote(); });
})();
