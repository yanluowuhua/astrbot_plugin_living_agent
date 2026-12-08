/* ==========================================================================
   API — GET/POST with a hard timeout, no PUT/DELETE
   ========================================================================== */

const DEFAULT_TIMEOUT = 30000;

export function createApi(bridge) {
  const call = async (method, path, payload, timeout = DEFAULT_TIMEOUT) => {
    const request =
      method === "GET"
        ? bridge.apiGet(path, payload)
        : bridge.apiPost(path, payload);

    let timer = null;
    const timeoutPromise = new Promise((_, reject) => {
      timer = setTimeout(
        () => reject(new Error("请求超时，请稍后再试。")),
        timeout
      );
    });

    try {
      const result = await Promise.race([request, timeoutPromise]);
      return result || {};
    } catch (error) {
      if (error && typeof error.message === "string" && error.message) {
        throw error;
      }
      throw new Error("请求失败，请检查插件后端是否已加载。");
    } finally {
      clearTimeout(timer);
    }
  };

  return {
    get: (path, params) => call("GET", path, params),
    post: (path, body) =>
      call(
        "POST",
        path,
        body,
        path === "actions/tick" || path === "actions/reflect"
          ? 15 * 60 * 1000
          : DEFAULT_TIMEOUT
      ),
  };
}
