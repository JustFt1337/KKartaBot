import { useState } from "react";
import { t } from "./ui";
export type Sample = { at: number; value: string | null };
type Props = { samples: Sample[]; raw: boolean; start: number; end: number;
  formatTime: (t: number) => string; formatAmount: (n: string) => string };

export function HoneyPlot({samples, raw, start, end, formatTime, formatAmount}: Props) {
  const [picked, setPicked] = useState<number | null>(null);
  if (!samples.length) return <p role="status">{t("За этот период наблюдений нет.", "No observations in this period.")}</p>;
  const known = samples.flatMap(p => p.value === null ? [] : [BigInt(p.value)]);
  const lo = known.reduce((a,b) => a < b ? a : b, known[0] ?? 0n);
  const hi = known.reduce((a,b) => a > b ? a : b, known[0] ?? 0n);
  const width = 640, height = 145, pad = 7;
  const x = (at: number) => pad + (width-2*pad)*(at-start)/Math.max(1,end-1-start);
  // Subtract in the integer domain *before* projecting to pixels: e.g. 10^24 vs 10^24+1.
  const y = (v: string) => hi === lo ? height/2 : height-pad-
    Number((BigInt(v)-lo)*1000000n/(hi-lo))/1000000*(height-2*pad);
  const circles: {x:number;y:number}[] = [], paths: string[] = [];
  let previous: Sample | undefined;
  for (const p of samples) {
    if (p.value !== null) {
      const px=x(p.at), py=y(p.value);
      circles.push({x:px,y:py});
      if (raw && previous && previous.value !== null && p.at-previous.at<=60)
        paths.push('M'+x(previous.at)+','+y(previous.value)+'L'+px+','+py);
    }
    previous=p;
  }
  const i = Math.max(0,Math.min(picked ?? samples.length-1,samples.length-1)), item = samples[i];
  const label = t("Выбранное наблюдение", "Selected observation");
  return <figure className="honey-figure">
    {known.length > 0 ? <>
      <div className="honey-axis"><span>{t("Мин.", "Min")} {formatAmount(lo.toString())}</span>
        <span>{t("Макс.", "Max")} {formatAmount(hi.toString())}</span></div>
      <svg viewBox={'0 0 '+width+' '+height} preserveAspectRatio="none" role="img"
        aria-label={t("Измеренный баланс мёда", "Observed honey balance")}
        onClick={e=>{
          const rect=e.currentTarget.getBoundingClientRect();
          if (!rect.width) return;
          const px=(e.clientX-rect.left)*width/rect.width;
          let best=0;
          for(let j=1;j<samples.length;j++) if(Math.abs(x(samples[j].at)-px)<Math.abs(x(samples[best].at)-px)) best=j;
          setPicked(best);
        }}>
        {[pad,height/2,height-pad].map(level=><line className="honey-grid" key={level} x1={0} x2={width} y1={level} y2={level}/>)}
        {paths.length>0 && <path d={paths.join(' ')} className="honey-curve" fill="none" vectorEffect="non-scaling-stroke"/>}
        {circles.map((p,j)=><circle key={j} cx={p.x} cy={p.y} r={2.2} className="honey-point"/>)}
        <line x1={x(item.at)} x2={x(item.at)} y1={0} y2={height} className="honey-guide"/>
        {item.value!==null && <circle cx={x(item.at)} cy={y(item.value)} r={4} className="honey-mark"/>}
      </svg>
      <div className="honey-axis">{[start,Math.floor((start+end)/2),end-1].map(at=><time key={at} dateTime={new Date(at*1000).toISOString()}>{formatTime(at).match(/\d{1,2}:\d{2}(?::\d{2})?(?:\s?[AP]M)?/i)?.[0] ?? formatTime(at)}</time>)}</div>
    </> : <p>{t("В записях нет измеренного баланса мёда.", "These records contain no measured honey balance.")}</p>}
    <figcaption>
      <label>{label} · {i+1}/{samples.length}
        <input aria-label={label} type="range" min={0} max={Math.max(0,samples.length-1)} value={i}
          disabled={samples.length===1} onChange={e=>setPicked(Number(e.target.value))}
          aria-valuetext={formatTime(item.at)+' · '+(item.value===null?t("Нет измерения", "Not measured"):formatAmount(item.value))}/>
      </label>
      <p data-selected-point="" role="status">{formatTime(item.at)} · {item.value===null?t("Нет измерения", "Not measured"):formatAmount(item.value)}</p>
    </figcaption>
  </figure>;
}
