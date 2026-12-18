import {useRef,useState} from "react";
import {Modal,t} from "./ui";
import {Picture} from "./picture";
import {gear} from "./blenderCatalog";
export function artKey(k:string){return ({Tools:"collector:",Bags:"pack:",Planters:"planter:"}[gear[k]?.[0]]??"item:")+k;}
export function RecipePicker({item,options,groups,choose}:{item:string;options:string[];groups:Record<string,string>;choose:(s:string)=>void}){
 const ref=useRef<HTMLButtonElement>(null),[open,setOpen]=useState(false),[query,search]=useState("");
 const shown=options.filter(k=>k.toLowerCase().includes(query.trim().toLowerCase()));
 return <><button className="cr-picker" ref={ref} aria-haspopup="dialog" aria-expanded={open} onClick={()=>{search("");setOpen(true)}}><Picture id={artKey(item)} size={28}/>{item}<span>⌄</span></button>
 {open&&<Modal title={t("Выбрать рецепт","Choose recipe")} anchor={ref.current} close={()=>setOpen(false)}><div className="choice-body cr-options">
 <input autoFocus type="search" aria-label={t("Поиск рецептов","Search recipes")} placeholder={t("Поиск рецептов…","Search recipes…")} value={query} onChange={e=>search(e.target.value)}/>
 {Object.keys(groups).map(c=>{const rows=shown.filter(k=>(gear[k]?.[0]??"Materials")===c);return rows.length>0&&<div key={c}><h3>{groups[c]}</h3><div role="listbox" aria-label={groups[c]}>{rows.map(k=><button key={k} role="option" aria-selected={k===item} onClick={()=>{choose(k);setOpen(false)}}><Picture id={artKey(k)} size={32}/>{k}</button>)}</div></div>})}
 {!shown.length&&<p>{t("Рецепты не найдены","No matching recipes")}</p>}</div></Modal>}</>;
}
