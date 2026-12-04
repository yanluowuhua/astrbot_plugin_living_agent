/* ==========================================================================
   Actions — button-to-backend contract with confirmation & busy state
   ========================================================================== */

import { store } from "./store.js";
import { confirmDialog, toast } from "./ui.js";

let registry = {};

export async function loadActionRegistry() {
  try {
    const response = await fetch("./actions.json", { cache: "no-store" });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    registry = await response.json();
  } catch (error) {
    console.error("actions.json 读取失败", error);
    registry = {};
  }
  return registry;
}

export function getAction(key) {
  return registry[key] || null;
}

export function allActions() {
  return registry;
}

export async function runAction(
  key,
  payload = {},
  { quiet = false, skipConfirm = false } = {}
) {
  const meta = registry[key];
  if (!meta) {
    throw new Error(`未登记的操作：${key}`);
  }

  if (meta.confirm && !skipConfirm) {
    const ok = await confirmDialog({
      title: meta.title || "请确认",
      body: meta.confirm,
      confirm: meta.confirmLabel || "确定",
      danger: Boolean(meta.danger),
      iconName: meta.danger ? "alert" : "info",
    });
    if (!ok) return { cancelled: true };
  }

  const api = store.get("api");
  if (!api) throw new Error("Bridge 尚未就绪。");

  store.setBusy(key, true);
  try {
    const result = await api.post(meta.path, payload || {});
    if (!quiet && meta.success) toast(meta.success);
    window.dispatchEvent(
      new CustomEvent("rc:action", { detail: { key, payload, result } })
    );
    return result || {};
  } catch (error) {
    toast(error.message || "操作失败", "danger");
    throw error;
  } finally {
    store.setBusy(key, false);
  }
}

export function watchBusy(keys, render) {
  return store.watch("busy", () => {
    const any = keys.some((key) => store.isBusy(key));
    render(any);
  });
}
