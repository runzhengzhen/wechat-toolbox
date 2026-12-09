const PROFILE_KEY = "catwhack.mini.profile.v1";
const api = typeof wx !== "undefined" ? wx : tt;

const DEFAULT_PROFILE = {
  fish: 0,
  maxLevel: 1,
  maxCombo: 0,
  skin: "cream",
  unlocked: { cream: true, gold: false, blue: false }
};

const SKINS = [
  { id: "cream", name: "奶油猫", price: 0, face: "🐱" },
  { id: "gold", name: "庆典猫", price: 120, face: "😸" },
  { id: "blue", name: "哭哭猫", price: 180, face: "😿" }
];

function readProfile() {
  try {
    const stored = api.getStorageSync(PROFILE_KEY);
    return {
      ...DEFAULT_PROFILE,
      ...(stored || {}),
      unlocked: { ...DEFAULT_PROFILE.unlocked, ...((stored && stored.unlocked) || {}) }
    };
  } catch (_) {
    return { ...DEFAULT_PROFILE, unlocked: { ...DEFAULT_PROFILE.unlocked } };
  }
}

function saveProfile(profile) {
  try {
    api.setStorageSync(PROFILE_KEY, profile);
  } catch (_) {}
}

Page({
  data: {
    profile: DEFAULT_PROFILE,
    skins: SKINS,
    currentSkin: SKINS[0]
  },

  onShow() {
    this.refreshProfile();
  },

  refreshProfile() {
    const profile = readProfile();
    const currentSkin = SKINS.find((skin) => skin.id === profile.skin) || SKINS[0];
    this.setData({ profile, currentSkin });
  },

  startGame() {
    api.navigateTo({ url: `/pages/game/game?level=${this.data.profile.maxLevel}` });
  },

  selectSkin(event) {
    const skinId = event.currentTarget.dataset.id;
    const skin = SKINS.find((item) => item.id === skinId);
    const profile = readProfile();
    if (!skin) return;

    if (!profile.unlocked[skin.id]) {
      if (profile.fish < skin.price) {
        api.showToast({ title: "鱼干还不够", icon: "none" });
        return;
      }
      profile.fish -= skin.price;
      profile.unlocked[skin.id] = true;
      api.showToast({ title: `${skin.name} 已解锁`, icon: "none" });
    }

    profile.skin = skin.id;
    saveProfile(profile);
    this.refreshProfile();
  }
});
