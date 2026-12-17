// A comparison of mutually exclusive, manually observed one-click quotes. No inferred shop rule.
export type TicketBudget={stock:string;reserve:string;target:string;honey:string};
export type TicketQuote={tickets:string;cost:string};
export type TicketOption={index:number;tickets:bigint;cost:bigint;gap:bigint;surplus:bigint;honeyLeft:bigint;affordable:boolean};
export const ticketQuoteLimit=8,ticketDigits=36;
type Result={ok:false;reason:'budget'|'count'|'quote';index?:number}|{ok:true;gap:bigint;reserve:bigint;stock:bigint;
  status:'already'|'complete'|'partial'|'unaffordable';best:number|null;rows:TicketOption[]};
function whole(s:string){return typeof s==='string' && s.length>0 && s.length<=ticketDigits && /^[0-9]+$/.test(s)?BigInt(s):null;}
const positive=(v:bigint)=>v>0n?v:0n;
export function compareTicketQuotes(b:TicketBudget,quotes:readonly TicketQuote[]):Result{
  const stock=whole(b.stock),reserve=whole(b.reserve),target=whole(b.target),honey=whole(b.honey);
  if(stock===null||reserve===null||target===null||honey===null)return {ok:false,reason:'budget'};
  if(!Array.isArray(quotes)||quotes.length>ticketQuoteLimit)return {ok:false,reason:'count'};
  const required=reserve+target,gap=positive(required-stock),rows:TicketOption[]=[];
  if(!gap)return {ok:true,gap,reserve,stock,status:'already',best:null,rows};
  for(const [index,q] of quotes.entries()){
    const tickets=whole(q?.tickets),cost=whole(q?.cost);
    if(tickets===null||tickets===0n||cost===null)return {ok:false,reason:'quote',index};
    const balance=stock+tickets;
    rows.push({index,tickets,cost,gap:positive(required-balance),surplus:positive(balance-required),
      honeyLeft:honey-cost,affordable:honey>=cost});
  }
  if(!rows.length)return {ok:false,reason:'count'};
  // Minimize remaining ticket deficit, then cost, then unwanted surplus, then input order.
  const cmp=(a:bigint,b:bigint)=>a<b?-1:a>b?1:0;
  const best=rows.filter(r=>r.affordable).sort((a,b)=>cmp(a.gap,b.gap)||cmp(a.cost,b.cost)||cmp(a.surplus,b.surplus)||a.index-b.index)[0];
  return {ok:true,gap,reserve,stock,status:best?(best.gap?'partial':'complete'):'unaffordable',best:best?.index??null,rows};
}
