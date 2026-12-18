import type {Recipes, RecipeSpec} from "./craftPlan";
// Community-documented Blender table, 5 minutes per new unit. See docs/W3/Crafting.md.
const added: Record<string,Record<string,number>> = {
  "Tropical Drink":{Coconut:10,Enzymes:2,Oil:2},
  "Moon Charm":{"Royal Jelly":1,Pineapple:5,Gumdrops:5},
  Glitter:{"Moon Charm":25,"Magic Bean":1},
  "Star Jelly":{"Royal Jelly":100,Glitter:3},
  "Purple Potion":{Neonberry:3,"Red Extract":3,"Blue Extract":3,Glue:3},
  "Soft Wax":{Honeysuckle:5,Oil:1,Enzymes:1,"Royal Jelly":10},
  "Hard Wax":{"Soft Wax":3,Enzymes:3,Bitterberry:33,"Royal Jelly":33},
  "Swirled Wax":{"Hard Wax":3,"Soft Wax":9,"Purple Potion":6,"Royal Jelly":3333},
  "Caustic Wax":{"Hard Wax":5,Enzymes:5,Neonberry:25,"Royal Jelly":5252},
  "Field Dice":{"Soft Wax":1,Whirligig:1,"Red Extract":1,"Blue Extract":1},
  "Smooth Dice":{"Field Dice":3,"Soft Wax":3,Whirligig:3,Oil:3},
  "Loaded Dice":{"Smooth Dice":3,"Hard Wax":3,Oil:3,Glue:1},
  "Super Smoothie":{Neonberry:3,"Star Jelly":3,"Purple Potion":3,"Tropical Drink":6},
  Turpentine:{"Super Smoothie":10,"Caustic Wax":10,"Star Jelly":100,Honeysuckle:1000}
};
export const gear:Record<string,[string,Record<string,number>]> = {
  "Petal Belt":["Belts",{"Spirit Petal":1,"Star Jelly":25,Glitter:50,Glue:100,Honey:15000000000}],
  "Cobalt Guard":["Guards",{"Blue Extract":100,Stinger:100,Enzymes:50,Glitter:25,Honey:200000000}],
  "Gummyballer":["Tools",{"Glue":1500,Gumdrops:2000,"Caustic Wax":50,"Super Smoothie":50,Turpentine:5,"Satisfying Vial":3,Honey:10000000000000}],
  "Petal Wand":["Tools",{"Spirit Petal":1,"Star Jelly":10,Glitter:25,Enzymes:75,Honey:1500000000}],
  "Diamond Mask":["Masks",{"Blue Extract":250,Oil:150,Glitter:100,"Diamond Egg":5,"Comforting Vial":1,Honey:5000000000}],
  "Honeycomb Belt":["Belts",{Honey:75000000,Enzymes:50,Glue:50,Oil:25}],
  "Porcelain Port-O-Hive":["Bags",{Honey:250000000,Glitter:3,"Soft Wax":3,"Moon Charm":10}],
  "Plastic Planter":["Planters",{Honey:750000,"Magic Bean":3,"Soft Wax":1}]
};
export function blenderCatalog(base:Recipes):Recipes {
  if(base.size!==6)return base;
  const out=new Map<string,RecipeSpec>(base);
  for(const [k,v] of Object.entries(added))out.set(k,{output:1,minutes:5,ingredients:Object.entries(v)});
  for(const [k,[,v]] of Object.entries(gear))out.set(k,{output:1,minutes:0,ingredients:Object.entries(v)});
  return out;
}
