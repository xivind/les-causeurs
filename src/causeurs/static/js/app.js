/* Les Causeurs: the little the pages need beyond htmx. No library, no build step.
   Toasts (decision 4), the confirm dialog, the builder's sliders, colour and defaults, local times. */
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

  /* The confirm dialog, in place of the browser's own, for every hx-confirm. */
  document.addEventListener("htmx:confirm", function (event) {
    var question = event.detail.question;
    if (!question) return;
    event.preventDefault();
    var source = event.detail.elt;
    var dialog = document.getElementById("confirm");
    dialog.querySelector("#confirm-title").textContent = source.dataset.confirmTitle || "Are you sure?";
    dialog.querySelector(".confirm-text").textContent = question;
    var go = dialog.querySelector(".confirm-go");
    go.textContent = source.dataset.confirmLabel || "Go ahead";
    dialog.querySelector('[value="cancel"]').onclick = function () { dialog.close(); };
    go.onclick = function () {
      dialog.close();
      event.detail.issueRequest(true);
    };
    dialog.showModal();
    dialog.querySelector('[value="cancel"]').focus();
  });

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

  document.addEventListener("DOMContentLoaded", function () { localTimes(document); });
  document.addEventListener("htmx:afterSettle", function () { localTimes(document); });
})();
