/* template_components.js: the behaviour of the Row Actions template component (19 Dec 2026).
   Loaded by every page that uses it (static application file). APEX itself draws the links and the menu and opens it;
   this file adds the rest: questions before an action that is hard to undo, a menu entry that hands its action to the
   page, the row's name on the "more" button, and on a phone the icons inside the menu.
   What a page receives: a "rowaction" event on the report's region, with this.data in a dynamic action =
   { action: "DELETE" or the menu entry's code, id, name, data }. The page's dynamic action does the work and refreshes
   the report. Only action and id go to the server, whose process must check the action, the user's right to it and to
   that row, and the row's status again: name and data are for messages on the screen. */
(function ($) {
  "use strict";
  if (window.rowActionsReady) { return; }                    // the file may be included twice
  window.rowActionsReady = true;

  // Tells the page which action was picked on which row; the event rises to the region.
  // ask: the verb of the question to ask first ("Archive"), or nothing. Delete always asks.
  function pick(el, action, ask) {
    const verb = action === "DELETE" ? "Delete" : ask;
    const fire = function () {
      apex.event.trigger(el, "rowaction", { action: action, id: el.dataset.id, name: el.dataset.name, data: el.dataset.data });
    };
    if (!verb) { fire(); return; }
    // apex.message.confirm shows the text as text, so a name cannot put HTML on the page; the buttons say what they do
    const note = action === "DELETE" && el.dataset.note ? " " + el.dataset.note : "";
    apex.message.confirm(verb + " " + el.dataset.name + "?" + note, function (ok) { if (ok) { fire(); } },
      { title: verb, style: action === "DELETE" ? "danger" : "warning", confirmLabel: verb, cancelLabel: "Keep as it is" });
  }

  // The "more" button of each row says whose it is; done at page load and after every refresh
  function nameButtons() {
    document.querySelectorAll(".row-actions .ra-more").forEach(function (button) {
      button.setAttribute("aria-label", button.title + " for " + button.closest(".row-actions").dataset.name);
    });
  }

  // All handlers listen on the document, so they keep working after a report refreshes or changes page.
  // 1. the delete icon
  $(document).on("click", ".row-actions .ra-delete", function () {
    pick(this.closest(".row-actions"), "DELETE");
  });

  // 2. a menu entry whose link is #action$row-action?do=ARCHIVE&ask=Archive. The row is the one of the menu button APEX
  //    passes, so a link elsewhere on the page with the same address does nothing.
  //    The label is "" and not null: with null, APEX takes the text of any link to this action as the label of every entry.
  $(function () {                                            // apex.actions exists once the page is ready
    apex.actions.add({ name: "row-action", label: "", action: function (event, launcher, args) {
      const button = launcher && $(launcher).closest(".row-actions .ra-more[data-menu]")[0];
      if (button && args && args.do) { pick(button.closest(".row-actions"), args.do, args.ask); }
      return false;                                          // APEX puts the focus back on the menu button
    } });
    nameButtons();
  });
  $(document).on("apexafterrefresh", nameButtons);

  // 3. the list of entries becomes a menu just before APEX opens it, if nothing has done so yet (e.g. rows that came
  //    with a refresh). The capture phase runs before APEX's own menu button code.
  ["click", "keydown"].forEach(function (type) {
    document.addEventListener(type, function (event) {
      const button = event.target.closest ? event.target.closest(".ra-more[data-menu]") : null;
      const $menu = button ? $(document.getElementById(button.dataset.menu)) : $();
      if ($menu.length && !$menu.menu("instance")) { $menu.menu(); }
    }, true);
  });

  // 4. as a menu opens on a phone, the hidden icons go to its top
  $(document).on("menubeforeopen", function (event, ui) {
    const button = document.querySelector('.ra-more[data-menu="' + $.escapeSelector(event.target.id) + '"]');
    if (!button || !ui.menu) { return; }                     // another menu on the page, or a sub-menu
    event.target.classList.add("ra-menu");                   // for the style sheet: larger entries on touch screens
    const own = ui.menu.items.filter(function (item) { return !item.rowIcon; });   // without those of an earlier opening
    const icons = [];
    button.closest(".row-actions").querySelectorAll(".ra-icon").forEach(function (icon) {
      if (icon.offsetParent === null) {
        icons.push({ type: "action", rowIcon: true, label: icon.title, icon: icon.firstElementChild.className,
          action: function () { icon.click(); return false; } });
      }
    });
    if (icons.length && own.length) { icons.push({ type: "separator", rowIcon: true }); }
    ui.menu.items = icons.concat(own);
  });
}(apex.jQuery));
