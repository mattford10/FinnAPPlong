'use client';
import Link from 'next/link';
import { Activity, ArrowDown, ArrowDownRight, ArrowRight, ArrowUpRight, ChartNoAxesCombined, ChevronLeft, ChevronRight, Filter, Grid2X2, Search, Star, TrendingUp } from 'lucide-react';
import { Area, AreaChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import {useState} from 'react';
import { Button, Card, StockLink } from './ui';
import {capText,equity,heatChanges,heatTiles,indices,money,names,num,sectorNames,sectors,signed,type Stock} from './data';

export function Spark({points,color}: {points:number[];color:string}) {
  return <svg viewBox="0 0 78 28" className="spark" aria-hidden="true"><polyline points={points.map((p,i)=>`${i*7},${p+3}`).join(' ')} stroke={color} strokeWidth="1.7" fill="none" strokeLinejoin="round" strokeLinecap="round" /></svg>;
}
export function TickerMark({ticker}: {ticker:string}) {
  const marks:Record<string,[string,string]>={NVDA:['#e9f5df','#5e9c26'],MSFT:['#eaf3ff','#2587db'],AAPL:['#edf0f5','#394354'],AVGO:['#fdecef','#dc3b56'],META:['#eaf1ff','#2768ed'],AMZN:['#fff3e2','#c7760d'],GOOGL:['#e8f3fb','#3376ed']};
  const [background,color]=marks[ticker]||['#eeeaff','#6254df'];
  return <span className="ticker-mark" style={{background,color}}>{ticker==='MSFT'?<Grid2X2 size={15}/>:ticker==='NVDA'?<Activity size={17}/>:ticker==='META'?<span className="infinity">∞</span>:ticker.slice(0,1)}</span>;
}
export function IndexCards({market}: {market?:typeof indices}) {
  return <div className="indices">{(market||indices).map(index=><Card className="index-card" key={index.symbol}>
    <div className="index-top"><span>{index.name}</span><span className="index-symbol">{index.symbol}</span></div>
    <div className="index-value">{num(index.value)}</div>
    <div className="index-bottom"><span className={index.change>=0?'positive':'negative'}>{index.change>=0?<ArrowUpRight size={14}/>:<ArrowDownRight size={14}/>} {signed(index.change)}</span><span>{market?'last session':'Sample'}</span></div>
    <Spark points={index.points} color={index.change>=0?'#119676':'#e06979'}/>
  </Card>)}</div>;
}
const periods=['1M','3M','6M','1Y','ALL'];
export function PortfolioChart() {
  const [period,setPeriod]=useState('1Y');
  const start=({ '1M':43,'3M':35,'6M':23,'1Y':0,'ALL':0 })[period]||0;
  const data=equity.slice(start).map((value,i)=>{const position=i+start;const date=new Date(Date.UTC(2025,position/4,1+position%4*7));return {date:date.toISOString().slice(0,10), label:date.toLocaleString('en-US',{month:'short',timeZone:'UTC'}),value, benchmark:Math.round(9990+(value-10000)*.53+Math.sin(position*.43)*59)};});
  const ticks=data.filter((_,i)=>i%Math.ceil(data.length/8)===0).map(x=>x.date);
  const gain=(data.at(-1)!.value/data[0].value-1)*100;
  return <Card className="performance">
    <div className="card-head"><div><h2><ChartNoAxesCombined size={18}/> Portfolio Performance</h2><p>Model portfolio vs. S&P 500 · Sample</p></div><div className="segments">{periods.map(p=><button key={p} className={p===period?'selected':''} onClick={()=>setPeriod(p)}>{p}</button>)}</div></div>
    <div className="performance-value">{money(data.at(-1)!.value)} <span className="gain"><ArrowUpRight size={13}/>{signed(gain)}</span></div>
    <div className="chart-frame"><ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={{width:650,height:176}}><AreaChart data={data} margin={{left:0,right:9,top:8,bottom:0}}>
      <defs><linearGradient id="equityFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#6e5bf5" stopOpacity={.23}/><stop offset="100%" stopColor="#6e5bf5" stopOpacity={.025}/></linearGradient></defs>
      <CartesianGrid vertical={false} stroke="#edf0f6" strokeDasharray="4 4"/>
      <XAxis dataKey="date" ticks={ticks} tickFormatter={x=>new Date(x+'T00:00:00Z').toLocaleString('en-US',{month:'short',...(start?{day:'numeric'}:{}),timeZone:'UTC'})} tickLine={false} axisLine={false} tickMargin={9} tick={{fill:'#78839b',fontSize:11}}/>
      <YAxis width={45} domain={[9500,12500]} ticks={[9500,10500,11500,12500]} tickFormatter={x=>`$${x/1000}k`} tickLine={false} axisLine={false} tick={{fill:'#78839b',fontSize:11}}/>
      <Tooltip formatter={(v)=>money(Number(v))} contentStyle={{borderRadius:10,borderColor:'#e4e8f1',fontSize:12}}/>
      <Area dataKey="benchmark" name="S&P 500" type="monotone" stroke="#9aabc8" strokeWidth={1.7} strokeDasharray="5 4" fill="transparent" isAnimationActive={false}/>
      <Area dataKey="value" name="Model portfolio" type="monotone" stroke="#6755f0" strokeWidth={2.4} fill="url(#equityFill)" isAnimationActive={false}/>
    </AreaChart></ResponsiveContainer></div>
    <div className="legend"><span><i/> Model portfolio</span><span><i/> S&P 500</span></div>
  </Card>;
}
export function Heatmap({stocks}: {stocks:Stock[]}) {
  const [mode,setMode]=useState('1D');
  const observed=new Map(stocks.filter(stock=>stock.source!=='Sample'&&!stock.stale).map(stock=>[stock.ticker,stock.change]));
  const live=heatTiles.some(row=>row.some(ticker=>observed.has(ticker)));
  const groups=['Technology','Consumer Disc.','Communication','Financials','Healthcare','Energy','Consumer Staples'];
  const rows=[heatTiles[0], [...heatTiles[1],...heatTiles[2]], [...heatTiles[3],...heatTiles[4]], [...heatTiles[5],...heatTiles[6]]];
  return <Card className="heatmap"><div className="card-head"><div><h2><Grid2X2 size={17}/> Market Heat Map</h2><p>Large-cap performance by sector · {live?'Yahoo Finance':'Sample'}</p></div>{live?<span className="badge live">1D</span>:<select className="compact" aria-label="Heat map range" value={mode} onChange={e=>setMode(e.target.value)}><option>1D</option><option>1W</option><option>1M</option></select>}</div>
    <div className="heat-grid">{rows.map((row,i)=><div className={'heat-row row-'+i} key={i}>{row.map((ticker,j)=>{
      const change=live?observed.get(ticker):heatChanges[ticker]*(mode==='1D'?1:mode==='1W'?2.2:4.1);
      const group= i===0?0:i===1?(j<2?1:2):i===2?(j<3?3:4):j<2?5:6;
      if(change===undefined)return <StockLink key={ticker} className="heat-missing" ticker={ticker} title={groups[group]+' · Current data unavailable'}><strong>{ticker}</strong><span>—</span></StockLink>;
      const green=change>0;const quality=Math.abs(change);
      const bg=green?(quality>1.7?'#a3e2c7':quality>1?'#bbebd6':quality>.6?'#d3f1e3':'#e2f4e9'):(quality>1?'#f4c4cb':'#fae0e4');
      return <StockLink key={ticker} ticker={ticker} title={groups[group]} style={{background:bg,color:green?'#0b674b':'#9e3e52'}}><strong>{ticker}</strong><span>{signed(change)}</span></StockLink>;
    })}</div>)}</div>
    <div className="heat-legend"><span>−3%</span><i/><span>0%</span><i/><span>+3%</span></div>
  </Card>;
}
export function Rankings({stocks,mini=false,screen=false,topScope=false,watch,watchReady=true,toggle}: {stocks:Stock[];mini?:boolean;screen?:boolean;topScope?:boolean;watch:string[];watchReady?:boolean;toggle:(ticker:string)=>void}) {
  const mixed=stocks.some(stock=>stock.source!=='Sample')&&stocks.some(stock=>stock.source==='Sample');
  const [q,setQ]=useState(''),[sector,setSector]=useState(''),[rating,setRating]=useState(''),[min,setMin]=useState(0),[page,setPage]=useState(0),[sort,setSort]=useState('rank'),[desc,setDesc]=useState(false),[prompt,setPrompt]=useState('');
  const list=(topScope?stocks.slice(0,25):stocks).filter(s=>(!q||`${s.ticker} ${s.name}`.toLowerCase().includes(q.toLowerCase()))&&(!sector||s.sector===sector)&&(!rating||s.rating===rating)&&s.score>=min).sort((a,b)=>{const direction=desc?-1:1;return direction*(sort==='price'?a.price-b.price:sort==='change'?a.change-b.change:sort==='score'?a.score-b.score:a.rank-b.rank);});
  const limit=mini?5:15;
  const changeSort=(v:string)=>{setSort(v);setDesc(sort===v?!desc:v!=='rank');setPage(0);};
  return <Card className="rankings"><div className="card-head"><div><h2><TrendingUp size={19}/> {(mini||topScope)?'Top 25 Ranked Stocks':screen?'AI Stock Screener':'Stock Rankings'}</h2><p>{mini?'Highest-scoring companies in the EquityLens universe':'Explore and compare companies across the equity universe'}</p></div>{mini&&<Link className="button outline" href="/rankings?scope=top25">View all rankings <ArrowRight size={15}/></Link>}</div>
    {screen&&<form className="filter-row" onSubmit={e=>{e.preventDefault();const p=prompt.toLowerCase();setSector(sectors.find(s=>p.includes(s.toLowerCase())||p.includes((sectorNames[s]||s).toLowerCase()))||'');setRating(/\bbuys?\b/.test(p)?'Buy':/\bsells?\b/.test(p)?'Sell':/\bholds?\b/.test(p)?'Hold':'');setMin(Math.min(100,Number(p.match(/(?:above|over|at least|score)\s+(\d{1,3})/)?.[1]||0)));setPage(0);}}><input className="wide" value={prompt} onChange={e=>setPrompt(e.target.value)} placeholder="Try “technology buys with score above 85”" aria-label="Natural language screen"/><Button className="primary">Apply AI filters</Button></form>}
    {!mini&&<div className="filter-row"><label className="search-field"><Search size={16}/><input placeholder="Search stocks…" value={q} onChange={e=>{setQ(e.target.value);setPage(0);}}/></label><select aria-label="Sector" value={sector} onChange={e=>{setSector(e.target.value);setPage(0);}}><option value="">All sectors</option>{sectors.map(s=><option key={s}>{s}</option>)}</select><select aria-label="Rating" value={rating} onChange={e=>{setRating(e.target.value);setPage(0);}}><option value="">All ratings</option>{['Buy','Hold','Sell'].map(s=><option key={s}>{s}</option>)}</select><label className="min-score"><Filter size={14}/> Min score <input aria-label="Minimum score" type="number" min="0" max="100" value={min} onChange={e=>{setMin(Math.max(0,Math.min(100,Number(e.target.value))));setPage(0);}}/></label></div>}
    <div className="table-wrap"><table><thead><tr><th><button onClick={()=>changeSort('rank')}>Rank <ArrowDown size={12}/></button></th><th>Company</th><th>Sector</th><th><button onClick={()=>changeSort('price')}>Price</button></th><th><button onClick={()=>changeSort('change')}>Change</button></th><th>Market Cap</th><th><button onClick={()=>changeSort('score')}>AI Score</button></th><th>Rating</th><th><span className="sr-only">Watchlist</span></th></tr></thead><tbody>
      {list.slice(page*limit,page*limit+limit).map(s=><tr key={s.ticker}><td className="rank-num">{mixed&&s.source==='Sample'?'—':String(s.rank).padStart(2,'0')}{s.source==='Sample'&&<small className="table-source">Sample</small>}</td><td><StockLink className="company" ticker={s.ticker}><TickerMark ticker={s.ticker}/><span><strong>{s.ticker}</strong><small>{names[s.ticker]||s.name}</small></span></StockLink></td><td>{sectorNames[s.sector]||s.sector}</td><td className="numeric">{money(s.price)}</td><td className={s.change>=0?'positive text-change':'negative text-change'}>{signed(s.change)}</td><td className="numeric">{capText(s.cap)}{s.capEstimated&&<small className="table-source">Estimated</small>}</td><td><span className="score" title={s.coverage==null?undefined:`${s.coverage}% factor coverage`}>{s.score}<i><b style={{width:s.score+'%'}}/></i></span></td><td><span className={'rating '+s.rating.toLowerCase()} title={s.ratingProvisional?'Provisional rating due to missing factors':undefined}>{s.rating}</span>{s.ratingProvisional&&<small className="table-source">Provisional</small>}</td><td><button className={'icon-btn star '+(watch.includes(s.ticker)?'active':'')} disabled={!watchReady} aria-pressed={watch.includes(s.ticker)} aria-label={(watch.includes(s.ticker)?'Remove ':'Watch ')+s.ticker} onClick={()=>toggle(s.ticker)}><Star size={17}/></button></td></tr>)}
    </tbody></table>{!list.length&&<p className="empty">No stocks match your filters.</p>}</div>
    {!mini&&<div className="pagination"><span>{list.length?startRange(page,limit,list.length):'0 companies'}</span><div><Button className="outline" disabled={page===0} onClick={()=>setPage(page-1)} aria-label="Previous page"><ChevronLeft size={16}/></Button><Button className="outline" disabled={(page+1)*limit>=list.length} onClick={()=>setPage(page+1)} aria-label="Next page"><ChevronRight size={16}/></Button></div></div>}
  </Card>;
}
function startRange(page:number, limit:number, count:number){return `${page*limit+1}–${Math.min((page+1)*limit,count)} of ${count} companies`;}

export function EquityLines({data,series}: {data:Record<string,string|number>[];series:string[]}) {
  return <div className="chart-tall"><ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={{width:600,height:270}}><LineChart data={data} margin={{top:12,right:15,bottom:8,left:12}}><CartesianGrid stroke="#edf0f6" vertical={false}/><XAxis dataKey="date" tickLine={false} minTickGap={35} tick={{fontSize:11}}/><YAxis width={59} tickLine={false} tickFormatter={v=>'$'+num(v)} tick={{fontSize:11}} domain={['auto','auto']}/><Tooltip formatter={v=>money(Number(v))}/>{series.map((s,i)=><Line key={s} dataKey={s} stroke={['#6656ef','#21a587','#5794db','#e48d58'][i%4]} dot={false} strokeWidth={2} isAnimationActive={false}/>)}</LineChart></ResponsiveContainer></div>;
}
