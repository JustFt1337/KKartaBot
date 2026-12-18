import {useState} from 'react';
import {bees,coordinates} from '../../generated/rules.js';
import {decodeManualHive,encodeManualHive,hiveFileLimit} from '../hiveCodec';
import {t} from '../ui';
import {assessHive,snapshot,type HiveDetails} from './hive';
export function HiveThumbnail({details={}}:{details?:HiveDetails}){
 const cells=snapshot(details.target);if(!cells)return <span>{t('Целевой улей не выбран','No target hive selected')}</span>;
 return <svg style={{height:155,maxWidth:'100%',margin:'auto'}} viewBox="0 0 182 406" role="img" aria-label={t('50 ячеек целевого улья','50 target hive cells')}>{cells.map((c,i)=>{const p=coordinates(c,i);return <g key={i} transform={'translate('+(21+34*(p.x-1))+' '+(20+38*(10-p.y)+19*(p.x%2))+')'}><title>{bees[c.type]} · {c.level}</title><polygon points="-20,0 -10,-17 10,-17 20,0 10,17 -10,17" fill={c.gift?'#654e76':'#393346'} stroke={c.gift?'#e7cb81':'#a08cb8'}/><text textAnchor="middle" y="4" fontSize="11" fill="white">{bees[c.type].slice(0,2)}{c.level}</text></g>})}</svg>
}
export function HiveEvolution({details={},onChange}:{details?:HiveDetails;onChange:(d:HiveDetails)=>void}){
 const [msg,M]=useState(''),[slot,S]=useState(0);const cells=snapshot(details.target),state=assessHive(details,snapshot(details.current));
 function field(k:string,v:unknown){onChange({...details,[k]:v})}
 const n=(s:string)=>Number(details[s]??0);
 return <section className="p2-hive"><h3>{t('Эволюция улья','Hive evolution')}</h3><HiveThumbnail details={details}/>
 {(['target','current'] as const).map(k=><label key={k}>{k==='target'?t('Цель из Hive Builder','Import Builder target'):t('Мой улей для сравнения','Import current hive')}<input type="file" accept=".json" onChange={async e=>{const f=e.target.files?.[0];e.target.value='';if(!f)return;if(f.size<=hiveFileLimit){const s=await f.text(),r=decodeManualHive(s);if(r.ok){field(k,JSON.stringify(JSON.parse(s)));M('');return}}M(t('Неверный файл Hive Builder','Invalid Hive Builder export'))}}/></label>)}
 <a href="/#builder" target="_blank" rel="noreferrer">Hive Builder ↗</a>
 {cells&&<><label>{t('Ячейка','Cell')}<select value={slot} onChange={e=>S(+e.target.value)}>{cells.map((c,i)=><option key={i} value={i}>{coordinates(c,i).key} · {bees[c.type]} · {c.level}</option>)}</select></label>
 <label>{t('Целевой уровень','Target level')}<input type="number" min="1" max="22" value={cells[slot].level} onChange={e=>{const next=encodeManualHive(cells.map((c,i)=>i===slot?{...c,level:+e.target.value}:c));if(next)field('target',JSON.stringify(JSON.parse(next)))}}/></label>
 <label><input type="checkbox" checked={Array.isArray(details.locked)&&details.locked.includes(slot)} onChange={e=>{const a=Array.isArray(details.locked)?details.locked.filter(i=>i!==slot):[];field('locked',e.target.checked?[...a,slot]:a)}}/>{t('Защитить ячейку','Protect slot')}</label>
 {['swapFrom','swapTo'].map((k,i)=><label key={k}>{i?t('Допустимая замена','Allowed alternative'):t('Заменяемая пчела','Interchangeable bee')}<select value={details[k]===undefined?'':String(details[k])} onChange={e=>field(k,e.target.value===''?null:+e.target.value)}><option value="">—</option>{bees.map((b,i)=><option key={b} value={i}>{b}</option>)}</select></label>)}
 <label>{t('Допустимое число несовпадений','Allowed unmatched cells')}<input type="number" min="0" max="49" value={n('tolerance')} onChange={e=>field('tolerance',Math.min(49,Math.max(0,Math.floor(+e.target.value))))}/></label></>}
 <p role="status">{msg||(state.state==='unknown'?t('Для оценки нужны оба снимка','Both hive snapshots are needed'):state.state==='protected'?t('Защищённая ячейка не совпадает','Protected slot mismatch'):(state.matched+' / '+state.total+' · '+(state.state==='met'?t('Цель достигнута','Target reached'):t('Требуются улучшения','Improvements needed'))))}</p></section>
}
