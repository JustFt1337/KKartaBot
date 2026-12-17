/// <reference lib="es2023.intl" />
// This is an API ratio of retained honey-segment seconds to elapsed observation span.
// Compare in the decimal domain: e.g. 0.999999999999999999999 is not full coverage.
export type Coverage = { state:"unknown" | "invalid" } | { state:"zero" | "partial" | "full"; share:string };
export function observedCoverage(raw:unknown, locale:string):Coverage {
  if(raw==null)return {state:"unknown"};
  if(typeof raw!=="string" || raw.length>80)return {state:"invalid"};
  const m=/^(0|[1-9]\d*)(?:\.(\d+))?(?:E([+-]?\d{1,2}))?$/i.exec(raw);
  if(!m || m[0]!==raw)return {state:"invalid"};
  const fraction=m[2]??"", shift=Number(m[3]??0)-fraction.length;
  const n=BigInt(m[1]+fraction)*10n**BigInt(Math.max(0,shift)),d=10n**BigInt(Math.max(0,-shift));
  if(n>d)return {state:"invalid"};
  const pct=new Intl.NumberFormat(locale,{style:"percent",maximumFractionDigits:1});
  if(n===0n)return {state:"zero",share:pct.format(0)};
  if(n===d)return {state:"full",share:pct.format(1)};
  const share=n*1000n<d?"<"+pct.format(.001):n*1000n>d*999n?">"+pct.format(.999):pct.format(raw as `${number}`);
  return {state:"partial",share};
}
