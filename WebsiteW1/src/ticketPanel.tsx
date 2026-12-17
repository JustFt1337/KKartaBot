import {useState} from 'react';
import {stockNames} from '../generated/rules';
import {t} from './ui';
import {compareTicketQuotes,ticketDigits,ticketQuoteLimit,type TicketQuote,type TicketBudget} from './ticketPlan';
import './ticketPanel.css';
const empty=():TicketQuote=>({tickets:'',cost:''});
export function TicketPanel({fmt}:{fmt:(n:bigint)=>string}){
  const [budget,setBudget]=useState<TicketBudget>({stock:'',target:'',reserve:'0',honey:''});
  const [quotes,setQuotes]=useState<TicketQuote[]>([empty()]);
  if(!stockNames.includes('Ticket'))return null;
  const res=compareTicketQuotes(budget,quotes),num=(label:string,s:string,change:(v:string)=>void)=><label>{label}
    <input type="text" inputMode="numeric" autoComplete="off" dir="ltr" value={s} onChange={e=>change(e.currentTarget.value)} /></label>;
  const base=(key:keyof TicketBudget,ru:string,en:string)=>num(t(ru,en),budget[key],v=>setBudget(b=>({...b,[key]:v})));
  const setQ=(i:number,key:keyof TicketQuote,v:string)=>setQuotes(old=>old.map((r,j)=>i===j?{...r,[key]:v}:r));
  const name=t('Билеты за мёд: сравнить предложения','Compare ticket quotes');
  return <section className="ticket-planner" aria-label={name}><details><summary>{name}</summary>
    <p>{t('Сравните варианты получения билетов за мёд. Введите полную цену каждого предложения, видимую сейчас. Можно выбрать только один вариант: цены следующих покупок неизвестны.', 'Compare tickets for Honey. Enter the total price shown now for each offer. Only one option can be considered; subsequent prices are unknown.')}</p>
    <div className="ticket-inputs">{base('stock','Билетов в наличии','Tickets on hand')}{base('target','Билетов на цель','Tickets to spend on goal')}
      {base('reserve','Неприкосновенный остаток билетов','Ticket reserve to keep')}{base('honey','Бюджет мёда','Honey budget')}</div>
    {quotes.map((q,i)=><fieldset key={i} className="craft-stock"><legend>{t('Предложение','Quote')} {i+1}</legend><div className="ticket-inputs">
      {num(t('Билетов в предложении ','Tickets offered ')+(i+1),q.tickets,v=>setQ(i,'tickets',v))}
      {num(t('Полная цена в мёде ','Total Honey price ')+(i+1),q.cost,v=>setQ(i,'cost',v))}</div>
      <button onClick={()=>setQuotes(old=>old.filter((_,j)=>j!==i))}>{t('Удалить предложение ','Remove quote ')}{i+1}</button></fieldset>)}
    <button disabled={quotes.length>=ticketQuoteLimit} onClick={()=>setQuotes(old=>[...old,empty()])}>{t('Добавить предложение','Add quote')}</button>
    <div className="ticket-result" aria-live="polite">{!res.ok?<p>{res.reason==='count'?t('Добавьте от 1 до 8 предложений.','Add 1–8 quotes.'):
      (res.reason==='quote'?t('Проверьте предложение ','Check quote ')+(1+(res.index??0))+'. ':'')+t(`Нужны целые значения до ${ticketDigits} цифр. Пустое поле неизвестно, а не равно нулю.`,`Enter whole values up to ${ticketDigits} digits. An empty field is unknown, not zero.`)}</p>:<>
      <p>{t('Не хватает с учётом резерва: ','Ticket shortfall including reserve: ')}<strong>{fmt(res.gap)}</strong></p>
      <h3>{res.status==='already'?t('Цель достижима без покупки','Goal covered without a purchase'):
        res.status==='unaffordable'?t('Нет предложения в пределах бюджета','No quote fits the Honey budget'):
        t('Предложение ','Quote ')+String((res.best??0)+1)+' · '+(res.status==='complete'?t('цель достижима','goal covered'):t('только частично','partial progress only'))}</h3>
      <ul>{res.rows.map(r=><li key={r.index} data-quote-result={r.index+1}><b>{t('Предложение ','Quote ')}{r.index+1}</b>: {r.affordable?
        (r.gap?t('не хватает билетов: ','ticket shortfall: ')+fmt(r.gap):t('билетов сверх цели и резерва: ','tickets above goal and reserve: ')+fmt(r.surplus))+' · '+t('остаток мёда: ','Honey left: ')+fmt(r.honeyLeft):
        t('не хватает мёда: ','Honey shortfall: ')+fmt(-r.honeyLeft)}</li>)}</ul>
      <p>{t('Выбор среди введённых вариантов: сначала минимум недостающих билетов, затем меньшая цена и меньший избыток. Ни одной покупки не выполняется.','Among entered quotes: minimize the remaining ticket gap, then Honey cost and ticket surplus. No purchase is made.')}</p>
    </>}</div>
  </details></section>;
}
