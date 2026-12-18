import {useState,type ReactNode} from "react"
import {amount} from "../src/live-format"
import {observedCoverage} from "../src/observed-coverage"
import {Avatar} from "../src/settings"
import {portrait,sampleProfiles} from "./Cards"
import {Art} from "./art"
import {amulets,nectar,pots,fields,quests,shop,inventory} from "./demo"
import "./overview.css"

const paths={
 back:"M20 12H4m7-7-7 7 7 7", edit:"m4 16 12-12 4 4-12 12-5 1zM14 6l4 4",
 reload:"M20 10a8 8 0 1 0-1 7M20 4v6h-6", down:"m6 9 6 6 6-6",
 logs:"M8 6h13M8 12h13M8 18h13M3 6h.1M3 12h.1M3 18h.1",
 gem:"M3 9l4-5h10l4 5-9 12zM3 9h18M9 9l3 12 3-12-3-5z",
 mix:"M5 3h14l-2 12H7zM8 15l-2 6h12l-2-6M6 9h12",
 clock:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 6v6l4 2",
 honey:"M12 2l9 5v10l-9 5-9-5V7zM8 14l4 2 4-2",
 rate:"m3 17 6-6 4 4 8-9M14 6h7v7",
 drop:"M12 2Q5 10 5 14a7 7 0 1 0 14 0Q19 10 12 2M9 14q0 3 3 3",
 plant:"M12 21v-8Q3 14 3 5q9 0 9 8 0-10 10-10 0 9-10 10M5 21h14",
 star:"m12 2 3 7 7 1-5 5 1 7-6-4-6 4 1-7-5-5 7-1z",
 check:"M21 12a9 9 0 1 1-9-9q3 0 5 1M8 11l4 4L22 5",
 shop:"M3 10l2-7h14l2 7q-2 4-6 0-3 4-6 0-4 4-6 0M5 13v8h14v-8M10 21v-6h4v6",
 box:"M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5M12 12v10M8 5l9 5"
}
type SymbolName=keyof typeof paths
function Mark({i}:{i:SymbolName}){
 return <svg aria-hidden width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" strokeWidth="1.75"><path d={paths[i]}/></svg>
}
function Block({title,icon,note,children,fold=false}:{title:string;icon:SymbolName;note?:string;children:ReactNode;fold?:boolean}){
 return <details className={'ov-'+icon} open={!fold}><summary><Mark i={icon}/><h2>{title}</h2><small>{note}</small><Mark i="down"/></summary>{children}</details>
}
function Exact({value}:{value:string}){
 const exact=amount(value,"ru-RU")
 const n=BigInt(value)
 let i=Math.floor((value.length-1)/3)
 const scaled=()=> (100n*n+10n**BigInt(3*i)/2n)/10n**BigInt(3*i)
 if(scaled()>=100000n)i++
 const [show,set]=useState(false)
 return <button className="exact" title={exact} aria-label={exact} onClick={()=>set(!show)} onBlur={()=>set(false)}>{i<2?exact:(Number(scaled())/100).toLocaleString("ru-RU")+" "+["","K","M","B","T","Qa","Qi","Sx","Sp","Oc","No"][i]}{show&&<span>{exact}</span>}</button>
}
function bar(p:number,c:string){return <div className="track"><div style={{width:p+"%",background:c}}/></div>}
const empty=<div className="absent">Нет данных</div>
type Props={profile:{name:string;pid:string};back:()=>void;rename:(name:string)=>void}
export function Overview({profile,back,rename}:Props){
 const index=Number(profile.pid),partial=index===4,offline=index===5
 const [,,field,balance,rate,duration]=sampleProfiles[index]
 const units=(value:string)=>BigInt(value.replace(",",""))*10000000000n
 const [selected,choose]=useState(-1),[editing,edit]=useState(false)
 const [state,status]=useState(""), [newer,update]=useState(false)
 const elapsed=duration.split(":").reduce((seconds,part)=>seconds*60+Number(part),0)
 const clock=(seconds:number)=>new Date(seconds*1000).toISOString().slice(11,19)
 const connected=clock((offline?22*3600+16*60:14*3600+32*60+6)-elapsed)
 const time=offline?"вчера, 22:16":newer?"14:32:18":"14:32:06"
 const coverage=observedCoverage(partial?null:"0.984","ru-RU")
 const details=amulets[selected]
 async function refresh(){
  status("Проверяем…")
  await new Promise(resolve=>setTimeout(resolve,950))
  if(partial)status("Ошибка чтения")
  else if(offline||newer)status("Нет новых данных")
  else {update(true);status("Новый снимок")}
 }
 return <div className="ov">
 <div className="line spread ov-return">
 <button className="bare back" onClick={back}><Mark i="back"/>Аккаунты</button>
 <small className="demo-caption">Демо</small>
 </div>
 <div className="ov-head heading">
 <Avatar id={portrait(index)} size={52}/>
 <div className="identity">
 <div>{editing?<form onSubmit={e=>{e.preventDefault();const name=String(new FormData(e.currentTarget).get("name")).trim();if(name){rename(name);edit(false)}}}>
 <input name="name" aria-label="Имя профиля" defaultValue={profile.name} maxLength={28} autoFocus onKeyDown={e=>{if(e.key==="Escape")edit(false)}}/><button aria-label="Сохранить"><Mark i="check"/></button></form>:
 <><h1>{profile.name}</h1><button aria-label="Изменить имя" onClick={()=>edit(true)}><Mark i="edit"/></button></>}
 </div>
 <div className="ov-meta"><span className={offline?"lost":partial?"unknown":"online"}>{offline?"Отключён":partial?"Статус неизвестен":"В сети · "+field}</span> · {offline?"Данные устарели · ":"Снимок "}{time}</div>
 </div>
 <div className="action"><span role="status" className={partial?"lost":""}>{state}</span><button className="primary" aria-label="Обновить статистику" disabled={state==="Проверяем…"} onClick={refresh}><Mark i="reload"/><span>Обновить</span></button></div>
 </div>
 <div className="metrics metrics-strip">
 <div><span className="metric-name"><Mark i="honey"/>Мёд</span><Exact value={partial?"0":String(units(balance)+(newer?14340213165n:121480440n))}/></div>
 <div><span className="metric-name" title="Заработано за сессию / длительность в часах. Расходы не вычитаются."><Mark i="rate"/>Заработок/ч</span>{partial?"—":<Exact value={String(units(rate))}/>}</div>
 <div><span className="metric-name"><Mark i="clock"/>Сессия</span>{newer?clock(elapsed+12):duration}</div>
 <div className="bag"><span>Рюкзак</span>{partial?"—":<><Exact value="346500000"/> / <Exact value="525000000"/>{bar(66,"var(--accent)")}66%</>}<span className="cov" title="Доля времени с наблюдаемым балансом">Coverage <b>{"share" in coverage?coverage.share:"—"}</b></span></div>
 </div>
 <Block title="События" icon="logs" fold note={offline?"Подтверждено отключение":"Получена статистика · "+time}>
 {offline&&<div>22:17:12　Подтверждено отключение</div>}
 <div>{time}　Получена статистика</div>
 {!partial&&<div>{connected}　Подключение</div>}
 </Block>
 <div className="duo">
 <Block title="Амулеты" icon="gem">
 <div className="medals">{amulets.map(([name],i)=>partial&&i>1?<span key={name} title={name+" · не экипирован"}>—</span>:
 <button key={name} aria-label={name+" Amulet"} aria-expanded={selected===i} onClick={()=>choose(selected===i?-1:i)} ><Art id={"amulet:"+name+" Amulet"} size={44}/></button>)}</div>
 {details&&<div className="mods"><b>{details[0]} Amulet</b>{details.slice(1).map((v,i)=><div key={v}>{i===2?"Пассивные способности · ":""}{v}</div>)}</div>}
 </Block>
 <Block title="Блендер" icon="mix" note={partial?"":time}>{partial?empty:<div className="craft">
 <Art size={43} id="item:Enzymes"/><div><div className="pair"><b>Enzymes</b><span>64 / 100</span></div>{bar(64,"#f2c56b")}Осталось 3 ч 00 мин</div></div>}</Block>
 </div>
 <Block title="Нектар" icon="drop">
 <div className="rings">{nectar.map(([name,c,min],i)=>{
 const known=!partial||i===0,p=Math.round(min/14.4)
 return <div key={name}><div className="dial"><svg viewBox="0 0 64 64" aria-hidden><circle cx="32" cy="32" r="28"/>{known&&<circle cx="32" cy="32" r="28" pathLength="100" stroke={c} strokeDasharray={p+" 100"}/>}</svg><Art id={"nectar:"+name} size={27}/></div><div>{name}<strong>{known?Math.floor(min/60)+" ч "+String(min%60).padStart(2,"0")+" мин":"—"}</strong><b style={{color:known?c:""}}>{known?p+"%":"—"}</b></div></div>
 })}</div></Block>
 <Block title="Активные плантеры" icon="plant">{partial?<div className="absent">Нет активных плантеров</div>:
 <div className="pots">{pots.map(([name,field,p,left,j])=><div key={name}>
 <Art size={48} id={"planter:"+name+" Planter"}/><div><b>{name} Planter</b><div>{field} Field</div>
 {bar(p,nectar[j][1])}<div className="pair"><span style={{color:nectar[j][1]}}>{nectar[j][0]} · {p}%</span>{left}</div></div></div>)}</div>}</Block>
 <div className="duo lower">
 <Block title="Guiding Star" icon="star" note={partial?"":"Пример вероятностей"}>{partial?empty:
 <div className="fields">{fields.map(([name,p])=><div key={name}><Art id={"field:"+name+(name==="Pineapple"?" Patch":" Field")} size={36}/><strong>{p}%</strong>{name}</div>)}</div>}</Block>
 <Block title="Выполнено квестов" icon="check">{partial?empty:<div className="quests">{quests.map(([name,n])=><div key={name}><Art size={36} id={(name.endsWith("Bear")?"npc:":"bee3d:")+name}/><div>{name}<b>{n.toLocaleString("ru")}</b></div></div>)}</div>}</Block>
 </div>
 <Block title="Магазин Dapper Bear" icon="shop" note={partial?"":offline?"На момент снимка":"Смена через 02:14:08"}>{partial?empty:<div className="shop">{shop.map(([name,r],i)=><div key={name}><Art id={"beequip:"+name} size={40}/><b>{name}</b><span><Mark i="star"/>{r}{i===5&&<em>15/20 квестов</em>}</span></div>)}</div>}</Block>
 <Block title="Инвентарь" icon="box" note="Последние изменения">{partial?empty:<div className="stock">{inventory.map(([name,n,d])=><div key={name}><Art id={"item:"+name} size={34}/><div><b>{name}</b><Exact value={String(n)}/></div><b className={d>0?"gain":"lost"}>{d>0?"+":""}{d}</b></div>)}</div>}</Block>
 </div>
}
