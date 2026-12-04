/* ==========================================================================
   Bridge — AstrBotPluginView discovery, theme sync, preview fallback
   ========================================================================== */

import { sleep } from "./ui.js";

const BRIDGE_TIMEOUT_MS = 3500;

export async function resolveBridge() {
  let bridge = window.AstrBotPluginView;
  let preview = false;

  if (!bridge) {
    await sleep(300);
    bridge = window.AstrBotPluginView;
  }

  if (!bridge) {
    await import("./preview/mock-bridge.js");
    bridge = window.AstrBotPluginView;
    preview = true;
  }

  if (!bridge || typeof bridge.ready !== "function") {
    throw new Error("AstrBot Bridge 没有注入，无法读取插件数据。");
  }

  const ctx = await Promise.race([
    bridge.ready(),
    new Promise((_, reject) =>
      setTimeout(
        () => reject(new Error("AstrBot Bridge 响应超时。")),
        BRIDGE_TIMEOUT_MS
      )
    ),
  ]);

  return { bridge, ctx: ctx || {}, preview };
}

export function applyHostTheme(ctx) {
  const dark = Boolean(ctx?.isDark);
  const theme = dark ? "dark" : "light";
  document.documentElement.dataset.theme = theme;
  document.documentElement.style.colorScheme = theme;

  const primary = ctx?.themeColors?.primary;
  if (typeof primary === "string" && /^#[0-9a-f]{3,8}$/i.test(primary)) {
    document.documentElement.style.setProperty("--accent", primary);
  }
  return theme;
}

export function watchHostTheme(bridge, onTheme) {
  if (typeof bridge.onContext !== "function") return () => {};
  const dispose = bridge.onContext((ctx) => {
    const theme = applyHostTheme(ctx || {});
    onTheme?.(theme, ctx);
  });
  return typeof dispose === "function" ? dispose : () => {};
}

export function supportsSSE(bridge) {
  return typeof bridge.subscribeSSE === "function";
}
