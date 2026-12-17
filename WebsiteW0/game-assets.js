const assetEntries = kartaAssetRegistry.entries;
const assetByKey = new Map(assetEntries.map(e => [e.key,e]));
const approvedAsset = key => {
  const x = kartaAssetPack[key];
  return x && x.rights === "approved" && x.visualStatus === "verified" &&
    /^game-assets\/[a-z0-9-]+-[a-f0-9]{12}\.webp$/.test(x.path) ? x : null;
};
function assetPicture(key, size=34, legacyId=null, face=false) {
  const e=assetByKey.get(key), a=approvedAsset(key), label=e?.name || key;
  if (a) {
    if (face && e?.beeVisual) {
      const v=e.beeVisual;
      if (/^#[0-9a-f]{6}$/i.test(v.body) && /^#[0-9a-f]{6}$/i.test(v.face))
        return '<span class="game-face" role="img" aria-label="'+esc(label)+'" style="--bee-body:'+v.body+';--bee-face:'+v.face+';--bee-mask:url('+a.path+')"><span></span></span>';
    }
    return '<img class="game-raster" src="'+a.path+'" width="'+size+'" height="'+size+'" alt="'+esc(label)+'" loading="lazy" decoding="async" onerror="this.replaceWith(Object.assign(document.createElement(\'span\'),{className:\'asset-missing\',textContent:\'—\'}))">';
  }
  if (legacyId && assets[legacyId]) return '<img class="legacy-game" title="'+esc(t("Временная миниатюра W0|W0 placeholder"))+'" src="'+assets[legacyId]+'" width="'+size+'" height="'+size+'" alt="'+esc(label)+'">';
  return '<span class="asset-missing" style="--asset-size:'+size+'px" title="'+esc(label+" · "+t("Нет проверенной текстуры|No verified texture"))+'">'+esc(label.split(" ").slice(0,2).map(s=>s[0]).join(""))+'</span>';
}
function beePicture(i,size=34,face=false) {return assetPicture("bee:"+bees[i]+" Bee",size,i<9?"b"+i:null,face);}
const itemAssetKeys = stockNames.map((x,i)=>i<3?"planter:"+x+" Planter":"item:"+x);
function itemPicture(i,size=34) {return assetPicture(itemAssetKeys[i],size,"i"+i)}
let assetQuery="",assetCategory="",assetStatus="all";
function assetMatches(e) {
  const q=assetQuery.trim().toLowerCase(),a=approvedAsset(e.key);
  return (!assetCategory || e.category===assetCategory) && (assetStatus==="all" || (assetStatus==="ready" ? !!a : assetStatus==="shared" ? !!e.sharedIdWith?.length : !a)) &&
    (!q || [e.key,e.name,e.assetId,...e.aliases].join(" ").toLowerCase().includes(q));
}
function assetDetails(key) {
  const e=assetByKey.get(key),a=approvedAsset(key);
  if(!e)return;
  modal("<h2>"+esc(e.name)+"</h2>"+'<div class="asset-preview"><div class="asset-light">'+assetPicture(key,112)+'</div><div class="asset-dark">'+assetPicture(key,112)+'</div></div>'+
    [ ["Asset ID",e.assetId],["Category",e.category],["Source",e.source],["Visual review",a?.visualStatus||e.visualStatus],["Rights",a?.rights||e.rights],["Resolution",a?a.width+" × "+a.height:"—"],["Transparency",a?String(a.alpha):"—"],["Shared ID",e.sharedIdWith?.join(", ")||"—"],["Aliases",e.aliases.join(", ")||"—"],["Approval evidence",a?.evidence||"—"] ].map(([k,v])=>line("<small>"+esc(k)+"</small>","<span>"+esc(v)+"</span>","spread row")).join("")+
    (e.sourceRefs||[]).map(r=>"<p>"+esc(r.source)+" · "+esc(r.rights||"")+"</p>").join(""));
}
function updateAssetResults() {
  const found=assetEntries.filter(assetMatches);
  $("#asset-count").textContent=found.length+" / "+assetEntries.length+" · "+t("проверено: |verified: ")+found.filter(e=>approvedAsset(e.key)).length;
  $("#asset-results").innerHTML=found.length?found.map(e=>'<button class="asset-tile" data-asset-key="'+esc(e.key)+'">'+assetPicture(e.key,48)+'<span><b>'+esc(e.name)+'</b><small>'+esc(e.category)+' · '+esc(e.assetId||"—")+'</small><small>'+t(approvedAsset(e.key)?"Проверено|Verified":"Ожидает проверки|Needs review")+'</small></span></button>').join(""):'<p>'+t("Нет результатов|No results")+'</p>';
}
function assetExplorer() {
  const opts=kartaAssetRegistry.categories.map(c=>'<option '+(c===assetCategory?"selected":"")+' value="'+esc(c)+'">'+esc(c)+' ('+assetEntries.filter(e=>e.category===c).length+')</option>').join("");
  return head("Asset Explorer",tag("W0.1 · metadata"))+sub("Каталог кандидатов. Только подтверждённые изображения используются как оригиналы.|Candidate catalog. Only approved, visually verified images count as originals.")+
    box('<div class="asset-filters"><label>'+t("Поиск|Search")+'<input id="asset-search" type="search" value="'+esc(assetQuery)+'" placeholder="Name / ID"></label><label>'+t("Категория|Category")+'<select id="asset-category"><option value="">'+t("Все|All")+'</option>'+opts+'</select></label><label>'+t("Статус|Status")+'<select id="asset-status">'+[["all","Все|All"],["ready","Проверено|Verified"],["missing","Нет проверенной текстуры|Needs review"],["shared","Общий Asset ID|Shared ID"]].map(([v,n])=>'<option value="'+v+'" '+(assetStatus===v?"selected":"")+'>'+t(n)+'</option>').join("")+'</select></label></div><p id="asset-count" aria-live="polite"></p><div id="asset-results" class="asset-grid"></div>');
}
function bindAssetExplorer() {
  if(!$("#asset-results"))return;
  $("#asset-search").oninput=e=>{assetQuery=e.target.value;updateAssetResults()};
  $("#asset-category").onchange=e=>{assetCategory=e.target.value;updateAssetResults()};
  $("#asset-status").onchange=e=>{assetStatus=e.target.value;updateAssetResults()};
  $("#asset-results").onclick=e=>{const b=e.target.closest("[data-asset-key]");if(b)assetDetails(b.dataset.assetKey)};
  updateAssetResults();
}
