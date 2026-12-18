import {t} from '../ui';
import type {Goal} from './model';
import {milestoneCatalog,changeMode,questSteps,pauseUntil,questPriorities,type QuestMode} from './quests';
export function QuestAmuletPanel({goal,goals,onChange}:{goal:Goal,goals:Goal[],onChange:(g:Goal)=>void}){
 const m=milestoneCatalog.find(v=>v.id===goal.catalogId);
 if(!m)return null;
 return <section className="p2-quest-editor"><h3>{m.npc}</h3><p>{m.title} → <strong>{m.reward}</strong></p><details><summary>{t('Условия и источник','Requirements and source')}</summary><ul>{m.requirements.map(v=><li key={v}>{v}</li>)}</ul><a href={m.source} target="_blank" rel="noreferrer">{t('Полные условия и награды','Full requirements and rewards')} ↗</a></details>
 {m.tree==='quest'&&<details><summary>{t('Квесты до награды','Quests to this reward')} · {questSteps(m.id).length}</summary><ol style={{maxHeight:190,overflowY:'auto',paddingLeft:30}}>{questSteps(m.id).map(s=><li key={s}>{s}</li>)}</ol></details>}
 {m.tree==='quest'&&<label>{t('Режим цепочки','Chain mode')}<select value={String(goal.details?.mode??'priority')} onChange={e=>onChange(changeMode(goal,e.target.value as QuestMode))}>{Object.keys(questPriorities).map((v,i)=><option value={v} key={v}>{t(['Фоновый','Приоритетный','Фокус','Ручной'][i],v)}</option>)}</select></label>}
 <label>{t('Пауза до цели','Pause until goal')}<select value={String(goal.details?.pauseId??'')} onChange={e=>onChange(pauseUntil(goal,e.target.value))}><option value="">{t('Без дополнительной паузы','No additional pause')}</option>{goals.filter(v=>v.id!==goal.id).map(v=><option key={v.id} value={v.id}>{v.title}</option>)}</select></label></section>
}
