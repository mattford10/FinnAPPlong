'use client';
import { useEffect, useRef } from 'react';
import {createChart, CandlestickSeries, ColorType, type CandlestickData} from 'lightweight-charts';

export default function Candles({bars}: {bars:CandlestickData[]}) {
  const el=useRef<HTMLDivElement>(null);
  useEffect(()=>{
    if(!el.current || !bars.length) return;
    const chart = createChart(el.current,{height:310,autoSize:true,layout:{background:{type:ColorType.Solid,color:'#fff'},textColor:'#66718a'},grid:{vertLines:{color:'#f0f2f7'},horzLines:{color:'#f0f2f7'}}});
    chart.addSeries(CandlestickSeries,{upColor:'#1aa884',downColor:'#df6272',borderVisible:false,wickUpColor:'#1aa884',wickDownColor:'#df6272'}).setData(bars);
    chart.timeScale().fitContent();
    return ()=>chart.remove();
  },[bars]);
  return <div ref={el} />;
}
