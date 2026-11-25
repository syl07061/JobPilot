import {useEffect,useRef} from 'react'
import type {PointerEvent,ReactNode} from 'react'

/** 仅用于小型概览卡；触屏与减少动态效果模式下保持静止。 */
export default function TiltTile({children,className=''}:{children:ReactNode;className?:string}){
  const node=useRef<HTMLDivElement>(null),frame=useRef(0),active=useRef(false)
  useEffect(()=>()=>cancelAnimationFrame(frame.current),[])
  function move(event:PointerEvent<HTMLDivElement>){
    if(!active.current||frame.current)return
    const rect=event.currentTarget.getBoundingClientRect()
    const x=Math.max(-1,Math.min(1,(event.clientX-rect.left)/rect.width*2-1))
    const y=Math.max(-1,Math.min(1,(event.clientY-rect.top)/rect.height*2-1))
    frame.current=requestAnimationFrame(()=>{
      node.current?.style.setProperty('--tilt-x',`${-y*1.8}deg`)
      node.current?.style.setProperty('--tilt-y',`${x*1.8}deg`)
      frame.current=0
    })
  }
  function reset(){
    active.current=false;cancelAnimationFrame(frame.current);frame.current=0
    node.current?.style.removeProperty('--tilt-x');node.current?.style.removeProperty('--tilt-y')
  }
  return <div ref={node} className={`tilt-tile ${className}`} onPointerEnter={()=>{active.current=matchMedia('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)').matches}} onPointerMove={move} onPointerLeave={reset} onPointerCancel={reset}>{children}</div>
}
