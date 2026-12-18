import {createRoot} from "react-dom/client"
import {useState} from "react"
import {Workspace} from "../src/workspace"
import {Dashboard} from "../src/dashboard"
import {defaults,language,apply} from "../src/ui"
import type {User} from "../src/api"
import media from "../generated/media.json"
import "../../WebsiteW0/style.css"
import "../../WebsiteW0/components.css"
import "../src/design.css"
import {Overview} from "./Overview"

for(const [weight,url] of [["400",media.regular],["700",media.bold]])
  document.fonts.add(new FontFace("Inter","url("+url+")",{weight}))
language("ru")
apply(defaults)
const user:User={username:"demo",display:"Karta Demo",kkid:1,role:"user",email:"",telegram:null,
 avatar:"bee3d:Baby Bee",badges:[],lang:"ru",tz:"Europe/Moscow",bio:"",public:0,state:"active",
 appearance:defaults,devices:[],license:{slots:3,status:"active",ends:null,features:[]},
 profiles:["Moonberry","Clover","Ember"].map((name,i)=>({name,pid:String(i),active:1,roblox:null}))}

function Preview(){
 const [id,select]=useState(sessionStorage.getItem("overview-demo")||"")
 const [profiles,edit]=useState(user.profiles)
 const p=profiles.find(x=>x.pid===id)
 function pick(next:string){
   sessionStorage.setItem("overview-demo",next)
   select(next)
   window.scrollTo(0,0)
 }
 return <Workspace u={user} flow={{} as never}>
 {p?<Overview key={id} profile={p} back={()=>pick("")} rename={name=>edit(profiles.map(x=>x===p?{...p,name}:x))}/>:
 <><div className="demo-label">Демо · тестовые профили</div><Dashboard u={{...user,profiles}} selected="" select={pick}/></>}
 </Workspace>
}
createRoot(document.getElementById("app")!).render(<Preview/>)
