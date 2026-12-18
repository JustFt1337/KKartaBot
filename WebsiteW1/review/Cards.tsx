import {Icon} from "../src/ui"
import {Avatar} from "../src/settings"
import {Picture} from "../src/picture"
import {itemKey,cubKeys} from "../src/assets"

// W0.3 fixture values, with one partial profile and one disconnected profile.
export const sampleProfiles = [
 ["Moonberry",10,"Pine Tree Forest","19,62","31,12","00:36:39","#be9eff"],
 ["CloverFox",2,"Clover Field","28,54","12,48","01:46:56","#76d7b1"],
 ["RedVelvet",7,"Pepper Patch","42,17","26,83","01:20:41","#ff949a"],
 ["BlueBirch",3,"Blue Flower Field","6,82","4,52","00:32:53","#8ebcff"],
 ["PandaMint",9,"Статус неизвестен","0","","00:02:11","#efc877"],
 ["NightCub",1,"Отключён","2,24","1,02","03:47:18","#9998a3"]
] as const
export const portrait=(i:number)=>cubKeys[sampleProfiles[i][1]]

// W0.3 workspace.js chart() for the existing sample cards only.
function MiniPlot({i,color}:{i:number;color:string}){
 const points=Array.from({length:38},(_,j)=>{
  const y=j/37+Math.sin(j*.55+i)*.086+Math.cos(j*2.9+i)*.04+Math.sin(j*.21)*.065
  const v=j===0?0:j===37?1:Math.min(1,Math.max(0,y))
  return j*360/37+","+(96-v*86)
 }).join(" ")
 return <div className="plot" aria-hidden="true">
  <svg viewBox="0 0 360 100" preserveAspectRatio="none" width="100%" height="100%">
   <defs><linearGradient id={"plot"+i} x2="0" y2="1">
    <stop stopColor={color} stopOpacity=".24"/><stop offset="1" stopColor={color} stopOpacity="0"/>
   </linearGradient></defs>
   <polygon points={"0,100 "+points+" 360,100"} fill={"url(#plot"+i+")"}/>
   <polyline points={points} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke"/>
  </svg>
 </div>
}
export function SampleCard({pid,name,list}:{pid:string;name:string;list:boolean}){
 const i=Number(pid),[, ,field,balance,rate,duration,color]=sampleProfiles[i]
 return <>
  <div className="line spread">
   <div className="line"><Avatar id={portrait(i)}/><div>
    <h3 id={"account-name-"+pid}>{name}</h3>
    <span id={"account-state-"+pid} className={i>=4?"status off":"status"}>{field}</span>
   </div></div>
   <Icon id="next"/>
  </div>
  <div className="line spread nums"><strong>{balance}{i===4?"":" T"}</strong>
   <span className="rate">{rate?<><Icon id="up"/>{rate} T/ч</>:"—"}</span>
  </div>
  {!list&&(i<4?<MiniPlot i={i} color={color}/>:<div className="plot empty">{i===4?"Нет данных сессии":"Нет активной сессии"}</div>)}
  <div className="line meta" id={"account-readout-"+pid}>
   <Icon id="time"/>{duration}<span className="grow"/>
   {i<4&&[0,1,2].map(j=><Picture key={j} id={itemKey((i+j)%3)} size={24}/>)}
  </div>
 </>
}
