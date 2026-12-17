(() => {
  document
    .querySelector("[data-password-toggle]")
    ?.addEventListener("click", (event) => {
      const input = document.getElementById("id_password");
      const visible = input.type === "password";
      input.type = visible ? "text" : "password";
      event.currentTarget.textContent = visible ? "إخفاء" : "إظهار";
      event.currentTarget.setAttribute(
        "aria-label",
        visible ? "إخفاء كلمة المرور" : "إظهار كلمة المرور",
      );
    });
  const account = document.querySelector(".merchant-account");
  const orderSearch = document.querySelector("#order-search");
  const searchInput = orderSearch?.querySelector("input");
  const searchToggle = document.querySelector(".order-search-toggle");
  const narrow = window.matchMedia("(max-width: 850px)");
  function showSearch(open) {
    orderSearch?.classList.toggle("is-open", open && narrow.matches);
    searchToggle?.setAttribute("aria-expanded", String(open && narrow.matches));
    if (open) {
      if (account) account.open = false;
      searchInput?.focus();
      searchInput?.select();
    }
  }
  searchToggle?.addEventListener("click", () =>
    showSearch(!orderSearch.classList.contains("is-open")),
  );
  narrow.addEventListener("change", () => showSearch(false));
  document.addEventListener("click", (event) => {
    if (account && !account.contains(event.target)) account.open = false;
    if (
      !orderSearch?.contains(event.target) &&
      !searchToggle?.contains(event.target)
    )
      showSearch(false);
  });
  document.addEventListener("keydown", (event) => {
    if (document.body.classList.contains("merchant-menu-open")) return;
    if (event.key === "Escape") {
      if (account?.open) {
        account.open = false;
        account.querySelector("summary").focus();
      } else if (orderSearch?.classList.contains("is-open")) {
        showSearch(false);
        searchToggle.focus();
      }
    }
    if (
      event.key === "/" &&
      searchInput &&
      !event.ctrlKey &&
      !event.metaKey &&
      !event.altKey &&
      !event.target.closest("input,textarea,select,[contenteditable]")
    ) {
      event.preventDefault();
      showSearch(true);
    }
  });

  const filters = document.getElementById("changelist-filter");
  if (filters) {
    const filterButton = document.createElement("button");
    filterButton.type = "button";
    filterButton.className = "filter-toggle m-button m-button-secondary";
    filterButton.setAttribute("aria-controls", filters.id);
    const applied = filters.querySelector(
      "#changelist-filter-extra-actions a:not(.viewlink,.hidelink)",
    );
    function setExpanded(open) {
      filterButton.setAttribute("aria-expanded", String(open));
      filterButton.textContent = open
        ? "إخفاء الفلاتر"
        : applied
          ? "تعديل الفلاتر المطبّقة"
          : "تصفية النتائج";
      filters.classList.toggle("filters-collapsed", !open);
    }
    filterButton.addEventListener("click", () =>
      setExpanded(filterButton.getAttribute("aria-expanded") !== "true"),
    );
    filters.after(filterButton);
    setExpanded(false);
  }

  // Keep labels beside editable controls when a table row becomes a phone card.
  const productTable = document.querySelector(".model-product #result_list");
  if (productTable) {
    for (const cell of productTable.querySelectorAll(
      "tbody td[class^=field-]",
    )) {
      const title =
        productTable.tHead?.rows[0]?.cells[cell.cellIndex]?.querySelector(
          ".text",
        )?.textContent;
      if (!title) continue;
      const label = document.createElement("span");
      label.className = "mobile-field-label";
      label.textContent = title.trim();
      cell.prepend(label);
      const input = cell.querySelector("input:not([type=hidden])");
      if (input && !input.hasAttribute("aria-label"))
        input.setAttribute("aria-label", title.trim());
    }
    productTable.classList.add("labelled-cells");
  }

  const sidebar = document.getElementById("merchant-navigation");
  const toggle = document.querySelector("[data-menu-toggle]");
  if (!sidebar || !toggle) return;
  const mobile = window.matchMedia("(max-width: 1100px)");
  const close = () => {
    document.body.classList.remove("merchant-menu-open");
    toggle.setAttribute("aria-expanded", "false");
    sidebar.inert = mobile.matches;
    sidebar.removeAttribute("role");
    sidebar.removeAttribute("aria-modal");
  };
  toggle.addEventListener("click", () => {
    document.body.classList.add("merchant-menu-open");
    toggle.setAttribute("aria-expanded", "true");
    sidebar.inert = false;
    sidebar.setAttribute("role", "dialog");
    sidebar.setAttribute("aria-modal", "true");
    sidebar.querySelector("a,button")?.focus();
  });
  document.querySelectorAll("[data-menu-close]").forEach((button) =>
    button.addEventListener("click", () => {
      close();
      toggle.focus();
    }),
  );
  document.addEventListener("keydown", (event) => {
    if (!document.body.classList.contains("merchant-menu-open")) return;
    if (event.key === "Escape") {
      close();
      toggle.focus();
    }
    if (event.key === "Tab") {
      const controls = [...sidebar.querySelectorAll("a,button,summary")].filter(
        (element) => element.getClientRects().length,
      );
      const first = controls[0],
        last = controls.at(-1);
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    }
  });
  mobile.addEventListener("change", close);
  close();
})();
