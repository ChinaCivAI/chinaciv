// The two font stacks, shared by CSS (--font-zh, --font-zh-serif in css/style.css) and every canvas font string.
// System Chinese fonts only: no font files, no requests. CSS is the source; the constants are the fallback when the
// stylesheet has not been read yet (or outside a browser).
const read = (name, fallback) => {
  try {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
  } catch {
    return fallback;
  }
};
export const SANS = read("--font-zh", '"PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif');
export const SERIF = read("--font-zh-serif", '"Songti SC", STSong, SimSun, "Noto Serif CJK SC", serif');
