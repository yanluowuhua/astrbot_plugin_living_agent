/* ==========================================================================
   UI kit — trusted static icons, DOM helpers, dialogs, toasts, drawers
   ========================================================================== */

const SVG_NS = "http://www.w3.org/2000/svg";

const ICONS = {
  scroll:
    '<path d="M7 3.5h10.5v13a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V6.5a3 3 0 0 1 3-3Z"/><path d="M8 3.5v16"/><path d="M11 8h4M11 11.5h4"/>',
  compass:
    '<circle cx="12" cy="12" r="8.5"/><path d="m14.9 9.1-1.7 4.1-4.1 1.7 1.7-4.1 4.1-1.7Z"/>',
  leaf:
    '<path d="M20 4C11 4 5 8.5 5 15c0 2.5 1 4 1 4s1.5-1.5 4-2c7-1.5 10-6 10-13Z"/><path d="M5.5 19.5C9 14 13 10.5 18 7.5"/>',
  sliders:
    '<path d="M4 7h9M19 7h1M4 17h3M13 17h7"/><circle cx="16" cy="7" r="2.2"/><circle cx="10" cy="17" r="2.2"/>',
  sun:
    '<circle cx="12" cy="12" r="4"/><path d="M12 2.5v2.2M12 19.3v2.2M2.5 12h2.2M19.3 12h2.2M5.3 5.3l1.6 1.6M17.1 17.1l1.6 1.6M18.7 5.3l-1.6 1.6M6.9 17.1l-1.6 1.6"/>',
  moon:
    '<path d="M20 14.6A8.6 8.6 0 0 1 9.4 4 8.6 8.6 0 1 0 20 14.6Z"/>',
  sunrise:
    '<path d="M3.5 18.5h17M7 14.5a5 5 0 0 1 10 0"/><path d="M12 4v3M5.2 7.8l2 2M18.8 7.8l-2 2"/>',
  sunset:
    '<path d="M3.5 18.5h17M7 14.5a5 5 0 0 1 10 0"/><path d="M12 7V4M5.2 6.8l2 2M18.8 6.8l-2 2M9.5 20.5l2.5 2 2.5-2"/>',
  chevronLeft: '<path d="m14.5 5-7 7 7 7"/>',
  chevronRight: '<path d="m9.5 5 7 7-7 7"/>',
  chevronDown: '<path d="m5 9.5 7 7 7-7"/>',
  chevronUp: '<path d="m5 14.5 7-7 7 7"/>',
  calendar:
    '<rect x="3.5" y="5" width="17" height="15.5" rx="2.2"/><path d="M8 2.8v4M16 2.8v4M3.5 10.2h17"/>',
  expand:
    '<path d="M9 4H4v5M15 4h5v5M9 20H4v-5M15 20h5v-5"/>',
  collapse:
    '<path d="M4 9h5V4M20 9h-5V4M4 15h5v5M20 15h-5v5"/>',
  refresh:
    '<path d="M20 12a8 8 0 1 1-2.4-5.7"/><path d="M20 4.5V10h-5.5"/>',
  play: '<path d="M8 5.2v13.6L19 12 8 5.2Z"/>',
  pause: '<path d="M9 5v14M15 5v14"/>',
  stop: '<rect x="6.5" y="6.5" width="11" height="11" rx="2"/>',
  spark:
    '<path d="M12 3.2c.6 4.7 3.1 7.2 7.8 7.8-4.7.6-7.2 3.1-7.8 7.8-.6-4.7-3.1-7.2-7.8-7.8 4.7-.6 7.2-3.1 7.8-7.8Z"/>',
  pin:
    '<path d="M12 21s7-5.6 7-11a7 7 0 1 0-14 0c0 5.4 7 11 7 11Z"/><circle cx="12" cy="10" r="2.6"/>',
  trash:
    '<path d="M4 7h16M9.2 7V5.2h5.6V7M6.6 7l1 12.8h8.8l1-12.8M10 10.8v5.6M14 10.8v5.6"/>',
  download:
    '<path d="M12 4v11M7.6 11.4 12 15.8l4.4-4.4M4.8 20h14.4"/>',
  search:
    '<circle cx="11" cy="11" r="6.8"/><path d="m16 16 4.2 4.2"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  check: '<path d="m5 12.6 4.6 4.6L19 7.4"/>',
  alert:
    '<path d="M12 3.8 2.9 19.5h18.2L12 3.8Z"/><path d="M12 9.2v4.6M12 17.1v.1"/>',
  info:
    '<circle cx="12" cy="12" r="8.6"/><path d="M12 10.8v5.4M12 7.6v.1"/>',
  eye:
    '<path d="M2.6 12S6 6.4 12 6.4 21.4 12 21.4 12 18 17.6 12 17.6 2.6 12 2.6 12Z"/><circle cx="12" cy="12" r="2.7"/>',
  eyeOff:
    '<path d="M4 4.5 20 20M9.8 9.9a3 3 0 0 0 4.2 4.2"/><path d="M6.6 6.7C4.2 8.3 2.6 12 2.6 12S6 17.6 12 17.6c1.6 0 3-.4 4.2-1M10 6.7c.6-.2 1.3-.3 2-.3 6 0 9.4 5.6 9.4 5.6s-1 1.7-2.8 3.3"/>',
  key:
    '<circle cx="8" cy="15.2" r="3.8"/><path d="m10.8 12.4 8.3-8.3M17.2 4l2.8 2.8M14.6 6.6l2.8 2.8"/>',
  database:
    '<ellipse cx="12" cy="5.8" rx="7.5" ry="3"/><path d="M4.5 5.8v12.4c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3V5.8"/><path d="M4.5 12c0 1.7 3.4 3 7.5 3s7.5-1.3 7.5-3"/>',
  arrowRight: '<path d="M4 12h15M13.4 6.4 19 12l-5.6 5.6"/>',
  feather:
    '<path d="M20 4c-6.2 0-11 4.8-11 11v4h4c6.2 0 7-4.8 7-11V4Z"/><path d="M4 20 13 11"/>',
  clock:
    '<circle cx="12" cy="12" r="8.6"/><path d="M12 7.2V12l3.2 2"/>',
  book:
    '<path d="M4 5.4A2.4 2.4 0 0 1 6.4 3H20v18H6.4A2.4 2.4 0 0 1 4 18.6V5.4Z"/><path d="M4 18.6A2.4 2.4 0 0 1 6.4 16.2H20"/>',
  heart:
    '<path d="M12 20.2S3.8 15 3.8 9.2a4.4 4.4 0 0 1 8.2-2.3 4.4 4.4 0 0 1 8.2 2.3c0 5.8-8.2 11-8.2 11Z"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  quote:
    '<path d="M9.5 6.5c-3 1.2-4.5 3.4-4.5 6.4V18h5v-5H6.8c.2-1.8 1.1-3 2.7-3.6V6.5ZM18.5 6.5c-3 1.2-4.5 3.4-4.5 6.4V18h5v-5h-3.2c.2-1.8 1.1-3 2.7-3.6V6.5Z"/>',
  cloudSun:
    '<path d="M8.5 8.2a4 4 0 0 1 7.7 1.3"/><path d="M6.2 18.5h10.6a3.4 3.4 0 0 0 .3-6.8 5.2 5.2 0 0 0-9.9-1.2 4 4 0 0 0-1 8Z"/>',
  shield:
    '<path d="M12 3.2 19 6v6c0 4.6-3 7.6-7 8.8-4-1.2-7-4.2-7-8.8V6l7-2.8Z"/><path d="m8.8 12 2.2 2.2 4.2-4.4"/>',
  wind:
    '<path d="M3.5 8.5h11a2.8 2.8 0 1 0-2.8-2.8M3.5 12.5h15M3.5 16.5h9a2.8 2.8 0 1 1-2.8 2.8"/>',
};

export function icon(name, cls = "") {
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("fill", "none");
  svg.setAttribute("stroke", "currentColor");
  svg.setAttribute("stroke-width", "1.7");
  svg.setAttribute("stroke-linecap", "round");
  svg.setAttribute("stroke-linejoin", "round");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  if (cls) svg.setAttribute("class", cls);
  svg.innerHTML = ICONS[name] || ICONS.spark;
  return svg;
}

export function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value == null || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key === "style") {
      for (const [prop, val] of Object.entries(value)) {
        if (prop.startsWith("--")) node.style.setProperty(prop, val);
        else node.style[prop] = val;
      }
    }
    else if (key === "html") node.innerHTML = value;
    else if (key.startsWith("on") && typeof value === "function") {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else if (value === true) {
      node.setAttribute(key, "");
    } else {
      node.setAttribute(key, value);
    }
  }
  appendChildren(node, children);
  return node;
}

export function appendChildren(node, children) {
  for (const child of children.flat(Infinity)) {
    if (child == null || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
}

export function clear(node) {
  while (node.firstChild) node.removeChild(node.firstChild);
}

export function replace(node, ...children) {
  clear(node);
  appendChildren(node, children);
}

export function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function iconButton(name, label, onClick, extraClass = "") {
  return el(
    "button",
    {
      class: `btn btn--icon ${extraClass}`.trim(),
      type: "button",
      "aria-label": label,
      title: label,
      onclick: onClick,
    },
    icon(name)
  );
}

export function button({
  label,
  iconName,
  variant = "",
  size = "",
  onClick,
  disabled = false,
  title,
  type = "button",
}) {
  const variantClass = variant
    ? variant.startsWith("btn--")
      ? variant
      : `btn--${variant}`
    : "";
  const sizeClass = size ? (size.startsWith("btn--") ? size : `btn--${size}`) : "";
  const cls = ["btn", variantClass, sizeClass].filter(Boolean).join(" ");
  return el(
    "button",
    {
      class: cls,
      type,
      onclick: onClick,
      disabled: disabled || null,
      title: title || null,
    },
    iconName ? icon(iconName) : null,
    label || null
  );
}

/* --- toasts -------------------------------------------------------------- */

let toastRoot = null;

export function toast(message, kind = "success") {
  if (!toastRoot) {
    toastRoot = el("div", { class: "toasts", role: "status", "aria-live": "polite" });
    document.body.append(toastRoot);
  }
  const icons = { success: "check", danger: "alert", info: "info" };
  const node = el(
    "div",
    { class: `toast toast--${kind}` },
    icon(icons[kind] || "check"),
    el("span", { text: message })
  );
  toastRoot.append(node);
  setTimeout(() => {
    node.style.opacity = "0";
    node.style.transform = "translateY(6px)";
    node.style.transition = "opacity .25s ease, transform .25s ease";
    setTimeout(() => node.remove(), 260);
  }, 3600);
}

/* --- modal --------------------------------------------------------------- */

function trapFocus(container) {
  const handler = (event) => {
    if (event.key !== "Tab") return;
    const focusables = Array.from(
      container.querySelectorAll(
        'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
      )
    ).filter((node) => !node.disabled && node.offsetParent !== null);
    if (!focusables.length) return;
    const first = focusables[0];
    const last = focusables[focusables.length - 1];
    if (event.shiftKey && document.activeElement === first) {
      event.preventDefault();
      last.focus();
    } else if (!event.shiftKey && document.activeElement === last) {
      event.preventDefault();
      first.focus();
    }
  };
  container.addEventListener("keydown", handler);
  return () => container.removeEventListener("keydown", handler);
}

export function confirmDialog({
  title,
  body,
  confirm = "确定",
  cancel = "取消",
  danger = false,
  iconName = "alert",
} = {}) {
  return new Promise((resolve) => {
    const previous = document.activeElement;
    let settled = false;

    const finish = (value) => {
      if (settled) return;
      settled = true;
      document.removeEventListener("keydown", onKey);
      releaseTrap?.();
      overlay.remove();
      if (previous && typeof previous.focus === "function") previous.focus();
      resolve(value);
    };

    const onKey = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        finish(false);
      }
    };

    const overlay = el(
      "div",
      {
        class: "overlay",
        role: "presentation",
        onmousedown: (event) => {
          if (event.target === overlay) finish(false);
        },
      },
      el(
        "div",
        {
          class: "modal",
          role: "dialog",
          "aria-modal": "true",
          "aria-label": title || "确认",
        },
        el(
          "div",
          {
            class: `modal__icon ${danger ? "modal__icon--danger" : ""}`.trim(),
          },
          icon(iconName)
        ),
        el("h2", { class: "modal__title", text: title || "请确认" }),
        el("div", { class: "modal__body" }, body instanceof Node ? body : el("p", { text: body || "" })),
        el(
          "div",
          { class: "modal__actions" },
          button({ label: cancel, variant: "ghost", onClick: () => finish(false) }),
          button({
            label: confirm,
            variant: danger ? "danger-solid" : "primary",
            onClick: () => finish(true),
          })
        )
      )
    );

    document.body.append(overlay);
    const releaseTrap = trapFocus(overlay);
    document.addEventListener("keydown", onKey);
    const first = overlay.querySelector(".modal__actions .btn:last-child");
    first?.focus();
  });
}

/* --- drawer -------------------------------------------------------------- */

export function openDrawer({ title, content, footer, ariaLabel } = {}) {
  const previous = document.activeElement;
  const backdrop = el("div", { class: "drawer-backdrop" });
  const body = el("div", { class: "drawer__body" });
  appendChildren(body, [content]);

  const closeBtn = iconButton("close", "关闭", () => close());
  const drawer = el(
    "aside",
    {
      class: "drawer",
      role: "dialog",
      "aria-modal": "true",
      "aria-label": ariaLabel || title || "详情",
    },
    el(
      "div",
      { class: "drawer__head" },
      el("h2", { class: "drawer__title", text: title || "" }),
      closeBtn
    ),
    body,
    footer ? el("div", { class: "drawer__foot" }, footer) : null
  );

  const releaseTrap = trapFocus(drawer);

  let closed = false;
  function close() {
    if (closed) return;
    closed = true;
    document.removeEventListener("keydown", onKey);
    releaseTrap?.();
    backdrop.remove();
    drawer.remove();
    if (previous && typeof previous.focus === "function") previous.focus();
  }

  const onKey = (event) => {
    if (event.key === "Escape") {
      event.preventDefault();
      close();
    }
  };

  backdrop.addEventListener("click", close);
  document.addEventListener("keydown", onKey);
  document.body.append(backdrop, drawer);
  closeBtn.focus();
  return { close, body, drawer };
}

/* --- form pieces --------------------------------------------------------- */

export function createSwitch(checked, onChange, label) {
  const node = el("button", {
    class: "switch",
    type: "button",
    role: "switch",
    "aria-checked": checked ? "true" : "false",
    "aria-label": label || "开关",
  });
  node.addEventListener("click", () => {
    const next = node.getAttribute("aria-checked") !== "true";
    node.setAttribute("aria-checked", next ? "true" : "false");
    onChange?.(next);
  });
  node.setValue = (value) => {
    node.setAttribute("aria-checked", value ? "true" : "false");
  };
  return node;
}

export function segmented(options, value, onChange) {
  const root = el("div", { class: "seg", role: "tablist" });
  for (const option of options) {
    const active = option.value === value;
    const btn = el("button", {
      class: `seg__btn ${active ? "is-active" : ""}`.trim(),
      type: "button",
      role: "tab",
      "aria-selected": active ? "true" : "false",
      text: option.label,
      onclick: () => {
        if (btn.classList.contains("is-active")) return;
        for (const node of root.querySelectorAll(".seg__btn")) {
          node.classList.toggle("is-active", node === btn);
          node.setAttribute("aria-selected", node === btn ? "true" : "false");
        }
        onChange?.(option.value);
      },
    });
    root.append(btn);
  }
  return root;
}

export function tagEditor(values, { placeholder = "输入后回车", onChange } = {}) {
  let items = [...(values || [])];
  const root = el("div", { class: "tags" });
  const input = el("input", {
    class: "tags__input",
    type: "text",
    placeholder,
    "aria-label": placeholder,
  });

  const emit = () => onChange?.([...items]);

  const render = (focus = false) => {
    clear(root);
    for (const value of items) {
      const remove = el(
        "button",
        {
          class: "tag__remove",
          type: "button",
          "aria-label": `移除 ${value}`,
          onclick: () => {
            items = items.filter((v) => v !== value);
            render(true);
            emit();
          },
        },
        icon("close")
      );
      root.append(
        el(
          "span",
          { class: "tag", title: value },
          el("span", { class: "tag__text", text: value }),
          remove
        )
      );
    }
    root.append(input);
    if (focus) input.focus();
  };

  const add = (focusAfter = true) => {
    const raw = input.value.trim().replace(/[,，、]+$/, "");
    input.value = "";
    if (!raw) return;
    const parts = raw
      .split(/[,，、]+/)
      .map((item) => item.trim())
      .filter(Boolean);
    let changed = false;
    for (const part of parts) {
      if (!items.includes(part)) {
        items.push(part);
        changed = true;
      }
    }
    if (changed) {
      render(focusAfter);
      emit();
    }
  };

  input.addEventListener("keydown", (event) => {
    if (event.isComposing) return;
    if (event.key === "Enter" || event.key === "," || event.key === "，") {
      event.preventDefault();
      add(true);
    } else if (event.key === "Backspace" && !input.value && items.length) {
      items.pop();
      render(true);
      emit();
    }
  });
  input.addEventListener("blur", () => add(false));

  render();
  return {
    root,
    getValues: () => [...items],
    setValues(next) {
      items = [...next];
      render();
    },
  };
}

export function emptyState({ title, body, iconName = "leaf" } = {}) {
  return el(
    "div",
    { class: "empty" },
    el("div", { class: "empty__icon" }, icon(iconName)),
    el("div", { class: "empty__title", text: title || "这里很安静" }),
    body ? el("p", { class: "empty__body", text: body }) : null
  );
}

export function skeletonBlock(className = "sk sk--line") {
  return el("div", { class: className });
}

export function pageSkeleton(kind = "canvas") {
  const wrap = el("div", { class: "page-skeleton", "aria-busy": "true" });
  if (kind === "canvas") {
    wrap.append(
      el(
        "div",
        { style: { padding: "38px 0 24px", display: "grid", gap: "12px" } },
        skeletonBlock("sk sk--line"),
        skeletonBlock("sk sk--title"),
        skeletonBlock("sk sk--line")
      ),
      el(
        "div",
        { style: { display: "grid", gap: "18px" } },
        skeletonBlock("sk sk--block"),
        skeletonBlock("sk sk--block")
      )
    );
  } else {
    wrap.append(
      el(
        "div",
        { style: { padding: "38px 0 24px", display: "grid", gap: "12px" } },
        skeletonBlock("sk sk--title"),
        skeletonBlock("sk sk--line")
      ),
      el(
        "div",
        { style: { display: "grid", gap: "18px" } },
        skeletonBlock("sk sk--block"),
        skeletonBlock("sk sk--block")
      )
    );
  }
  return wrap;
}
