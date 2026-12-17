// Reviewed individually. Only explicitly listed rules can be offered (gear.md).
const gearRules = [
  { name: "Autumn Sunhat", level: 16, limit: 1, types: "Hasty Bumble Looker Exhausted Diamond Puppy" },
  { name: "Bandage", level: 3, limit: 3, anyBee: true },
  { name: "Bang Snap", level: 10, limit: 1, rarity: "Common Rare Epic" },
  { name: "Bead Lizard", level: 9, limit: 1, rarity: "Common Rare" },
  { name: "Beesmas Top", level: 4, limit: 3, rarity: "Common Rare" },
  { name: "Beesmas Tree Hat", level: 10, limit: 3, mutation: "Any" },
  { name: "Beret", level: 11, limit: 2, color: "Blue" },
  { name: "Bottle Cap", level: 4, limit: 2, rarity: "Common Rare" },
  { name: "Bubble Light", level: 8, limit: 3, mutation: "Energy" },
  { name: "Camo Bandana", level: 8, limit: 3, ability: "Bomb" },
  { name: "Camphor Lip Balm", level: 12, limit: 1, types: "Cool Stubborn Commander Bubble Crimson" },
  { name: "Candy Ring", level: 14, limit: 1, types: "Stubborn Bumble Honey Diamond Festive Gummy" },
  { name: "Charm Bracelet", level: 12, limit: 1, rarity: "Legendary" },
  { name: "Demon Talisman", level: 13, limit: 1, color: "Red", types: "Demon", mutation: "Any" },
  { name: "Electric Candle", level: 6, limit: 3, color: "Red" },
  { name: "Elf Cap", level: 3, limit: 2, anyBee: true },
  { name: "Festive Wreath", level: 10, limit: 1, color: "Red", types: "Festive" },
  { name: "Icicles", level: 10, limit: 2, color: "Blue", ability: "Blue Bomb" },
  { name: "Kazoo", level: 9, limit: 1, types: "Brave Bumble Bubble Riley Shocked Buoyant" },
  { name: "Lei", level: 14, limit: 1, types: "Basic Looker Stubborn Hasty Exhausted" },
  { name: "Lump Of Coal", level: 13, limit: 3, anyBee: true },
  { name: "Paper Angel", level: 8, limit: 2, types: "Bomber Rascal Shy Photon" },
  { name: "Paperclip", level: 7, limit: 2, rarity: "Rare Epic" },
  { name: "Peppermint Antennas", level: 7, limit: 3, anyBee: true },
  { name: "Pinecone", level: 9, limit: 2, types: "Bumble Stubborn Bucko Frosty Carpenter Bear" },
  { name: "Pink Eraser", level: 12, limit: 1, mutation: "Convert Amount" },
  { name: "Pink Shades", level: 10, limit: 1, types: "Basic Rad Bomber Demo Honey Shy", gifted: true },
  { name: "Poinsettia", level: 6, limit: 2, ability: "Boost" },
  { name: "Reindeer Antlers", level: 8, limit: 1, types: "Puppy" },
  { name: "Rose Headband", level: 13, limit: 1, types: "Basic Rascal Riley Diamond Windy Vicious" },
  { name: "Single Mitten", level: 6, limit: 3, rarity: "Rare Epic Legendary" },
  { name: "Smiley Sticker", level: 7, limit: 2, gifted: true },
  { name: "Snow Tiara", level: 12, limit: 1, types: "Cool Stubborn Shocked Frosty Diamond Windy", gifted: true },
  { name: "Snowglobe", level: 7, limit: 2, types: "Basic Bumble Cool Bucko Frosty Windy" },
  { name: "Sweatband", level: 5, limit: 3, anyBee: true },
  { name: "Thimble", level: 3, limit: 3, anyBee: true },
  { name: "Thumbtack", level: 6, limit: 2, color: "Red" },
  { name: "Toy Drum", level: 7, limit: 2, types: "Brave Demo Bucko Riley" },
  { name: "Toy Horn", level: 9, limit: 2, types: "Brave Rage Lion Cobalt Crimson" },
  { name: "Warm Scarf", level: 5, limit: 3, types: "Basic Rad Exhausted Frosty Shy" },
  { name: "Whistle", level: 8, limit: 1, types: "Brave Commander Rascal Demo Cool Rage" },
];

const blueBombBees = ["Bumble", "Bubble", "Buoyant", "Frosty", "Ninja", "Vicious"];
const gearAbilities = {
  "Blue Bomb": blueBombBees,
  Bomb: [
    ...blueBombBees, "Rascal", "Demon", "Shy", "Fire", "Festive",
    "Bomber", "Commander", "Exhausted", "Demo", "Lion", "Fuzzy",
  ],
  Boost: ["Rad", "Riley", "Shy", "Frosty", "Cool", "Bucko", "Diamond", "Tadpole", "Windy"],
};

function gearFits(rule, cell, bee, meta) {
  if (!Number.isInteger(cell.level) || cell.level < rule.level) return false;
  if (rule.anyBee) return true;
  if (rule.types && !rule.types.split(" ").includes(bee)) return false;
  if (rule.rarity && !rule.rarity.split(" ").includes(meta.rarity)) return false;
  if (rule.color && rule.color !== meta.color) return false;
  if (rule.gifted && !cell.gift) return false;
  if (rule.ability && !gearAbilities[rule.ability]?.includes(bee)) return false;
  switch (rule.mutation) {
    case "Any": return mutations.some(m => m.key === cell.mutation);
    case "Energy": return cell.mutation === "energy";
    case "Convert Amount": return ["convert", "convertPct"].includes(cell.mutation);
    case undefined: return !!(rule.types || rule.rarity || rule.color || rule.gifted || rule.ability);
    default: return false;
  }
}

function gearRequirements(rule) {
  return [
    "Lv. " + rule.level + "+", rule.types?.replaceAll(" ", ", "),
    rule.rarity?.replaceAll(" ", " / "), rule.color, rule.gifted && "Gifted",
    rule.ability, rule.mutation && rule.mutation + " mutation", "Max " + rule.limit,
  ].filter(Boolean).join(" · ");
}

// Exclude the current slot, both for replacements and reselecting a capped item.
function compatibleGear(cell, hive, capacity = 15) {
  const bee = bees[cell.type];
  const meta = assetByKey.get("bee:" + bee + " Bee")?.meta;
  const others = hive.filter(other => other !== cell && other.equip);
  if (!meta || others.length >= Math.min(15, capacity)) return [];
  return gearRules.filter(rule =>
    gearFits(rule, cell, bee, meta) &&
    others.filter(other => other.equip === rule.name).length < rule.limit
  ).map(rule => ({
    name: rule.name,
    requirements: gearRequirements(rule),
  }));
}
