(() => {
  const editor = document.querySelector(".catalog-editor #content-main > form");
  const list = document.querySelector(".catalog-list #changelist-form");

  function addStepper(input) {
    const group = document.createElement("div");
    group.className = "stock-stepper";
    input.before(group);
    group.append(input);
    for (const delta of [-1, 1]) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = delta === 1 ? "+" : "−";
      button.setAttribute("aria-label", delta === 1 ? "زيادة الكمية" : "إنقاص الكمية");
      button.addEventListener("click", () => {
        input.value = Math.max(0, (input.valueAsNumber || 0) + delta);
        input.dispatchEvent(new Event("input", { bubbles: true }));
        input.dispatchEvent(new Event("change", { bubbles: true }));
      });
      if (delta === 1) group.append(button);
      else group.prepend(button);
    }
    if (list) {
      const status = document.createElement("span");
      status.className = "supply-status";
      const title = input.closest("tr").querySelector("th");
      title?.append(status);
      function refresh() {
        const count = input.valueAsNumber;
        status.hidden = !Number.isInteger(count) || count > 5 || count < 0;
        status.textContent = count ? "مخزون قليل" : "نفد المخزون";
        status.classList.toggle("sold-out", count === 0);
      }
      input.addEventListener("input", refresh);
      refresh();
    }
  }

  function prepareFields(container) {
    for (const input of container.querySelectorAll('input[type="number"][name$="stock_quantity"]')) {
      if (!input.closest(".empty-form, .stock-stepper")) addStepper(input);
    }
    for (const unit of container.querySelectorAll('select[name$="size_unit"]')) {
      if (unit.closest(".empty-form")) continue;
      unit.add(new Option("وحدة أخرى", ""));
      const custom = document.createElement("input");
      custom.type = "text";
      custom.placeholder = "اسم الوحدة";
      custom.setAttribute("aria-label", custom.placeholder);
      custom.maxLength = 30;
      custom.name = unit.name;
      custom.disabled = custom.hidden = true;
      unit.after(custom);
      unit.addEventListener("change", () => {
        custom.disabled = custom.hidden = unit.value !== "";
        if (!custom.disabled) custom.focus();
      });
    }
    for (const input of container.querySelectorAll('input[type="file"]')) {
      if (input.closest(".empty-form")) continue;
      const row = input.closest(".form-row");
      const uploaded = row.querySelector(".file-upload a");
      const alternate = row.closest(".inline-related, form")?.querySelector('input[name$="image_url"]');
      const picker = document.createElement("label");
      picker.className = "catalog-photo-picker";
      const caption = document.createElement("span");
      input.before(picker);
      picker.append(input, caption);
      const preview = document.createElement("img");
      preview.className = "catalog-preview";
      preview.alt = "معاينة الصورة";
      picker.prepend(preview);
      const clear = row.querySelector(".clearable-file-input input");
      if (clear) clear.labels[0].textContent = "إزالة الملف الحالي";
      let localUrl;
      function update() {
        if (localUrl) URL.revokeObjectURL(localUrl);
        localUrl = input.files[0] ? URL.createObjectURL(input.files[0]) : null;
        const url = localUrl || (!clear?.checked && uploaded?.href) || alternate?.value;
        caption.textContent = url ? "تغيير الصورة" : "اختيار صورة من الجهاز";
        preview.hidden = true;
        if (!url) return;
        const base = editor.querySelector(".catalog-layout").dataset.storeUrl || location.origin;
        let source;
        try {
          source = new URL(url, base);
        } catch {
          return;
        }
        if (["https:", "http:", "blob:"].includes(source.protocol)) preview.src = source.href;
      }
      preview.onload = () => { preview.hidden = false; };
      preview.onerror = () => { preview.hidden = true; };
      input.addEventListener("change", () => {
        if (clear && input.files.length) clear.checked = false;
        update();
      });
      clear?.addEventListener("change", update);
      alternate?.addEventListener("change", update);
      update();
    }
  }

  if (editor) {
    prepareFields(editor);
    for (const link of editor.querySelectorAll("a.add-related")) {
      link.setAttribute("aria-label", link.title);
    }
    if (editor.querySelector(".errorlist")) {
      window.addEventListener("load", () => {
        editor.querySelector(".errorlist").scrollIntoView({ block: "center" });
      });
    }
    for (const error of editor.querySelectorAll(".errorlist")) {
      error.closest("details")?.setAttribute("open", "");
    }
    const addLabels = {
      variants: "إضافة حجم أو خيار",
      images: "إضافة صورة",
      attributes: "إضافة خاصية",
      items: "إضافة منتج للباقة",
    };
    document.addEventListener("DOMContentLoaded", () => {
      // Django builds the add links when its inline formsets are initialized.
      window.django.jQuery(() => {
        for (const [name, text] of Object.entries(addLabels)) {
          const link = editor.querySelector("#" + name + "-group .add-row a");
          if (link) link.textContent = text;
        }
      });
    });
    document.addEventListener("formset:added", (event) => {
      prepareFields(event.target);
      event.target.querySelector('input:not([type="hidden"]), textarea')?.focus();
    });
    editor.addEventListener("change", (event) => {
      const field = event.target;
      if (!field.checked || !field.matches('[name$="-is_default"], [name$="-is_primary"]')) return;
      const flag = field.name.split("-").pop();
      for (const other of editor.querySelectorAll('input[name$="-' + flag + '"]')) {
        if (other !== field) other.checked = false;
      }
    });
  }

  if (!list) return;
  const table = list.querySelector("#result_list");
  const search = document.querySelector("#searchbar");
  if (search) search.placeholder = "ابحث بالاسم";
  if (!table) return;
  const selectAll = table.querySelector("#action-toggle");
  if (selectAll) {
    const label = document.createElement("label");
    label.className = "catalog-select-all";
    label.htmlFor = selectAll.id;
    label.textContent = "تحديد الكل";
    list.querySelector(".actions")?.prepend(label);
  }
  const sorter = document.createElement("select");
  sorter.className = "catalog-sort";
  sorter.setAttribute("aria-label", "ترتيب النتائج");
  sorter.add(new Option("ترتيب حسب", ""));
  for (const link of table.querySelectorAll("thead th.sortable .text a")) {
    const column = link.closest("th");
    const arrow = column.classList.contains("ascending") ? " ↓" : " ↑";
    sorter.add(new Option(link.textContent.trim() + arrow, link.href));
  }
  sorter.addEventListener("change", () => {
    if (sorter.value) location.assign(sorter.value);
  });
  const filters = document.querySelector("#changelist-filter");
  filters?.prepend(sorter);
  for (const cell of table.querySelectorAll("tbody td[class^='field-']")) {
    const heading = table.tHead.rows[0].cells[cell.cellIndex]?.querySelector(".text");
    if (!heading) continue;
    const label = document.createElement("span");
    label.className = "mobile-field-label";
    label.textContent = heading.textContent.trim();
    cell.prepend(label);
    const input = cell.querySelector("input:not([type=hidden])");
    if (input) input.setAttribute("aria-label", label.textContent);
  }
  table.classList.add("labelled-cells");
  prepareFields(list);
  const bar = list.querySelector(".catalog-save");
  if (!bar) return;
  list.classList.add("quick-edit");
  list.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && event.target.matches('input[type="number"]')) {
      event.preventDefault();
      if (!bar.hidden) list.requestSubmit(bar.querySelector("button"));
    }
  });
  const controls = [...table.querySelectorAll('input[name^="form-"]:not([type=hidden])')];
  function changed(input) {
    return input.type === "checkbox" ? input.checked !== input.defaultChecked : input.value !== input.defaultValue;
  }
  function markChanges() {
    const dirty = new Set(controls.filter(changed).map((input) => input.closest("tr")));
    for (const error of table.querySelectorAll(".errorlist")) dirty.add(error.closest("tr"));
    for (const row of table.tBodies[0].rows) row.classList.toggle("edited", dirty.has(row));
    bar.hidden = !dirty.size;
    bar.querySelector("span").textContent = "تعديلات غير محفوظة (" + dirty.size + ")";
  }
  list.addEventListener("input", markChanges);
  list.addEventListener("change", markChanges);
  let saving = false;
  window.addEventListener("pageshow", () => {
    saving = false;
    markChanges();
  });
  list.addEventListener("submit", (event) => { saving = !event.defaultPrevented; });
  window.addEventListener("beforeunload", (event) => {
    if (saving || bar.hidden) return;
    event.preventDefault();
    event.returnValue = true;
  });
})();
