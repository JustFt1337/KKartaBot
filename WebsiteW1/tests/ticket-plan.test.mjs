import test from 'node:test';
import assert from 'node:assert/strict';
import {compareTicketQuotes} from '../src/ticketPlan.ts';
const base={stock:'85',reserve:'20',target:'100',honey:'360'};
const q=(tickets,cost)=>({tickets:String(tickets),cost:String(cost)});
const quotes=[q(10,100),q(40,340),q(50,450)];
test('current single quotes, reserve, budget and cheapest completion',()=>{
  const r=compareTicketQuotes(base,quotes);assert.equal(r.status,'complete');assert.equal(r.gap,35n);assert.equal(r.best,1);
  assert.deepEqual([r.rows[1].surplus,r.rows[1].honeyLeft,r.rows[0].gap,r.rows[2].honeyLeft],[5n,20n,25n,-90n]);
  const partial=compareTicketQuotes({...base,honey:'320'},quotes);assert.equal(partial.best,0);assert.equal(partial.status,'partial');assert.equal(partial.rows[0].gap,25n);
  assert.equal(compareTicketQuotes({...base,honey:'0'},quotes).status,'unaffordable');
  assert.equal(compareTicketQuotes({...base,stock:'120'},[]).status,'already');
  assert.equal(compareTicketQuotes({...base,stock:'121'},[{tickets:'',cost:''}]).best,null);
});
test('never combines or repeats quotes even when doing so would appear cheaper',()=>{
  const r=compareTicketQuotes(base,[q(20,50),q(15,100)]);assert.equal(r.status,'partial');assert.equal(r.best,0);assert.equal(r.rows[0].gap,15n);
  // Same-cost completion: least surplus, then stable input order.
  assert.equal(compareTicketQuotes(base,[q(500,1),q(35,1),q(35,1),q(34,0)]).best,1);
});
test('never casts through Number, treats missing values as unknown, rejects unsafe syntax/oversized lists',()=>{
  const x='9'.repeat(36),r=compareTicketQuotes({stock:'0',reserve:x,target:x,honey:x},[q(x,x)]);
  assert.equal(r.gap,2n*BigInt(x));assert.equal(r.rows[0].gap,BigInt(x));assert.equal(r.rows[0].honeyLeft,0n);
  for(const bad of ['',null,' ','-1','1e6','+2','1.0','1,000','7'.repeat(37)]){
    assert.equal(compareTicketQuotes({...base,stock:bad},quotes).ok,false);
    assert.equal(compareTicketQuotes(base,[{tickets:'1',cost:bad}]).reason,'quote');
  }
  assert.equal(compareTicketQuotes(base,[q(0,0)]).reason,'quote');assert.equal(compareTicketQuotes(base,[q(1,0)]).best,0);
  assert.equal(compareTicketQuotes(base,[]).reason,'count');assert.equal(compareTicketQuotes(base,Array(9).fill(q(10,2))).reason,'count');
});
test('independent enumeration of all allowed actions on 576 bounded scenarios',()=>{
  let runs=0;
  for(const stock of [0,4,8,12])for(const reserve of [0,3,7])for(const target of [0,5,12,17])for(const honey of [0,3,8,40])for(const mod of [0,1,2]){
    const candidates=[[2,mod+1],[9,9-mod],[14,20+mod],[7,4+mod]];
    const r=compareTicketQuotes({stock:String(stock),reserve:String(reserve),target:String(target),honey:String(honey)},candidates.map(([a,b])=>q(a,b)));
    // Simple search independent of the comparator: first find greatest useful coverage among affordable choices.
    const gap=Math.max(0,reserve+target-stock);let eligible=candidates.map(([n,c],i)=>({n,c,i})).filter(x=>x.c<=honey);
    let expected=null;
    if(gap>0&&eligible.length){const covered=Math.max(...eligible.map(x=>Math.min(x.n,gap)));eligible=eligible.filter(x=>Math.min(x.n,gap)===covered);
      const minPrice=Math.min(...eligible.map(x=>x.c));eligible=eligible.filter(x=>x.c===minPrice);
      const smallest=Math.min(...eligible.map(x=>x.n));expected=eligible.find(x=>x.n===smallest).i;}
    assert.equal(r.best,expected);runs++;
  }assert.equal(runs,576);
});
