// Canonical client array is column-major, starting at bottom left.
const rarityFill = {
  Common:"#b47a3e", Rare:"#e5e5e5", Epic:"#ffdc20",
  Legendary:"#52f6de", Mythic:"#d5afff", Event:"#a3ed73"
};
function coordinates(cell,i) {
  const x = cell?.x ?? Math.floor(i/10)+1, y = cell?.y ?? i%10+1;
  return {x,y,key:`C${x},${y}`,left:86.5*(x-1),top:98*(10-y)+49*(x%2)};
}
function hiveRenderer(cells, selected=-1, action="") {
  return '<div class="comb">'+cells.map((cell,i)=>{
    if(!cell) return "";
    const {key,left,top}=coordinates(cell,i);
    const bee=bees[cell.type], entry=assetByKey.get("bee:"+bee+" Bee");
    const color={Red:"#ea4b47",Blue:"#5b9fed"}[entry.meta.color] || "#1b2a35";
    const mutation=mutations.find(m=>m.key===cell.mutation);
    const label=[key, bee+" Bee", "Lv. "+cell.level, cell.gift && "Gifted",
      mutation && mutation.name+" +"+cell.value+mutation.unit, cell.equip].filter(Boolean).join(" · ");
    const decal=localAsset(entry.key);
    const style=`left:${left/452*100}%;top:${top/1023*100}%;--fill:${rarityFill[entry.meta.rarity]};--number:${mutation?.color||"#fff"};--tint:${color}`;
    const face=!decal ? `<b>${bee.slice(0,3)}</b>` :
      ["Looker","Carpenter"].includes(bee) ? assetPicture(entry.key,90) :
        `<span class="outline" style="mask-image:url('${decal.path}')"></span>`;
    const gear=cell.equip ? '<span class="gear">'+assetPicture("beequip:"+cell.equip,25)+'</span>' : "";
    const tag=action?"button":"span";
    return `<${tag} data-cell="${key}" aria-label="${esc(label)}" title="${esc(label)}" class="cell ${cell.gift?"gift":""}" style="${style}"
      ${action?`type="button" aria-pressed="${selected===i}" onclick="${action}(${i})"`:""}>
      <span class="rim"><span class="plate">${face}</span></span><em>${cell.level}</em>${gear}</${tag}>`;
  }).join("")+"</div>";
}
function chooseCell(i) {
  beeSlot=i;
  render();
  const panel=$(".inspect");
  panel.tabIndex=-1;
  panel.focus({preventScroll:true});
  if(panel.getBoundingClientRect().bottom>innerHeight || panel.getBoundingClientRect().top<0)
    panel.scrollIntoView({block:"start"});
}
function editCell(change) {
  const prev=hive[beeSlot], next={...prev,...change};
  const trial=hive.map((cell,i)=>i===beeSlot?next:cell);
  const reroll=prev.mutation!==next.mutation || prev.value!==next.value;
  if(next.equip && (reroll || !compatibleGear(next,trial).some(g=>g.name===next.equip))) {
    modal("<h2>"+esc(next.equip)+"</h2>"+sub(reroll ?
      "Смена мутации снимает предмет. Применить изменение?|Changing a mutation unequips this item. Apply change?" :
      "Предмет больше не подходит. Снять его и применить изменение?|This item no longer fits. Unequip and apply the change?")+
      line(btn(t("Отмена|Cancel"),"dlg.close()"),'<button class="primary" id="unequip">'+t("Снять|Unequip")+'</button>',"wrap"));
    $("#unequip").onclick=()=>{hive[beeSlot]={...next,equip:""};dlg.close();render()};
    return;
  }
  hive[beeSlot]=next;
}
function changeMutation(index) {
  const rule=mutations[index-1], bee=hive[beeSlot];
  editCell({mutation:rule?.key||"",value:rule===undefined?0:
    rule.key===bee.mutation ? bee.value : rule.values(bee.level,bees[bee.type])[0]});
}
function cellFields(bee) {
  const rule=mutations.find(m=>m.key===bee.mutation);
  const values=rule?.values(bee.level,bees[bee.type])||[];
  const equipment=compatibleGear(bee,hive);
  const none=t("Нет|None");
  const existing=rule && !values.includes(bee.value);
  const dot=m=>`<i class="swatch" style="background:${m.color}"></i>`;
  return select(bees,bee.type,"editCell({type:+this.value})","Bee",bees.map((name,i)=>{
    const meta=assetByKey.get("bee:"+name+" Bee").meta;
    return {...meta,icon:beePicture(i,34),detail:meta.rarity+" · "+meta.color};
  })) + sub("Уровень|Level") +
    select(bond.map((_,i)=>String(i+1)),bee.level-1,"editCell({level:+this.value+1})","Level")+
    `<label class="gift-control"><input type="checkbox" ${bee.gift?"checked":""} onchange="editCell({gift:this.checked});render()"> Gifted</label>`+
    sub("Мутация|Mutation")+
    select([none,...mutations.map(m=>m.name)],mutations.indexOf(rule)+1,"changeMutation(+this.value)","Mutation",
      [{},...mutations.map(m=>({icon:dot(m),detail:"+"+m.min+m.unit+" … +"+m.values(bee.level,bees[bee.type]).at(-1)+m.unit}))])+
    (rule ? sub(existing?"Сохранено · +"+bee.value+rule.unit+"|Stored · +"+bee.value+rule.unit:"Величина|Value")+
      select(values.map(n=>"+"+n+rule.unit),values.indexOf(bee.value),
        "editCell({value:"+rule.min+" + +this.value})","Value") : "")+
    sub("Beequip · "+equipment.length)+
    select([none,...equipment.map(g=>g.name)],1+equipment.findIndex(g=>g.name===bee.equip),
      "editCell({equip:compatibleGear(hive[beeSlot],hive)[+this.value-1]?.name||''})","Beequip",
      [{},...equipment.map(g=>({icon:assetPicture("beequip:"+g.name,30),detail:g.requirements}))])+
    (!equipment.length?sub("Нет подходящих предметов. Проверьте уровень и лимиты.|No compatible items. Check level and limits."):"")+
    link("advisor","Hive Advisor →","primary");
}
