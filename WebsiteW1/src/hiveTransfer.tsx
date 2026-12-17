import { useRef, useState } from "react";
import { bees, coordinates } from "../generated/rules";
import { t } from "./ui";
import { sameHive, type HiveCell } from "./hiveDraft";
import { compareManualDrafts } from "./hiveCompare";
import { decodeManualHive,encodeManualHive,hiveFileLimit } from "./hiveCodec";
type Preview={base:HiveCell[];incoming:HiveCell[]};
function problem(reason:string){
  const messages:Record<string,[string,string]>={
    size:["Файл больше 32 КиБ.","File exceeds 32 KiB."],json:["Некорректный JSON.","Invalid JSON."],
    schema:["Неизвестный формат или лишние поля.","Unsupported schema or extra fields."],
    catalog:["Другой порядок или состав каталога пчёл.","Bee catalog or its order does not match."],
    slots:["Нужны все 50 ячеек; неполный улей не заменяет черновик.","All 50 slots are required; partial hives do not replace a draft."],
    cell:["Проверьте типы и диапазоны полей ячейки.","Check the cell fields, types and bounds."],
    mutation:["Мутация или её сохранённое значение не поддерживается.","Unsupported mutation or stored value."],
    gear:["Beequip несовместим или превышен лимит экипировки.","Incompatible beequip or an equipment limit was exceeded."],
    form:["Повторяющиеся ключи или нестандартная запись примитивов. Используйте формат экспорта KARTA.","Duplicate keys or noncanonical primitive spelling. Use KARTA's exported format."],
    read:["Файл не удалось прочитать.","Unable to read the file."],
  };
  return t(...(messages[reason]??messages.schema));
}
export function HiveTransfer({cells,apply}:{cells:HiveCell[];apply:(v:HiveCell[])=>void}){
  const [text,setText]=useState(""),[preview,setPreview]=useState<Preview|null>(null);
  const [error,setError]=useState<{reason:string;slot?:number}|null>(null),[done,setDone]=useState(false);
  const serial=useRef(0);
  function reset(){serial.current++;setPreview(null);setError(null);setDone(false);}
  function check(input:string){
    reset();const result=decodeManualHive(input);
    if(!result.ok){setError(result);return;}
    setPreview({base:cells,incoming:result.cells});
  }
  async function read(file:File|undefined){
    reset();setText("");if(!file)return;const request=serial.current;
    if(file.size>hiveFileLimit){setError({reason:"size"});return;}
    try {const raw=await file.text();if(request!==serial.current)return;const result=decodeManualHive(raw);
      if(!result.ok){setError(result);return;}
      setText(raw);setPreview({base:cells,incoming:result.cells});}
    catch{if(request===serial.current)setError({reason:"read"});}
  }
  function exportFile(){
    const raw=encodeManualHive(cells);
    if(!raw){setError({reason:"cell"});return;}
    const url=URL.createObjectURL(new Blob([raw],{type:"application/json"}));
    const a=document.createElement("a");a.href=url;a.download="karta-manual-hive.json";a.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  const stale=!!preview&&!sameHive(cells,preview.base);
  const diff=preview&&!stale?compareManualDrafts(cells,preview.incoming,bees.length):null;
  return <section className="draft-transfer" aria-label={t("Перенос черновика","Transfer draft")}>
    <h2>{t("Перенос черновика","Transfer draft")}</h2>
    <p>{t("Только созданные вручную черновики KARTA. Экспорт содержит каталог и 50 ячеек, без данных аккаунта. Импорт ничего не отправляет на сервер и не применяется без подтверждения.", "Manual KARTA drafts only. Export includes the catalog and 50 slots, without account data. Import sends nothing to a server and requires confirmation.")}</p>
    <button onClick={exportFile}>{t("Скачать черновик JSON","Download draft JSON")}</button>
    <details><summary>{t("Импорт JSON с предпросмотром","Import JSON with preview")}</summary>
      <label>{t("Выбрать файл · до 32 КиБ","Choose file · up to 32 KiB")}
        <input type="file" accept=".json,application/json" onChange={e=>{
          const file=e.currentTarget.files?.[0];e.currentTarget.value="";void read(file);
        }}/></label>
      <label>{t("Или вставить JSON черновика","Or paste draft JSON")}
        <textarea value={text} rows={4} spellCheck={false} onChange={e=>{reset();const raw=e.currentTarget.value;
          if(raw.length>hiveFileLimit || new TextEncoder().encode(raw).length>hiveFileLimit){setText("");setError({reason:"size"});}else setText(raw);}} /></label>
      <div className="line wrap"><button disabled={!text} onClick={()=>check(text)}>{t("Проверить и сравнить","Validate and compare")}</button>
        <button onClick={()=>{reset();setText("");}}>{t("Очистить импорт","Clear import")}</button></div>
      {error&&<p role="alert">{problem(error.reason)}{error.slot!==undefined?" · "+t("ячейка ","slot ")+(error.slot+1):""}</p>}
      {stale&&<p role="status">{t("Черновик изменился. Выполните сравнение заново.","The current draft changed. Validate and compare again.")}</p>}
      {diff?.ok&&<div className="import-preview">
        <p role="status">{t("Изменено ячеек: ","Changed slots: ")}{diff.slots.length} / 50</p>
        {!!diff.slots.length&&<ul>{diff.slots.slice(0,6).map(({index,fields})=><li key={index}>
          {coordinates(cells[index],index).key}: {fields.map(f=>({bee:t("пчела","bee"),level:t("уровень","level"),gifted:"Gifted",mutation:t("мутация","mutation"),beequip:"Beequip"}[f])).join(", ")}
        </li>)}</ul>}
        {diff.slots.length>6&&<p>{t("Ещё ячеек: ","More changed slots: ")}{diff.slots.length-6}</p>}
        <button disabled={!diff.slots.length} onClick={()=>{
          if(!preview || !sameHive(cells,preview.base))return;
          apply(preview.incoming);reset();setText("");setDone(true);
        }}>{t("Применить как одну правку","Apply as one edit")}</button>
      </div>}
      {done&&<p role="status">{t("Импорт применён. Его можно отменить в истории черновика.","Draft imported. Undo it in draft history.")}</p>}
    </details>
  </section>;
}
