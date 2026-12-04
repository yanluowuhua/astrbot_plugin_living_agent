/* ==========================================================================
   Formatting — dates in Chinese, durations, mood vocabularies
   ========================================================================== */

const MONTH_NAMES = [
  "一",
  "二",
  "三",
  "四",
  "五",
  "六",
  "七",
  "八",
  "九",
  "十",
  "十一",
  "十二",
];

const DAY_NAMES = [
  "一",
  "二",
  "三",
  "四",
  "五",
  "六",
  "七",
  "八",
  "九",
  "十",
  "十一",
  "十二",
  "十三",
  "十四",
  "十五",
  "十六",
  "十七",
  "十八",
  "十九",
  "二十",
  "二十一",
  "二十二",
  "二十三",
  "二十四",
  "二十五",
  "二十六",
  "二十七",
  "二十八",
  "二十九",
  "三十",
  "三十一",
];

const WEEKDAYS = ["星期日", "星期一", "星期二", "星期三", "星期四", "星期五", "星期六"];

export const MOODS = {
  "高唤醒愉悦": { key: "excited", color: "var(--mood-excited)", soft: "var(--gold-soft)" },
  "低唤醒平和": { key: "calm", color: "var(--mood-calm)", soft: "var(--sage-soft)" },
  "高唤醒烦躁": { key: "tense", color: "var(--mood-tense)", soft: "var(--rose-soft)" },
  "低唤醒低落": { key: "blue", color: "var(--mood-blue)", soft: "var(--lavender-soft)" },
};

export function moodMeta(label) {
  return MOODS[label] || MOODS["低唤醒平和"];
}

export function pad2(n) {
  return String(n).padStart(2, "0");
}

export function todayISO() {
  return toISO(new Date());
}

export function toISO(date) {
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`;
}

export function parseISO(iso) {
  const [y, m, d] = String(iso).split("-").map(Number);
  return new Date(y, (m || 1) - 1, d || 1);
}

export function addDays(date, days) {
  const next = new Date(date.getFullYear(), date.getMonth(), date.getDate());
  next.setDate(next.getDate() + days);
  return next;
}

export function chineseDate(date) {
  return `${MONTH_NAMES[date.getMonth()]}月${DAY_NAMES[date.getDate() - 1]}日`;
}

export function chineseMonth(date) {
  return `${MONTH_NAMES[date.getMonth()]}月`;
}

export function weekdayCN(date) {
  return WEEKDAYS[date.getDay()];
}

export function weekdayShort(date) {
  return ["日", "一", "二", "三", "四", "五", "六"][date.getDay()];
}

export function timeHM(ts) {
  const d = new Date(ts * 1000);
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}

export function dateMD(ts) {
  const d = new Date(ts * 1000);
  return `${pad2(d.getMonth() + 1)}-${pad2(d.getDate())}`;
}

export function clockNow() {
  const d = new Date();
  return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`;
}

export function relativeMinutes(targetTs, nowTs = Date.now() / 1000) {
  const diff = targetTs - nowTs;
  const minutes = Math.round(Math.abs(diff) / 60);
  if (minutes < 1) return "就在此刻";
  if (diff >= 0) {
    if (minutes < 60) return `${minutes} 分钟后`;
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return m ? `${h} 小时 ${m} 分钟后` : `${h} 小时后`;
  }
  if (minutes < 60) return `${minutes} 分钟前`;
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return m ? `${h} 小时 ${m} 分钟前` : `${h} 小时前`;
}

export function hoursText(seconds) {
  const hours = Math.max(0, seconds) / 3600;
  return `${hours.toFixed(1)} 小时`;
}

export function durationText(seconds) {
  const total = Math.max(0, Math.round(seconds / 60));
  if (total < 60) return `${total} 分钟`;
  const h = Math.floor(total / 60);
  const m = total % 60;
  return m ? `${h} 小时 ${m} 分` : `${h} 小时`;
}

export function pct(value) {
  return `${Math.round(Math.max(0, Math.min(1, value)) * 100)}%`;
}

export function numberText(value) {
  return new Intl.NumberFormat("zh-CN").format(value || 0);
}

export function signed(value, digits = 2) {
  const n = Number(value) || 0;
  return `${n >= 0 ? "+" : ""}${n.toFixed(digits)}`;
}

export function timeOfDay(hour) {
  if (hour >= 5 && hour < 8) return { key: "dawn", label: "清晨", icon: "sunrise" };
  if (hour >= 8 && hour < 11) return { key: "morning", label: "上午", icon: "sun" };
  if (hour >= 11 && hour < 14) return { key: "noon", label: "中午", icon: "sun" };
  if (hour >= 14 && hour < 17) return { key: "afternoon", label: "下午", icon: "sun" };
  if (hour >= 17 && hour < 19) return { key: "dusk", label: "傍晚", icon: "sunset" };
  return { key: "night", label: "夜晚", icon: "moon" };
}

export function groupLogs(logs) {
  const groups = [];
  const index = new Map();
  for (const entry of logs) {
    const hour = new Date(entry.ts * 1000).getHours();
    const slot = timeOfDay(hour);
    if (!index.has(slot.key)) {
      const group = { ...slot, entries: [] };
      index.set(slot.key, group);
      groups.push(group);
    }
    index.get(slot.key).entries.push(entry);
  }
  return groups;
}

export function clamp(value, low, high) {
  return Math.max(low, Math.min(high, Number(value) || 0));
}

export function deepClone(value) {
  return JSON.parse(JSON.stringify(value));
}

export function arraysEqual(a, b) {
  if (!Array.isArray(a) || !Array.isArray(b) || a.length !== b.length) return false;
  return a.every((item, i) => String(item) === String(b[i]));
}
