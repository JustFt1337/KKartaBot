// One modal surface outside clipping containers. Native dialog provides inertness and Escape.
const choices = [];
function select(labels, current, action, name = "Options", info = []) {
  const id = choices.push({labels, current, name, info}) - 1;
  const item = info[current] || {};
  return `<button type="button" class="select" aria-label="${esc(name)}" aria-haspopup="dialog" aria-expanded="false" data-select="${id}" onclick="openChoices(this)" onchange="${action};render()">${item.icon || ""}<span>${esc(t(labels[current] || "—"))}</span>${icon("next")}</button>`;
}

function openChoices(trigger) {
  const {labels, current, name, info} = choices[trigger.dataset.select];
  const searchable = labels.length > 8 || name === "Beequip";
  const filters = name === "Bee" ? ["rarity", "color"] : [];
  const group = key => `<div class="filters" role="group" aria-label="${key}">${[...new Set(info.map(x=>x[key]))].map(x =>
    `<button type="button" data-filter="${key}" aria-pressed="false">${esc(x)}</button>`).join("")}</div>`;
  modal(`<h2 id="choice-title">${esc(t(name))}</h2><div class="choice-body">
    ${searchable ? `<input role="combobox" aria-controls="options" aria-expanded="true" aria-autocomplete="list" aria-label="${t("Поиск|Search")}" placeholder="${t("Поиск|Search")}" type="search">` : ""}
    ${filters.map(group).join("")}
    <div role="listbox" id="options" aria-labelledby="choice-title"></div></div>`);
  if(matchMedia("(min-width: 760px) and (min-height: 580px)").matches) {
    const rect=trigger.getBoundingClientRect();
    const below=innerHeight-rect.bottom-20, above=rect.top-20;
    const space=Math.max(below,above);
    if(space>340 && name!=="Bee") {
      const w=Math.min(innerWidth-32,Math.max(rect.width,340));
      Object.assign(dlg.style,{margin:"0",width:w+"px",left:Math.max(16,Math.min(rect.left,innerWidth-w-16))+"px",
        top:below>=above?rect.bottom+5+"px":"auto",bottom:above>below?innerHeight-rect.top+5+"px":"auto"});
      $(".choice-body").style.maxHeight=space-90+"px";
    }
  }
  trigger.setAttribute("aria-expanded","true");
  dlg.addEventListener("close",()=>trigger.setAttribute("aria-expanded","false"),{once:true});
  const search = dlg.querySelector("input"), list = $("#options");
  let active;
  function highlight(option, focus) {
    active?.classList.remove("cursor");
    active = option;
    if (!active) return search?.removeAttribute("aria-activedescendant");
    active.classList.add("cursor");
    search?.setAttribute("aria-activedescendant",active.id);
    active.scrollIntoView({block:"nearest"});
    if (focus) active.focus();
  }
  function update(initial=false) {
    const q = search?.value.trim().toLowerCase() || "";
    const selected = [...dlg.querySelectorAll("[data-filter][aria-pressed=true]")];
    list.innerHTML = labels.map((x,i)=>{
      const row = info[i] || {};
      if (!t(x).toLowerCase().includes(q) || !filters.every(key=>{
        const set = selected.filter(b=>b.dataset.filter===key);
        return !set.length || set.some(b=>b.textContent===row[key]);
      })) return "";
      return `<button type="button" role="option" id="opt-${i}" value="${i}" tabindex="-1" aria-selected="${i===current}">${row.icon||""}<span>${esc(t(x))}${row.detail ? "<small>"+esc(row.detail)+"</small>" : ""}</span></button>`;
    }).join("") || sub("Нет вариантов|No matches");
    highlight((initial && list.querySelector('[aria-selected=true]')) || list.querySelector("button"), !search);
  }
  list.onclick = e=>{
    const option = e.target.closest("button");
    if (!option) return;
    dlg.close();
    trigger.value = option.value;
    trigger.dispatchEvent(new Event("change"));
    if (!dlg.open) document.querySelector(`[data-select="${trigger.dataset.select}"]`)?.focus({preventScroll:true});
  };
  if(search) {
    search.oninput=()=>update();
    if(matchMedia("(pointer:fine)").matches || trigger.matches(":focus-visible")) search.focus();
    else dlg.querySelector(".close").focus();
  }
  dlg.querySelectorAll("[data-filter]").forEach(b=>b.onclick=()=>{
    b.setAttribute("aria-pressed",b.getAttribute("aria-pressed")!=="true");
    update();
  });
  $(".choice-body").onkeydown=e=>{
    if (e.target.dataset.filter) return;
    const items=[...list.querySelectorAll("button")], pos=items.indexOf(active);
    if (!items.length) return;
    if(e.key==="Enter" && active) {e.preventDefault(); active.click(); return;}
    let next = {ArrowDown:pos+1,ArrowUp:pos-1,Home:0,End:items.length-1}[e.key];
    if(next===undefined || (search && ["Home","End"].includes(e.key))) return;
    e.preventDefault();
    highlight(items[Math.max(0,Math.min(next,items.length-1))], !search);
  };
  update(true);
}
document.addEventListener("keydown", e=>{
  if(e.target.matches(".select") && ["ArrowUp","ArrowDown"].includes(e.key)){
    e.preventDefault(); e.target.click();
  }
});
dlg.addEventListener("pointerdown",e=>{
  const r=dlg.getBoundingClientRect();
  if(e.target===dlg && (e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom)) dlg.close();
});

// A single, non-interactive tooltip in the top layer. The cell's accessible
// name contains the same details for touch readers and keyboard navigation.
const hint = document.createElement("div");
hint.popover = "manual";
hint.setAttribute("role","tooltip");
document.body.append(hint);
function hideHint() {hint.hidePopover?.()}
function showHint(e) {
  const cell=e.target.closest("[data-hint]");
  if (!cell || (e.type==="focusin" && !cell.matches(":focus-visible")) || e.pointerType==="touch" || dlg.open || !hint.showPopover) return;
  hint.textContent=cell.dataset.hint;
  hint.showPopover();
  const r=cell.getBoundingClientRect();
  hint.style.left=Math.max(8,Math.min(innerWidth-hint.offsetWidth-8,r.left+(r.width-hint.offsetWidth)/2))+"px";
  hint.style.top=(r.top>hint.offsetHeight+12?r.top-hint.offsetHeight-6:r.bottom+6)+"px";
}
document.addEventListener("pointerover",showHint);
document.addEventListener("focusin",showHint);
for(const event of ["pointerout","focusout","pointerdown","scroll"])
  document.addEventListener(event,hideHint,true);
document.addEventListener("keydown",e=>{if(e.key==="Escape")hideHint()});
