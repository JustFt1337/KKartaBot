// Original vector placeholders. No private art or external URLs.
import {imageFor} from "../src/assets"
const shapes:Record<string,string>={
 star:"M20 2 25 14 38 15 28 24 31 37 20 30 9 37 12 24 2 15 15 14Z",
 moon:"M28 4A17 17 0 1 0 36 28A15 15 0 0 1 28 4",
 cog:"M16 2h8l1 6 6-3 5 7-5 5 7 3-2 8-7-1-1 7-8 3-4-7-6 3-6-7 5-6-6-5 4-7 7 2Z M20 13a7 7 0 1 0 .1 0",
 ant:"M16 9 10 2l2 9-9 4 9-1 4 5-12 2 11 2L5 34l11-6Q20 44 24 28l11 6-10-11 11-2-12-2 4-5 9 1-9-4 2-9-6 7Q20 6 16 9",
 shell:"M3 30Q-3 2 21 3Q40 4 37 23L32 32H3M12 28Q2 11 20 9Q35 10 30 23Q22 32 16 22Q14 15 23 16L21 21Q26 19 24 15Q13 10 12 20Z",
 beetle:"M11 3 19 11 29 3 26 12Q42 29 22 37L20 16 18 37Q-2 29 14 12Z",
 leaf:"M3 31Q4 6 37 4Q36 35 10 35L29 12Z",
 clover:"M19 18C-3 2 23 -4 20 16C34 -5 47 20 23 20C48 29 23 45 21 24L16 38H12L18 24C-2 44 -4 13 19 18",
 spider:"M16 10 10 2 13 13 3 8 12 18 1 22 13 23 4 36 16 27Q20 39 24 27L36 36 27 23 39 22 28 18 37 8 27 13 30 2 24 10Z",
 clip:"M8 30 26 5Q39 0 36 14L19 36Q0 42 3 24L19 4 23 7 7 27Q7 38 16 32L32 12Q34 7 28 9L12 32Z",
 cap:"M3 21 8 10 27 7 36 15 38 24 11 32 3 28Z",
 band:"M2 14 34 6 39 26 7 34Z",
 ticket:"M2 10H38V17Q31 20 38 23V30H2V23Q9 20 2 17Z",
 drop:"M20 2Q48 34 20 37Q-8 34 20 2",
 gem:"M3 14 11 4H29L37 14 20 36Z",
 seed:"M7 32Q1 14 34 4Q36 36 7 32",
}
export function Art({kind,color,size=36,id=""}:{kind:string;color:string;size?:number;id?:string}){
 const url=id&&imageFor(id)
 if(url)return <img alt="" src={url} width={size} height={size}/>
 const ink="#181727",light="#ffffff"
 return <svg aria-hidden width={size} height={size} viewBox="0 0 40 40" fill={color}>
 {kind==="pot"?<>
 <path d="M5 12H35L31 34Q20 40 9 34Z"/><path d="M27 14 25 36 31 34 35 14" fill={ink} opacity=".32"/>
 <rect x="2" y="7" width="36" height="10" rx="4"/><ellipse cx="20" cy="8" rx="17" ry="5" fill={light} opacity=".46"/><ellipse cx="20" cy="8" rx="14" ry="3" fill="#402c31"/>
 <path d="M9 19 20 29 31 19 30 24 20 33 10 24" fill="#ffe5ab"/></>:
 kind==="bear"||kind==="bee"?<>
 {kind==="bear"?[9,31].map(x=><circle key={x} cx={x} cy="10" r="7" stroke={ink} strokeWidth="2"/>):<path d="M5 10 1 1 15 7 29 5 39 1 34 13" fill="#c6e8fa"/>}
 <rect x="4" y="8" width="32" height="27" rx={kind==="bee"?5:11}/><path d="M6 27Q20 35 34 27L31 33Q20 39 9 33" fill={ink} opacity=".25"/>
 <ellipse cx="20" cy="26" rx="8" ry="6" fill="#ffe9d1"/>
 <path stroke={ink} strokeWidth="4" strokeLinecap="round" d="M12 18v2M28 18v2M18 25h4"/>{kind==="bee"&&<path stroke={ink} strokeWidth="3" d="M5 12H35"/>}</>:
 kind==="jar"?<>
 <path d="M12 7H28V13L34 18V33L28 37H12L6 33V18L12 13Z" stroke="#d7dded" strokeWidth="2"/>
 <rect x="10" y="3" width="20" height="6" rx="2" fill="#d2cddd"/><path d="M10 19 16 14V30L10 32" fill={light} opacity=".38"/><path d={shapes.star} transform="translate(12 17) scale(.43)" fill="#fff3ac"/></>:
 kind==="mushroom"?<><path d="M14 18H26L28 36H12" fill="#ffe6cb"/><path d="M2 24Q4 -14 38 17L36 23Z"/><circle cx="14" cy="14" r="4" fill="white"/><circle cx="26" cy="12" r="3" fill="white"/></>:
 kind==="pine"?<><path d="M20 17 6 4 17 7 20 0 23 7 34 3Z" fill="#8ecc77"/><rect x="8" y="11" width="24" height="27" rx="10"/><path d="M10 17 26 34M19 13 31 26M30 17 14 34M20 13 9 26" stroke="#ad6619" strokeWidth="2"/></>:
 kind==="enzyme"?[0,1].map(i=><g key={i} transform={'translate('+(14+11*i)+' '+(16+8*i)+') rotate(-35)'}><ellipse rx="15" ry="9" fill={i?color:"#bef0d9"} stroke="#242432"/><ellipse rx="10" ry="5" fill="none" stroke="#fff" strokeWidth="2" opacity=".8"/></g>):
 <><path d={shapes[kind]} fillRule="evenodd"/><path d={shapes[kind]} transform="translate(5 4) scale(.66)" fill="white" opacity=".26" fillRule="evenodd"/></>}
 </svg>
}
