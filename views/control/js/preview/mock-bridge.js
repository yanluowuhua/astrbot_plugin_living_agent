/* ==========================================================================
   Preview bridge — realistic mock data for the static visual prototype
   Loaded only when window.AstrBotPluginView is absent.
   ========================================================================== */

import { addDays, clamp, parseISO, toISO } from "../format.js";

const BASE = new Date();
const TODAY = toISO(BASE);
const NOW_DT = new Date(
  BASE.getFullYear(),
  BASE.getMonth(),
  BASE.getDate(),
  23,
  42,
  0
);
const NOW_TS = NOW_DT.getTime() / 1000;
const DAY = 86400;

const UMO_MAP = {
  "aiocqhttp:GroupMessage:721334455": "冬日放映厅",
  "aiocqhttp:FriendMessage:99887766": "阿岚",
  "aiocqhttp:GroupMessage:812345": "旧书店同好会",
};

const MOOD = {
  excited: "高唤醒愉悦",
  calm: "低唤醒平和",
  tense: "高唤醒烦躁",
  blue: "低唤醒低落",
};

const PALETTES = {
  calm: [
    { hex: "#8FA58C", name: "鼠尾草" },
    { hex: "#EFE0C8", name: "奶油" },
    { hex: "#8FA6B2", name: "雾蓝" },
    { hex: "#D9B36C", name: "晨光金" },
  ],
  excited: [
    { hex: "#D9B36C", name: "晨光金" },
    { hex: "#E8C9A8", name: "杏色" },
    { hex: "#C99A9A", name: "玫瑰" },
    { hex: "#EFE0C8", name: "奶油" },
  ],
  tense: [
    { hex: "#C99A9A", name: "玫瑰" },
    { hex: "#D2A48E", name: "陶粉" },
    { hex: "#B7AA9C", name: "暖灰" },
    { hex: "#EFE0C8", name: "奶油" },
  ],
  blue: [
    { hex: "#A79AB5", name: "薰衣草" },
    { hex: "#8FA6B2", name: "雾蓝" },
    { hex: "#CFC7C0", name: "米灰" },
    { hex: "#EFE0C8", name: "奶油" },
  ],
};

function dayStartTs(dateISO) {
  const d = parseISO(dateISO);
  d.setHours(0, 0, 0, 0);
  return d.getTime() / 1000;
}

function tsAt(dateISO, hour, minute = 0) {
  return dayStartTs(dateISO) + hour * 3600 + minute * 60;
}

function clamp01(value) {
  return Math.max(0, Math.min(1, value));
}

function gauss(x, center, width) {
  const t = (x - center) / width;
  return Math.exp(-t * t);
}

function quadLabel(valence, arousal) {
  if (valence >= 0) return arousal >= 0.5 ? MOOD.excited : MOOD.calm;
  return arousal >= 0.5 ? MOOD.tense : MOOD.blue;
}

function hashString(text) {
  let hash = 2166136261;
  for (let i = 0; i < text.length; i += 1) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

function seededRandom(seed) {
  let value = seed;
  return () => {
    value += 0x6d2b79f5;
    let t = value;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/* --- today's story ------------------------------------------------------- */

const TODAY_MEMORY = {
  summary:
    "早上是被雨声叫醒的，咖啡磨得很慢，像在给一天预热。下午绕远路去了旧书店，在角落翻到一本 1978 年的诗集，扉页有人用铅笔写「给未来的你」。回来时买了一袋糖炒栗子，烫手，但一路都没舍得放下。今天像一杯放凉了也还甜的茶。",
  created_at: tsAt(TODAY, 23, 6),
};

const TODAY_SELF = {
  traits: "说话更慢了一点，遇到喜欢的东西会先沉默两秒",
  habits: "傍晚会绕远路回家，顺手买一袋糖炒栗子",
  obsessions: "在找一本 1978 年的诗集；想把窗台的薄荷养到开花",
};

const TODAY_CHANGES = [
  {
    field: "habits",
    before: "睡前刷手机到很晚",
    after: "傍晚会绕远路回家，顺手买一袋糖炒栗子",
    source: "reflection",
    created_at: tsAt(TODAY, 23, 6),
  },
  {
    field: "obsessions",
    before: "",
    after: "在找一本 1978 年的诗集",
    source: "reflection",
    created_at: tsAt(TODAY, 23, 6),
  },
  {
    field: "traits",
    before: "遇到冷场会急着找话",
    after: "说话更慢了一点，遇到喜欢的东西会先沉默两秒",
    source: "reflection",
    created_at: tsAt(TODAY, 23, 6),
  },
];

const TODAY_LOGS_RAW = [
  {
    h: 7,
    m: 12,
    location: "卧室",
    action: "醒来，先听了会儿窗外的雨",
    thought: "暖气还没热，被窝以外都是远方",
    mood: MOOD.calm,
    tokens: 0,
  },
  {
    h: 7,
    m: 40,
    location: "厨房",
    action: "磨豆子，手冲了一杯咖啡",
    thought: "水流绕圈的时候，脑子终于安静下来",
    mood: MOOD.calm,
    tokens: 186,
  },
  {
    h: 9,
    m: 20,
    location: "书桌前",
    action: "翻一本讲苔藓的书",
    thought: "苔藓不着急，它把时间过成一层绒",
    mood: MOOD.calm,
    tokens: 204,
  },
  {
    h: 10,
    m: 35,
    location: "阳台",
    action: "给薄荷换了个更大的盆",
    thought: "根须缠成一团，像没说完的话",
    mood: MOOD.calm,
    tokens: 198,
  },
  {
    h: 12,
    m: 10,
    location: "厨房",
    action: "煮番茄鸡蛋面",
    thought: "番茄要炒到出沙，急不得",
    mood: MOOD.calm,
    tokens: 0,
  },
  {
    h: 12,
    m: 40,
    location: "群聊",
    action: "有人在群里问冬天适合喝什么",
    thought: "突然想接一句，肉桂和苹果应该很配",
    mood: MOOD.excited,
    tokens: 342,
    speak: "肉桂煮苹果，喝完像把毛衣穿进了胃里。",
    umo: "aiocqhttp:GroupMessage:721334455",
  },
  {
    h: 14,
    m: 10,
    location: "卧室",
    action: "午睡了一小会儿",
    thought: "梦见自己在找一把钥匙",
    mood: MOOD.calm,
    tokens: 0,
    sleeping: true,
  },
  {
    h: 15,
    m: 5,
    location: "街上",
    action: "去旧书店，绕了远路",
    thought: "风把围巾吹到脸上，栗子摊排了很长的队",
    mood: MOOD.calm,
    tokens: 176,
  },
  {
    h: 16,
    m: 40,
    location: "旧书店",
    action: "在角落翻到一本 1978 年的诗集",
    thought: "扉页有人用铅笔写：给未来的你",
    mood: MOOD.excited,
    tokens: 268,
  },
  {
    h: 17,
    m: 5,
    location: "私聊",
    action: "朋友发来一张海边的照片",
    thought: "她那边天还没黑，海是灰蓝色的",
    mood: MOOD.calm,
    tokens: 388,
    speak: "这个天色，适合把烦恼先寄存在明天。",
    umo: "aiocqhttp:FriendMessage:99887766",
  },
  {
    h: 18,
    m: 20,
    location: "街上",
    action: "买了一袋糖炒栗子，边走边剥",
    thought: "烫手，但舍不得放",
    mood: MOOD.excited,
    tokens: 0,
  },
  {
    h: 20,
    m: 15,
    location: "客厅",
    action: "窝在沙发上看旧电影",
    thought: "台词都记得，还是看到结尾",
    mood: MOOD.calm,
    tokens: 224,
  },
  {
    h: 21,
    m: 30,
    location: "群聊",
    action: "在群里聊冬天最想重看的电影",
    thought: "想说的那部，好像没人提过",
    mood: MOOD.excited,
    tokens: 462,
    speak: "《海街日记》吧。冬天看，像把冻僵的手放进热水里。",
    umo: "aiocqhttp:GroupMessage:721334455",
  },
  {
    h: 22,
    m: 40,
    location: "卧室",
    action: "关了大灯，只留床头一盏",
    thought: "今天过得像一杯放凉了也还甜的茶",
    mood: MOOD.calm,
    tokens: 236,
  },
  {
    h: 23,
    m: 6,
    location: "卧室",
    action: "睡前复盘",
    thought: TODAY_MEMORY.summary,
    mood: MOOD.calm,
    tokens: 640,
  },
];

const PAST_STORIES = [
  {
    summary:
      "下了一整天的雨，没怎么出门。把书架最上面一层擦干净，翻出几本很久没碰的旧书。晚上煮了一锅粥，听着雨声吃完。这样的一天也很好，像被世界轻轻按了暂停。",
    palette: "calm",
    logs: [
      {
        h: 8,
        m: 10,
        location: "卧室",
        action: "醒来时雨还在下",
        thought: "窗帘缝里透进来的光是灰蓝色的",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 9,
        m: 40,
        location: "书房",
        action: "把书架最上面一层擦干净",
        thought: "灰尘在光里飞，像很慢的雪",
        mood: MOOD.calm,
        tokens: 192,
      },
      {
        h: 11,
        m: 20,
        location: "客厅",
        action: "翻出几本很久没碰的旧书",
        thought: "有一本里夹着去年的电影票",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 13,
        m: 10,
        location: "厨房",
        action: "煮了一锅白粥",
        thought: "米在锅里翻滚，声音很治愈",
        mood: MOOD.calm,
        tokens: 174,
      },
      {
        h: 16,
        m: 30,
        location: "阳台",
        action: "看雨沿着玻璃往下爬",
        thought: "两条水痕赛跑，我居然看完了",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 20,
        m: 40,
        location: "客厅",
        action: "听雨，把没看完的书看完",
        thought: "今天什么也没做成，但一点也不慌",
        mood: MOOD.calm,
        tokens: 228,
      },
      {
        h: 22,
        m: 30,
        location: "卧室",
        action: "早早关了灯",
        thought: "雨声是最好的白噪音",
        mood: MOOD.calm,
        tokens: 0,
      },
    ],
  },
  {
    summary:
      "下午阿岚来家里喝茶，带了一小袋桂花。我们坐在窗边聊到天快黑，没聊什么正经事，却觉得被重新接上了电。她走以后，屋里还留着一点桂花和茶的味道。",
    palette: "excited",
    logs: [
      {
        h: 9,
        m: 5,
        location: "厨房",
        action: "烤了一盘不太圆的司康",
        thought: "形状丑一点没关系，黄油香是真的",
        mood: MOOD.excited,
        tokens: 214,
      },
      {
        h: 11,
        m: 30,
        location: "客厅",
        action: "擦桌子，换上干净的桌布",
        thought: "待客的心情从一块桌布开始",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 14,
        m: 20,
        location: "客厅",
        action: "阿岚来了，煮了一壶桂花乌龙",
        thought: "她进门时带进来一股冷空气",
        mood: MOOD.excited,
        tokens: 0,
      },
      {
        h: 15,
        m: 10,
        location: "客厅",
        action: "聊起各自最近在忙的事",
        thought: "原来大家都只是硬撑着",
        mood: MOOD.excited,
        tokens: 396,
        speak: "别急，我们又不是非得这个月就活明白。",
        umo: "aiocqhttp:FriendMessage:99887766",
      },
      {
        h: 17,
        m: 40,
        location: "阳台",
        action: "一起看楼下的银杏",
        thought: "她说今年的黄比去年晚",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 18,
        m: 50,
        location: "厨房",
        action: "下了两碗面",
        thought: "鸡蛋煎得有点焦，她说正好",
        mood: MOOD.excited,
        tokens: 188,
      },
      {
        h: 20,
        m: 10,
        location: "门口",
        action: "送她到电梯口",
        thought: "电梯门关上以后，屋子突然很静",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 21,
        m: 30,
        location: "卧室",
        action: "把桂花分装进小罐子",
        thought: "留一罐给冬天",
        mood: MOOD.calm,
        tokens: 0,
      },
    ],
  },
  {
    summary:
      "今天把房间彻底整理了一遍，扔掉两大袋不会再用的东西。傍晚去河边走了很久，风很冷，但脑子很清。回来时买了一杯热豆浆，觉得日子可以重新开始一小格。",
    palette: "blue",
    logs: [
      {
        h: 8,
        m: 20,
        location: "卧室",
        action: "把床单换成洗过的那套",
        thought: "晒过的棉花有太阳的味道",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 10,
        m: 0,
        location: "衣橱",
        action: "整理出两大袋不穿的衣服",
        thought: "有些舍不得，其实也不会再穿",
        mood: MOOD.blue,
        tokens: 206,
      },
      {
        h: 12,
        m: 20,
        location: "厨房",
        action: "随便煮了点面",
        thought: "收拾东西比想象中饿",
        mood: MOOD.blue,
        tokens: 0,
      },
      {
        h: 14,
        m: 30,
        location: "书桌",
        action: "把桌面清空又重新摆好",
        thought: "空出来的地方，让人想坐下来",
        mood: MOOD.calm,
        tokens: 184,
      },
      {
        h: 16,
        m: 50,
        location: "河边",
        action: "沿着河走了很久",
        thought: "风把脑子里的毛边吹平了",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 18,
        m: 30,
        location: "街上",
        action: "买了一杯热豆浆",
        thought: "捧在手里，像捧着一小团暖气",
        mood: MOOD.calm,
        tokens: 232,
      },
      {
        h: 21,
        m: 0,
        location: "客厅",
        action: "给绿萝换了水",
        thought: "根须白白的，长得很努力",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 22,
        m: 20,
        location: "卧室",
        action: "今天想早点睡",
        thought: "明天再想明天的事",
        mood: MOOD.blue,
        tokens: 0,
      },
    ],
  },
  {
    summary:
      "今天很安静，几乎没怎么说话。读了几页书，修好了那把总晃的椅子，下午在窗边睡了一会儿。没有发生什么值得记住的事，但身体记得阳光落在背上的温度。",
    palette: "calm",
    logs: [
      {
        h: 7,
        m: 50,
        location: "卧室",
        action: "醒来后在被窝里赖了很久",
        thought: "今天没有非做不可的事",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 9,
        m: 15,
        location: "书桌",
        action: "读了几页书，走神三次",
        thought: "字都认识，就是连不起来",
        mood: MOOD.calm,
        tokens: 178,
      },
      {
        h: 11,
        m: 0,
        location: "客厅",
        action: "修好了那把总晃的椅子",
        thought: "拧紧一颗螺丝，世界稳了一点",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 13,
        m: 40,
        location: "窗边",
        action: "晒着太阳睡了一会儿",
        thought: "醒来时脸上有窗格的影子",
        mood: MOOD.calm,
        tokens: 0,
        sleeping: true,
      },
      {
        h: 15,
        m: 20,
        location: "阳台",
        action: "给薄荷浇水",
        thought: "有一片叶子黄了，掐掉就好",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 17,
        m: 30,
        location: "街上",
        action: "去便利店买了牛奶",
        thought: "店员说欢迎光临，今天第一句话",
        mood: MOOD.blue,
        tokens: 0,
      },
      {
        h: 19,
        m: 0,
        location: "厨房",
        action: "热了昨天的汤",
        thought: "味道比昨天更好",
        mood: MOOD.calm,
        tokens: 0,
      },
      {
        h: 21,
        m: 40,
        location: "客厅",
        action: "看了一部没有字幕的老电影",
        thought: "听不懂也没关系",
        mood: MOOD.calm,
        tokens: 194,
      },
    ],
  },
];

const MILESTONES = [
  {
    content: "第一次在旧书店待到打烊，买到一本 1978 年的诗集",
    kind: "milestone",
    salience: 0.86,
    created_at: tsAt(TODAY, 18, 2),
  },
  {
    content: "把窗台的薄荷养出了新叶",
    kind: "milestone",
    salience: 0.64,
    created_at: tsAt(TODAY, 10, 42),
  },
];

/* --- mutable mock state -------------------------------------------------- */

const DEFAULT_CONFIG = {
  enabled: true,
  providers: {
    decision_provider_id: "qwen-turbo",
    chat_provider_id: "claude-sonnet-4",
    request_timeout_seconds: 60,
  },
  schedule: {
    tick_interval_seconds: 60,
    min_wake_interval_minutes: 10,
    max_wake_interval_minutes: 180,
    max_sleep_minutes: 720,
    mind_thread_ttl_hours: 48,
    life_log_retention_days: 90,
    mind_thread_retention_days: 30,
    state_snapshot_interval_minutes: 5,
    state_snapshot_retention_days: 30,
  },
  social: {
    blocked_umos: ["aiocqhttp:GroupMessage:812345"],
    group_cooldown_minutes: 90,
    daily_proactive_limit: 3,
    enable_bystander_listener: true,
    enable_passive_state_injection: true,
    sleep_suppress_replies: true,
    free_will_reply: true,
    allow_bystander_chime_in: true,
    multi_bubble_enabled: true,
    bubble_delay_seconds: 0.6,
    passive_life_anchor_minutes: 15,
  },
  external: {
    enabled: true,
    search_api_url: "",
    search_api_key: "",
    search_api_method: "auto",
    weather_enabled: true,
    weather_latitude: 30.27,
    weather_longitude: 120.15,
    weather_location_name: "杭州",
    interest_keywords: ["旧书店", "苔藓", "冬天", "电影"],
    rss_feeds: [],
    refresh_minutes: 30,
    max_sparks: 5,
    request_timeout_seconds: 10,
  },
  reflect: {
    enabled: true,
    hour: 23,
    max_logs: 400,
    max_life_memories: 40,
    enable_session_impressions: false,
    impression_max_chars: 120,
    enable_self_evolution: true,
  },
  attention_drift: {
    enabled: true,
    group_enabled: true,
    group_drift_level: "active",
    group_anchor_policy: "balanced",
    group_reaction_style: "natural",
    private_enabled: true,
    private_drift_level: "subtle",
    private_anchor_policy: "strict",
    private_reaction_style: "reserved",
  },
  session_absence: {
    enabled: true,
    min_interval_seconds: 3600.0,
    repeat_rounds: 3,
  },
  debug: {
    dry_run: true,
    log_heartbeat: false,
  },
};

let config = clone(DEFAULT_CONFIG);
let selfProfile = { ...TODAY_SELF };
let loopRunning = true;
let lastTickAt = NOW_TS - 32;
let todayMemory = { ...TODAY_MEMORY };
const deletedIds = new Set();

const PROVIDERS = [
  { id: "", label: "跟随 AstrBot 默认 Provider" },
  { id: "qwen-turbo", label: "qwen-turbo · 阿里云百炼" },
  { id: "deepseek-chat", label: "deepseek-chat · DeepSeek" },
  { id: "claude-sonnet-4", label: "claude-sonnet-4 · Anthropic" },
  { id: "gpt-4o-mini", label: "gpt-4o-mini · OpenAI" },
];

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function memoryOverride() {
  return todayMemory;
}

/* --- series -------------------------------------------------------------- */

function buildSeries(dateISO, { until = null } = {}) {
  const start = dayStartTs(dateISO);
  const horizon =
    dateISO === TODAY ? Math.min(until || NOW_TS, start + DAY - 60) : start + DAY - 60;
  const random = seededRandom(hashString(dateISO));
  const points = [];

  for (let minute = 0; minute <= 1440 - 15; minute += 15) {
    const ts = start + minute * 60;
    if (ts > horizon) break;
    const hour = minute / 60;
    const sleeping =
      hour < 7.2 || (hour >= 14.16 && hour < 14.58) || hour >= 23.72;

    let energy;
    let social;
    let boredom;
    let valence;
    let arousal;

    if (hour < 7.2) {
      const progress = hour / 7.2;
      energy = 0.32 + 0.56 * progress;
      social = 0.5 + 0.28 * progress;
      boredom = 0.46 - 0.3 * progress;
      valence = 0.04 + 0.04 * progress;
      arousal = 0.3 + 0.1 * progress;
    } else {
      const awake = hour - 7.2;
      energy = 0.9 - 0.0134 * awake + 0.012 * Math.sin(hour * 1.6);
      social =
        0.57 +
        0.07 * Math.sin((hour - 6) / 2.6) +
        0.1 * gauss(hour, 12.7, 0.55) +
        0.13 * gauss(hour, 21.5, 0.7);
      boredom =
        0.35 +
        0.09 * Math.sin(hour * 0.72 + 1.3) +
        0.05 * gauss(hour, 15.2, 1.4) -
        0.08 * gauss(hour, 16.7, 0.5);
      valence =
        0.11 +
        0.07 * Math.sin((hour - 8) / 3.1) +
        0.07 * gauss(hour, 16.7, 0.9) +
        0.05 * gauss(hour, 21.5, 0.6);
      arousal =
        0.42 +
        0.07 * Math.sin((hour - 7) / 2.4) +
        0.05 * gauss(hour, 21.5, 0.7);

      if (hour >= 14.16 && hour < 14.58) {
        energy += 0.035;
        social -= 0.03;
        arousal -= 0.12;
      }
      if (hour >= 23.72) {
        energy -= 0.035;
        arousal -= 0.1;
      }
      const noise = (random() - 0.5) * 0.012;
      energy += noise;
      social += noise;
      valence += noise;
    }

    points.push({
      ts,
      energy: clamp01(energy),
      social_battery: clamp01(social),
      boredom: clamp01(boredom),
      valence: clamp(valence, -1, 1),
      arousal: clamp01(arousal),
      is_sleeping: sleeping,
    });
  }

  if (dateISO === TODAY) {
    points.push({
      ts: horizon,
      energy: 0.68,
      social_battery: 0.58,
      boredom: 0.34,
      valence: 0.22,
      arousal: 0.46,
      is_sleeping: false,
    });
  }

  for (const point of points) {
    point.mood_label = quadLabel(point.valence, point.arousal);
  }
  return points;
}

/* --- canvas -------------------------------------------------------------- */

function logsFromRaw(dateISO, rawLogs) {
  return rawLogs.map((raw, index) => {
    const ts = tsAt(dateISO, raw.h, raw.m);
    return {
      id: hashString(`${dateISO}-${index}-${raw.action}`) % 900000 + 1000,
      ts,
      location: raw.location,
      action: raw.action,
      inner_thought: raw.thought || "",
      mood_label: raw.mood || MOOD.calm,
      want_to_talk: Boolean(raw.speak),
      spoken_text: raw.speak || "",
      target_umo: raw.umo || "",
      token_cost: raw.tokens || 0,
      date: dateISO,
    };
  });
}

function storyFor(dateISO) {
  const offset = Math.round((dayStartTs(TODAY) - dayStartTs(dateISO)) / DAY);
  if (offset < 0) return null;
  if (offset === 0) {
    return {
      summary: memoryOverride().summary,
      created_at: memoryOverride().created_at,
      palette: "calm",
      logs: TODAY_LOGS_RAW,
      remember: true,
      isToday: true,
    };
  }
  const story = PAST_STORIES[offset % PAST_STORIES.length];
  const remember = offset % 5 !== 3;
  return {
    summary: story.summary,
    created_at: tsAt(dateISO, 23, 8),
    palette: story.palette,
    logs: story.logs,
    remember,
    isToday: false,
  };
}

function buildCanvas(dateISO) {
  const story = storyFor(dateISO);
  if (!story) return null;

  const logs = logsFromRaw(dateISO, story.logs);
  const series = buildSeries(dateISO);
  const last = series[series.length - 1];

  const distribution = Object.values(MOOD).map((label) => ({
    label,
    count: logs.filter((entry) => entry.mood_label === label).length,
  }));
  const dominant = distribution.reduce(
    (best, item) => (item.count > best.count ? item : best),
    { label: MOOD.calm, count: 0 }
  );
  const paletteKey = Object.entries(MOOD).find(([, label]) => label === dominant.label)?.[0] || "calm";

  const isToday = dateISO === TODAY;
  const awakeHours = isToday
    ? (NOW_TS - tsAt(dateISO, 7, 12)) / 3600
    : (24 - 7.2 - 0.42) * 0.98;

  return {
    date: dateISO,
    is_today: isToday,
    now_ts: NOW_TS,
    weather: isToday ? "杭州 · 晴 12°C" : "杭州 · 多云 9°C",
    persona: { name: "小满", source: "AstrBot 原生人格" },
    memory: story.remember
      ? { summary: story.summary, created_at: story.created_at }
      : null,
    logs,
    stats: {
      moments: logs.length,
      proactive: logs.filter((entry) => entry.spoken_text).length,
      awake_hours: Math.round(awakeHours * 10) / 10,
      first_at: logs[0]?.ts || 0,
      last_at: logs[logs.length - 1]?.ts || 0,
      tokens: logs.reduce((sum, entry) => sum + entry.token_cost, 0),
    },
    mood: {
      label: dominant.label,
      key: paletteKey,
      palette: PALETTES[paletteKey],
      distribution,
    },
    state_series: series,
    sleep_spans: [
      { start: dayStartTs(dateISO), end: tsAt(dateISO, 7, 12) },
      ...(isToday
        ? [{ start: tsAt(dateISO, 14, 10), end: tsAt(dateISO, 14, 35) }]
        : []),
    ],
    evolution: {
      current: { ...selfProfile, updated_at: tsAt(TODAY, 23, 6) },
      changes: isToday ? TODAY_CHANGES : [],
    },
    milestones: isToday ? MILESTONES : [],
    prev_date: toISO(addDays(parseISO(dateISO), -1)),
    next_date:
      dateISO < TODAY ? toISO(addDays(parseISO(dateISO), 1)) : null,
    state: {
      energy: last.energy,
      social_battery: last.social_battery,
      boredom: last.boredom,
      valence: last.valence,
      arousal: last.arousal,
      mood_label: last.mood_label,
      is_sleeping: false,
      location: "卧室床头",
      current_action: "关了大灯，只留床头一盏",
      next_wake_at: isToday ? NOW_TS + 28 * 60 : 0,
    },
  };
}

function buildDates() {
  const dates = [];
  for (let i = 29; i >= 0; i -= 1) {
    const date = toISO(addDays(BASE, -i));
    const story = storyFor(date);
    if (!story) continue;
    dates.push({
      date,
      has_memory: story.remember,
      mood_label: PAST_STORIES[i % PAST_STORIES.length]?.palette === "excited"
        ? MOOD.excited
        : MOOD.calm,
    });
  }
  return dates;
}

/* --- life ---------------------------------------------------------------- */

function buildAllLogs() {
  const result = [];
  for (let offset = 0; offset < 30; offset += 1) {
    const date = toISO(addDays(BASE, -offset));
    const story = storyFor(date);
    if (!story) continue;
    logsFromRaw(date, story.logs).forEach((entry, index) => {
      const umoEntry = entry.target_umo
        ? entry.target_umo
        : Object.keys(UMO_MAP)[(offset + index) % Object.keys(UMO_MAP).length];
      result.push({
        ...entry,
        target_umo: entry.target_umo || "",
        umo_label: entry.target_umo ? UMO_MAP[entry.target_umo] : "",
        sort_umo: umoEntry,
      });
    });
  }
  return result
    .filter((entry) => !deletedIds.has(entry.id))
    .sort((a, b) => b.ts - a.ts);
}

function statsFor14Days() {
  const stats = [];
  for (let i = 13; i >= 0; i -= 1) {
    const date = toISO(addDays(BASE, -i));
    const story = storyFor(date);
    const logs = story ? logsFromRaw(date, story.logs) : [];
    stats.push({
      date,
      count: logs.length,
      proactive: logs.filter((entry) => entry.spoken_text).length,
      tokens: logs.reduce((sum, entry) => sum + entry.token_cost, 0),
    });
  }
  return stats;
}

function getLife(query = {}) {
  const all = buildAllLogs();
  const range = String(query.range || "7");
  const days = range === "today" ? 1 : clamp(Number(range) || 7, 1, 90);
  const cutoff = dayStartTs(toISO(addDays(BASE, -(days - 1))));
  const mood = String(query.mood || "");
  const umo = String(query.umo || "");
  const proactive = String(query.proactive || "") === "1";
  const keyword = String(query.keyword || "").trim().toLowerCase();

  const filtered = all.filter((entry) => {
    if (entry.ts < cutoff) return false;
    if (mood && entry.mood_label !== mood) return false;
    if (proactive && !entry.spoken_text) return false;
    if (umo && entry.target_umo !== umo) return false;
    if (keyword) {
      const haystack = `${entry.action} ${entry.inner_thought} ${entry.spoken_text}`.toLowerCase();
      if (!haystack.includes(keyword)) return false;
    }
    return true;
  });

  const pageSize = clamp(Number(query.page_size) || 12, 1, 50);
  const page = Math.max(1, Number(query.page) || 1);
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const safePage = Math.min(page, totalPages);

  return {
    logs: filtered.slice((safePage - 1) * pageSize, safePage * pageSize),
    total: filtered.length,
    page: safePage,
    page_size: pageSize,
    total_pages: totalPages,
    stats: statsFor14Days(),
    filters: {
      moods: [...new Set(all.map((entry) => entry.mood_label))],
      umos: Object.entries(UMO_MAP).map(([value, label]) => ({ value, label })),
    },
    meta: {
      total_tokens: filtered.reduce((sum, entry) => sum + entry.token_cost, 0),
    },
  };
}

/* --- overview ------------------------------------------------------------ */

function buildOverview() {
  const canvas = buildCanvas(TODAY);
  const last = canvas.state_series[canvas.state_series.length - 1];
  const nextPulse = loopRunning ? NOW_TS + 28 * 60 : 0;

  const alerts = [];
  if (config.debug.dry_run) {
    alerts.push({
      kind: "warn",
      text: "演练模式已开启：主动发言只会写入生活日志，不会真的发送到群聊。",
    });
  }
  if (!loopRunning) {
    alerts.push({
      kind: "danger",
      text: "后台意识循环已停止，AI 的生活演进暂时定格。",
    });
  }

  return {
    persona: { name: "小满", source: "AstrBot 原生人格" },
    now_ts: NOW_TS,
    state: {
      energy: last.energy,
      social_battery: last.social_battery,
      boredom: last.boredom,
      valence: last.valence,
      arousal: last.arousal,
      mood_label: last.mood_label,
      location: "卧室床头",
      current_action: "关了大灯，只留床头一盏",
      inner_thought: "今天过得像一杯放凉了也还甜的茶",
      is_sleeping: false,
      awake_since: tsAt(TODAY, 7, 12),
      next_wake_at: nextPulse,
      updated_at: NOW_TS,
    },
    loop: {
      running: loopRunning,
      busy: false,
      dry_run: config.debug.dry_run,
      next_pulse_at: nextPulse,
      last_tick_at: lastTickAt,
      tick_interval_seconds: config.schedule.tick_interval_seconds,
    },
    today: {
      moments: canvas.stats.moments,
      proactive: canvas.stats.proactive,
      tokens: canvas.stats.tokens,
      awake_hours: canvas.stats.awake_hours,
    },
    alerts,
    recent_logs: [...canvas.logs].reverse().slice(0, 5),
    trail: canvas.state_series.slice(-16).map((point) => ({
      valence: point.valence,
      arousal: point.arousal,
    })),
    world: {
      weather: "杭州 · 晴 12°C",
      sparks: ["旧书店的猫今天睡在诗集区", "冬至前最后一波银杏"],
    },
    providers: {
      decision: config.providers.decision_provider_id || "跟随默认",
      chat: config.providers.chat_provider_id || "跟随默认",
    },
  };
}

/* --- evolution history --------------------------------------------------- */

function buildEvolutionHistory() {
  const items = [];
  for (let i = 6; i >= 0; i -= 1) {
    const date = toISO(addDays(BASE, -i * 5));
    const factor = i / 6;
    items.push({
      id: i + 1,
      created_at: tsAt(date, 23, 6),
      traits: factor > 0.66 ? "遇到冷场会急着找话" : selfProfile.traits,
      habits: factor > 0.5 ? "睡前刷手机到很晚" : selfProfile.habits,
      obsessions: factor > 0.33 ? "" : selfProfile.obsessions,
      source: "reflection",
      date,
    });
  }
  return items;
}

/* --- routing ------------------------------------------------------------- */

function normalizeRoute(path) {
  let route = String(path || "").split("?")[0];
  route = route.replace(/^https?:\/\/[^/]+/, "");
  route = route.replace(/^\/+/, "");
  route = route.replace(/^api\/v1\/plugins\/extensions\/[^/]+\//, "");
  route = route.replace(/^astrbot_plugin_living_agent\//, "");
  return route.replace(/\/+$/, "");
}

function parseQuery(path, params) {
  const query = { ...(params || {}) };
  const raw = String(path || "");
  const index = raw.indexOf("?");
  if (index >= 0) {
    for (const [key, value] of new URLSearchParams(raw.slice(index + 1))) {
      if (!(key in query)) query[key] = value;
    }
  }
  return query;
}

function fail(message, status = 400) {
  const error = new Error(message);
  error.status = status;
  throw error;
}

function delay() {
  return new Promise((resolve) => setTimeout(resolve, 90 + Math.random() * 120));
}

function routeGet(path, params) {
  const route = normalizeRoute(path);
  const query = parseQuery(path, params);

  switch (route) {
    case "canvas": {
      const date = String(query.date || TODAY);
      const canvas = buildCanvas(date);
      if (!canvas) fail("这一天还没有生活记录。", 404);
      return canvas;
    }
    case "canvas/dates":
      return { dates: buildDates() };
    case "overview":
      return buildOverview();
    case "state-history": {
      const hours = clamp(Number(query.hours) || 24, 1, 24 * 30);
      const canvas = buildCanvas(TODAY);
      return {
        points: canvas.state_series.slice(-Math.max(2, Math.round((hours * 60) / 15))),
      };
    }
    case "evolution/history":
      return { items: buildEvolutionHistory(), current: { ...selfProfile } };
    case "logs":
      return getLife(query);
    case "logs/stats":
      return {
        stats: statsFor14Days(),
        total_tokens: buildAllLogs().reduce((sum, entry) => sum + entry.token_cost, 0),
        total_logs: buildAllLogs().length,
      };
    case "logs/prune-preview":
      return {
        days: clamp(Number(query.days) || 90, 1, 3650),
        count: 18,
        oldest_ts: dayStartTs(TODAY) - 120 * DAY,
      };
    case "config":
      return {
        config: clone(config),
        providers: PROVIDERS,
        meta: {
          version: "0.4.0-preview",
          db_path: "data/plugins/astrbot_plugin_living_agent/resident_consciousness.db",
          loop_running: loopRunning,
          dry_run: config.debug.dry_run,
          persona_source: "AstrBot 原生人格「小满」",
          snapshot_interval: config.schedule.state_snapshot_interval_minutes,
          snapshot_retention: config.schedule.state_snapshot_retention_days,
        },
      };
    case "health":
      return {
        ok: true,
        version: "0.4.0-preview",
        loop_running: loopRunning,
        dry_run: config.debug.dry_run,
        sse: false,
        snapshot_interval: config.schedule.state_snapshot_interval_minutes,
      };
    case "export":
      return {
        format: String(query.format || "json"),
        content: JSON.stringify(buildAllLogs().slice(0, 200), null, 2),
        filename: `resident-life-${TODAY}.json`,
      };
    case "events":
      return { mode: "poll", interval_seconds: 5 };
    default:
      fail(`未知的只读接口：${route}`, 404);
  }
}

function mergeConfig(patch) {
  for (const [group, value] of Object.entries(patch || {})) {
    if (value && typeof value === "object" && !Array.isArray(value)) {
      config[group] = { ...(config[group] || {}), ...value };
    } else {
      config[group] = value;
    }
  }
}

function routePost(path, body) {
  const route = normalizeRoute(path);
  const payload = body || {};

  switch (route) {
    case "actions/tick":
      lastTickAt = NOW_TS;
      return { ok: true, woke: true, tokens: 268 };
    case "actions/reflect":
      if (!todayMemory) fail("今天还没有可整理的生活日志。", 409);
      return { ok: true, summary: todayMemory.summary };
    case "actions/loop/start":
      if (!config.enabled) {
        fail("插件总开关未启用，请先在设置中启用。", 409);
      }
      loopRunning = true;
      return { ok: true, running: true };
    case "actions/loop/stop":
      loopRunning = false;
      return { ok: true, running: false };
    case "logs/delete": {
      const id = Number(payload.id);
      if (!id) fail("缺少要删除的记录 ID。", 400);
      if (!buildAllLogs().some((entry) => entry.id === id)) {
        fail("这条生活记录不存在，或已经被删除。", 404);
      }
      deletedIds.add(id);
      return { ok: true, deleted: 1 };
    }
    case "logs/prune":
      return { ok: true, deleted: 18, days: clamp(Number(payload.days) || 90, 1, 3650) };
    case "config/save": {
      if (!payload.config || typeof payload.config !== "object") {
        fail("配置内容格式不正确。", 400);
      }
      if (payload.config.schedule) {
        const interval = Number(payload.config.schedule.state_snapshot_interval_minutes);
        if (interval != null && (interval < 0 || interval > 1440)) {
          fail("状态采样间隔必须在 0–1440 分钟之间。", 400);
        }
      }
      const wasEnabled = config.enabled;
      mergeConfig(payload.config);
      if (config.enabled !== wasEnabled) loopRunning = Boolean(config.enabled);
      return { ok: true, config: clone(config) };
    }
    case "config/reset": {
      const group = String(payload.group || "");
      if (!group || !(group in DEFAULT_CONFIG)) fail("未知的配置分组。", 400);
      config[group] = clone(DEFAULT_CONFIG[group]);
      if (group === "enabled") config.enabled = DEFAULT_CONFIG.enabled;
      return { ok: true, config: clone(config) };
    }
    case "memories/self/reset":
      selfProfile = { traits: "", habits: "", obsessions: "" };
      return { ok: true };
    default:
      fail(`未知的写入接口：${route}`, 404);
  }
}

/* --- bridge -------------------------------------------------------------- */

const bridge = {
  async ready() {
    return {
      isDark: false,
      themeColors: { primary: "#B9827E" },
      pluginName: "astrbot_plugin_living_agent",
      preview: true,
    };
  },

  async apiGet(path, params) {
    await delay();
    return routeGet(path, params);
  },

  async apiPost(path, body) {
    await delay();
    return routePost(path, body);
  },

  onContext() {
    return () => {};
  },

  subscribeSSE() {
    return () => {};
  },
};

window.AstrBotPluginView = bridge;
window.__RC_PREVIEW__ = true;
