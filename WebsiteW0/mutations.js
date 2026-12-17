// Display units: 12 means +12%, never 0.12 or 1.12. See mutations.md.
// A roll can round to n only if the upper bound exceeds n - 0.5.
// Integer arithmetic keeps zero-probability ties out (e.g. +2 Attack at 13).
function mutationRule(key, name, color, unit, min, initial, max, operation) {
  return {
    key, name, color, unit, min, initial, max, operation,
    values(level, typeName) {
      // Even Baby can roll attack and Photon can roll energy.
      if (!Number.isInteger(level) || level < 1 || level > 25) return [];
      const upper24 = initial * 24 + (max - initial) * (level - 1);
      const last = Math.floor((upper24 + 11) / 24);
      return Array.from({ length: last - min + 1 }, (_, i) => min + i);
    },
  };
}

const mutations = [
  mutationRule("attackPct", "Attack %", "#e83a36", "%", 5, 10, 20, "mul"),
  mutationRule("attack", "Flat Attack", "#e83a36", "", 1, 1, 2, "add"),
  mutationRule("convertPct", "Convert Amount %", "#feca41", "%", 10, 15, 30, "mul"),
  mutationRule("convert", "Flat Convert Amount", "#feca41", "", 20, 40, 80, "add"),
  mutationRule("gatherPct", "Gather Amount %", "#ceff80", "%", 10, 20, 30, "mul"),
  mutationRule("gather", "Flat Gather Amount", "#ceff80", "", 2, 6, 10, "add"),
  mutationRule("energy", "Energy", "#ac8c58", "%", 10, 30, 40, "mul"),
  mutationRule("instant", "Instant Conversion", "#f3fe1e", "%", 8, 14, 20, "add"),
  mutationRule("speed", "Movespeed", "#4fb8f0", "", 2, 4, 6, "add"),
  mutationRule("crit", "Critical Chance", "#47cf72", "%", 1, 1, 3, "add"),
  mutationRule("ability", "Bee Ability Rate", "#b8a5ed", "%", 1, 2, 5, "mul"),
];

// A stored bonus is a snapshot, not a request for a new roll.
function validImportedMutation(key, value) {
  if (key === "" || key === null) return value == null || value === 0;
  const rule = mutations.find((entry) => entry.key === key);
  return !!rule && Number.isInteger(value) && value >= rule.min && value <= rule.max;
}
