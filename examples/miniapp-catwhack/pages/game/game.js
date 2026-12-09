const PROFILE_KEY = "catwhack.mini.profile.v1";
const api = typeof wx !== "undefined" ? wx : tt;

const LEVELS = [
  { name: "新手热身", holes: 4, duration: 45, goal: 12, min: 950, max: 1150, pool: ["normal"] },
  { name: "金色诱惑", holes: 6, duration: 50, goal: 18, min: 820, max: 1020, pool: ["normal", "gold"] },
  { name: "护甲来袭", holes: 6, duration: 55, goal: 22, min: 760, max: 940, pool: ["normal", "gold", "armor"] },
  { name: "真假难辨", holes: 9, duration: 60, goal: 28, min: 690, max: 860, pool: ["normal", "gold", "armor", "fakecat"] },
  { name: "鱼仓保卫战", holes: 9, duration: 60, goal: 30, min: 620, max: 780, pool: ["normal", "gold", "armor", "fakecat"] }
];

const MONSTERS = {
  normal: { icon: "🐹", tag: "普通", reward: 1, hp: 1 },
  gold: { icon: "✨", tag: "金色", reward: 3, hp: 1 },
  armor: { icon: "⛑️", tag: "护甲", reward: 2, hp: 2 },
  fakecat: { icon: "😾", tag: "陷阱", reward: 0, hp: 1 }
};

function readProfile() {
  const fallback = { fish: 0, maxLevel: 1, maxCombo: 0, skin: "cream", unlocked: { cream: true, gold: false, blue: false } };
  try {
    const value = api.getStorageSync(PROFILE_KEY) || {};
    return { ...fallback, ...value, unlocked: { ...fallback.unlocked, ...(value.unlocked || {}) } };
  } catch (_) {
    return fallback;
  }
}

function saveProfile(profile) {
  try { api.setStorageSync(PROFILE_KEY, profile); } catch (_) {}
}

function makeHoles(count) {
  return Array.from({ length: 9 }, (_, id) => ({
    id,
    shown: id < count,
    visible: false,
    type: "",
    label: "地洞",
    icon: "",
    tag: "",
    hp: 0,
    token: "",
    className: "hole"
  }));
}

Page({
  data: {
    level: 1, levelName: "新手热身", holeCount: 4, remaining: 45, goal: 12,
    defeated: 0, earned: 0, fish: 0, combo: 0, maxCombo: 0, lives: [1, 2, 3],
    progress: 0, holes: makeHoles(4), paused: false, result: null, skin: "cream"
  },

  onLoad(options) {
    this.profile = readProfile();
    const parsed = Number((options || {}).level || 1);
    const requested = Number.isFinite(parsed) ? Math.floor(parsed) : 1;
    this.startRound(Math.min(Math.max(requested, 1), Math.min(this.profile.maxLevel, LEVELS.length)));
  },

  onHide() {
    if (!this.data.result && !this.data.paused) this.setData({ paused: true });
  },

  onUnload() { this.stopTimers(); },

  startRound(level) {
    this.stopTimers();
    this.running = true;
    const config = LEVELS[level - 1];
    this.setData({
      level, levelName: config.name, holeCount: config.holes, remaining: config.duration,
      goal: config.goal, defeated: 0, earned: 0, combo: 0, maxCombo: 0, lives: [1, 2, 3],
      progress: 0, holes: makeHoles(config.holes), paused: false, result: null,
      fish: this.profile.fish, skin: this.profile.skin
    });
    this.countdownId = setInterval(() => this.tick(), 1000);
    this.scheduleSpawn(480);
  },

  stopTimers() {
    if (this.countdownId) clearInterval(this.countdownId);
    if (this.spawnId) clearTimeout(this.spawnId);
    (this.retreatIds || []).forEach((id) => clearTimeout(id));
    this.countdownId = null;
    this.spawnId = null;
    this.retreatIds = [];
  },

  tick() {
    if (!this.running || this.data.paused || this.data.result) return;
    const remaining = this.data.remaining - 1;
    if (remaining <= 0) {
      this.setData({ remaining: 0 });
      this.finish(false);
      return;
    }
    this.setData({ remaining });
  },

  scheduleSpawn(delay) {
    if (!this.running) return;
    this.spawnId = setTimeout(() => {
      this.spawn();
      const config = LEVELS[this.data.level - 1];
      this.scheduleSpawn(config.min + Math.floor(Math.random() * (config.max - config.min)));
    }, delay);
  },

  spawn() {
    if (!this.running || this.data.paused || this.data.result) return;
    const holes = this.data.holes.slice();
    const available = holes.filter((hole) => hole.shown && !hole.visible);
    if (!available.length) return;
    const target = available[Math.floor(Math.random() * available.length)];
    const config = LEVELS[this.data.level - 1];
    const type = config.pool[Math.floor(Math.random() * config.pool.length)];
    const monster = MONSTERS[type];
    const token = `${Date.now()}-${Math.random()}`;
    holes[target.id] = { ...target, visible: true, type, label: `${monster.tag}仓鼠`, icon: monster.icon, tag: monster.tag, hp: monster.hp, token, className: `hole is-visible is-${type}` };
    this.setData({ holes });
    const retreat = setTimeout(() => this.clearTarget(target.id, token), 1200 + Math.floor(Math.random() * 900));
    this.retreatIds.push(retreat);
  },

  clearTarget(index, token) {
    if (!this.running) return;
    const holes = this.data.holes.slice();
    const current = holes[index];
    if (!current || (token && current.token !== token)) return;
    holes[index] = { ...current, visible: false, type: "", label: "地洞", icon: "", tag: "", hp: 0, token: "", className: "hole" };
    this.setData({ holes });
  },

  hitTarget(event) {
    if (!this.running || this.data.paused || this.data.result) return;
    const index = Number(event.currentTarget.dataset.index);
    const target = this.data.holes[index];
    if (!target || !target.visible) return;

    if (target.type === "fakecat") {
      this.clearTarget(index, target.token);
      const lives = this.data.lives.slice(0, -1);
      this.setData({ lives, combo: 0 });
      api.vibrateShort({ type: "medium" });
      if (!lives.length) this.finish(false);
      return;
    }

    if (target.type === "armor" && target.hp > 1) {
      const holes = this.data.holes.slice();
      holes[index] = { ...target, hp: target.hp - 1, tag: "再点一下", label: "护甲仓鼠，还需一拳" };
      this.setData({ holes });
      api.vibrateShort({ type: "light" });
      return;
    }

    const monster = MONSTERS[target.type];
    this.clearTarget(index, target.token);
    const defeated = this.data.defeated + 1;
    const combo = this.data.combo + 1;
    const maxCombo = Math.max(this.data.maxCombo, combo);
    this.profile.fish += monster.reward;
    this.profile.maxCombo = Math.max(this.profile.maxCombo, maxCombo);
    saveProfile(this.profile);
    this.setData({ defeated, combo, maxCombo, fish: this.profile.fish, earned: this.data.earned + monster.reward, progress: Math.min(100, Math.round((defeated / this.data.goal) * 100)) });
    api.vibrateShort({ type: "light" });
    if (defeated >= this.data.goal) this.finish(true);
  },

  finish(success) {
    if (this.data.result) return;
    this.running = false;
    this.stopTimers();
    if (success) this.profile.maxLevel = Math.max(this.profile.maxLevel, Math.min(LEVELS.length, this.data.level + 1));
    saveProfile(this.profile);
    this.setData({ result: { success } });
  },

  togglePause() {
    if (this.data.result) return;
    this.setData({ paused: !this.data.paused });
  },

  restart() { this.startRound(this.data.level); },

  nextLevel() {
    this.startRound(this.data.level >= LEVELS.length ? 1 : this.data.level + 1);
  },

  backHome() { api.reLaunch({ url: "/pages/index/index" }); }
});
