'use client';

import Link from 'next/link';
import { useEffect, useState } from 'react';
import { Activity, ArrowRight, ChartNoAxesCombined, Grid2X2, History, PieChart as PieIcon, Play, Save, Settings2, Sparkles, Trash2 } from 'lucide-react';
import { Cell, Pie, PieChart, ResponsiveContainer, Scatter, ScatterChart, CartesianGrid, XAxis, YAxis, Tooltip } from 'recharts';
import { api, errorText, type Backtest, type Model, type Portfolio, type User } from './api';
import { EquityLines } from './dashboard';
import { colors, money, num, profiles, sample, sectorNames, signed } from './data';
import { Metric } from './research';
import { Button, Card, PageHead, SourceBadge, StockLink } from './ui';

const PROFILE_DETAILS:Record<string,string>={
  Conservative:'Prioritizes stability, dividend income, and lower volatility.',
  Moderate:'Balances growth potential with an allocation across sectors.',
  Aggressive:'Accepts higher volatility for greater modeled growth potential.',
};
const DEFAULT_WEIGHTS='NVDA 30\nMSFT 30\nJPM 20\nXOM 20';
const BENCHMARKS=['S&P 500','Nasdaq','Dow Jones'];
const statLabels={cagr:'CAGR',total:'Total return',drawdown:'Maximum drawdown',sharpe:'Sharpe ratio',volatility:'Annualized volatility'} as const;

function parseWeights(value:string){
  const output:Record<string,number>={};
  for(const line of value.trim().split(/\n+/)){
    const [symbol,weight,...rest]=line.trim().toUpperCase().split(/[\s,:=]+/);
    const number=Number(weight?.replace(/%$/,''));
    if(rest.length||!Number.isFinite(number)||number<=0||number>100||!sample.some(stock=>stock.ticker===symbol))throw new Error('Enter one valid ticker and a weight from 0 to 100 on each line.');
    if(Object.hasOwn(output,symbol))throw new Error(`${symbol} appears more than once.`);
    output[symbol]=number;
  }
  if(!Object.keys(output).length||Object.keys(output).length>30)throw new Error('Enter between one and 30 distinct tickers.');
  return output;
}
function chartSize(width:number,height:number){return {width,height};}
function Heading({title,text,icon:Icon}:{title:string;text?:string;icon:typeof Activity}){
  return <div className="card-head"><div><h2><Icon size={17}/> {title}</h2>{text&&<p>{text}</p>}</div></div>;
}
function ErrorMessage({message}:{message:string}){
  return message?<p className="form-msg error" role="status">{message}</p>:null;
}
function Table({heads,children}:{heads:string[];children:React.ReactNode}){
  return <div className="table-wrap"><table><thead><tr>{heads.map(label=><th key={label}>{label}</th>)}</tr></thead><tbody>{children}</tbody></table></div>;
}
function PortfolioHistory({rows,remove}:{rows:Portfolio[];remove:(id:string)=>void}){
  return rows.length?<Table heads={['Portfolio','Saved','Holdings','Action']}>{rows.map(row=><tr key={row.id}><td>{row.name}</td><td>{row.created_at.slice(0,10)}</td><td>{row.allocation.length}</td><td><Button aria-label={'Delete '+row.name} className="outline" onClick={()=>remove(row.id)}><Trash2 size={14}/></Button></td></tr>)}</Table>:<p className="empty">No saved portfolios.</p>;
}
type RebalanceResult={source:string;changes:{ticker:string;current:number;target:number;change:number;action:string}[]};
export function PortfolioPage({user}:{user:User|null}){
  const [profile,setProfile]=useState('Moderate'),[model,setModel]=useState<Model>(),[error,setError]=useState('');
  const [saved,setSaved]=useState<Portfolio[]>([]),[message,setMessage]=useState(''),[name,setName]=useState(''),[busy,setBusy]=useState(false);
  const [weights,setWeights]=useState(DEFAULT_WEIGHTS),[recommendations,setRecommendations]=useState<RebalanceResult>(),[rebalError,setRebalError]=useState(''),[rebalBusy,setRebalBusy]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();
    setError('');setModel(undefined);setRecommendations(undefined);
    api<Model>('/portfolios/model/'+profile,undefined,'GET',controller.signal).then(setModel).catch(error=>{if(!controller.signal.aborted)setError(errorText(error));});
    return ()=>controller.abort();
  },[profile]);
  useEffect(()=>{
    if(!user){setSaved([]);return;}
    const controller=new AbortController();
    api<Portfolio[]>('/portfolios',undefined,'GET',controller.signal).then(setSaved).catch(error=>{if(!controller.signal.aborted)setMessage(errorText(error));});
    return ()=>controller.abort();
  },[user]);
  async function save(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();
    if(!model)return;
    setMessage('');setBusy(true);
    try {
      const row=await api<Portfolio>('/portfolios',{name,allocation:model.allocation.map(({ticker,weight})=>({ticker,weight}))});
      setSaved(previous=>[row,...previous]);setName('');
    }catch(error){setMessage(errorText(error));}finally{setBusy(false);}
  }
  async function remove(id:string){
    try {await api('/portfolios/'+id,undefined,'DELETE');setSaved(previous=>previous.filter(row=>row.id!==id));}
    catch(error){setMessage(errorText(error));}
  }
  async function rebalance(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();setRebalError('');setRebalBusy(true);
    try{setRecommendations(await api<RebalanceResult>('/portfolios/rebalance',{profile,weights:parseWeights(weights)}));}
    catch(error){setRebalError(errorText(error));}finally{setRebalBusy(false);}
  }
  const sectorData=Object.entries(model?.sectors||{}).map(([name,value])=>({name:sectorNames[name]||name,value}));
  return <>
    <PageHead title="Portfolio Builder" subtitle="Construct and evaluate a portfolio based on your risk tolerance." actions={<Link href="/backtest" className="button outline">Run a backtest <ArrowRight size={14}/></Link>}/>
    <div className="stack">
      <Card><Heading title="Choose a Risk Profile" text={PROFILE_DETAILS[profile]} icon={Settings2}/><div className="section-body profile-options">{profiles.map(option=><Button key={option} className={'outline '+(option===profile?'selected':'')} aria-pressed={option===profile} onClick={()=>setProfile(option)}>{option}</Button>)}</div></Card>
      {!model&&<Card><p className="empty" role="status">{error||'Calculating model allocation…'}</p></Card>}
      {model&&<>
        <div className="metric-grid flush">
          <Metric label="Expected annual return" value={signed(model.expected)} note={model.source}/>
          <Metric label="Risk score" value={model.risk+'/100'} note="Modeled score"/>
          <Metric label="Annualized volatility" value={num(model.volatility)+'%'} note="Estimated"/>
          <Metric label="Positions" value={model.allocation.length} note={`${sectorData.length} sectors`}/>
        </div>
        <div className="detail-grid flush"><Card><Heading title="Projected Growth" text="Expected return compounded annually on $10,000 · Estimated" icon={ChartNoAxesCombined}/><EquityLines data={model.growth} series={['Portfolio']}/></Card>
        <Card><Heading title="Sector Diversification" text="Target allocation weights" icon={PieIcon}/><div className="pie-frame"><ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={chartSize(280,160)}><PieChart>
          <Pie data={sectorData} dataKey="value" nameKey="name" innerRadius="47%" outerRadius="78%" paddingAngle={2} isAnimationActive={false}>{sectorData.map(({name},i)=><Cell key={name} fill={colors[i%colors.length]}/>)}</Pie>
          <Tooltip formatter={value=>num(Number(value))+'%'}/></PieChart></ResponsiveContainer></div>
          <ul className="chart-legend sector-legend">{sectorData.map(({name,value},i)=><li key={name}><i style={{background:colors[i%colors.length]}}/>{name} {num(value)}%</li>)}</ul></Card></div>
        <Card><Heading title="Recommended Allocation" text={model.source} icon={Sparkles}/><Table heads={['Ticker','Sector','Target weight','Expected return','Volatility']}>{model.allocation.map(item=><tr key={item.ticker}><td><StockLink className="company" ticker={item.ticker}><strong>{item.ticker}</strong></StockLink></td><td>{sectorNames[item.sector||'']||item.sector}</td><td>{num(item.weight)}%</td><td>{item.expected==null?'Unavailable':signed(item.expected)}</td><td>{item.volatility==null?'Unavailable':num(item.volatility)+'%'}</td></tr>)}</Table>
          <div className="section-body">
            {user?<form className="form-actions" onSubmit={save}><label htmlFor="portfolio-name" className="sr-only">Portfolio name</label><input id="portfolio-name" className="inline-input" maxLength={100} placeholder="Portfolio name" value={name} onChange={event=>setName(event.target.value)} required/><Button className="primary" disabled={busy}><Save size={14}/> Save portfolio</Button></form>:<Link href="/settings" className="small-link">Sign in to save this allocation <ArrowRight size={13}/></Link>}
            {model.assumptions&&<p className="data-note">The optimizer caps an individual position at {model.assumptions.maxPositionWeight}% and a sector at {model.assumptions.maxSectorWeight}%. Return and correlation assumptions are estimated.</p>}
            <ErrorMessage message={message}/>
          </div></Card>
        <div className="detail-grid flush">
          <Card><Heading title="Risk vs. Return" text="Holding-level model inputs · Estimated" icon={Activity}/><div className="chart-tall"><ResponsiveContainer width="100%" height="100%" minWidth={0} initialDimension={chartSize(400,270)}><ScatterChart margin={{top:10,right:12,bottom:10,left:6}}><CartesianGrid stroke="#ecf0f7"/><XAxis type="number" dataKey="volatility" name="Volatility" unit="%" tick={{fontSize:10}} domain={['auto','auto']}/><YAxis type="number" dataKey="expected" name="Expected return" unit="%" tick={{fontSize:10}} domain={['auto','auto']}/><Tooltip labelFormatter={()=>'Estimated holding inputs'} cursor={{strokeDasharray:'3 3'}}/><Scatter data={model.allocation} fill={colors[0]} isAnimationActive={false}/></ScatterChart></ResponsiveContainer></div></Card>
          <Card><Heading title="Correlation Matrix" text="Model correlations used for risk calculations · Estimated" icon={Grid2X2}/><div className="correlation-table"><Table heads={['Ticker',...model.allocation.map(item=>item.ticker)]}>{model.correlation.map((row,i)=><tr key={model.allocation[i].ticker}><th>{model.allocation[i].ticker}</th>{row.map((value,j)=><td key={j} style={{background:`rgba(106,86,237,${Math.max(.08,value*.23)})`}}>{value.toFixed(2)}</td>)}</tr>)}</Table></div></Card>
        </div>
        <Card><Heading title="Rebalancing Suggestions" text={`Compare existing positions with the ${profile.toLowerCase()} model targets.`} icon={Sparkles}/><div className="section-body"><form onSubmit={rebalance}><label className="form-field">Current positions (ticker and percentage per line)<textarea value={weights} onChange={event=>setWeights(event.target.value)} required/></label><div className="form-actions"><Button className="primary" disabled={rebalBusy}>{rebalBusy?'Comparing positions…':'Compare allocations'}</Button>{recommendations&&<SourceBadge source={recommendations.source}/>}</div><ErrorMessage message={rebalError}/></form></div>
          {recommendations&&<Table heads={['Ticker','Current','Target','Change','Suggested action']}>{recommendations.changes.map(row=><tr key={row.ticker}><td>{row.ticker}</td><td>{num(row.current)}%</td><td>{num(row.target)}%</td><td>{signed(row.change)}</td><td>{row.action}</td></tr>)}</Table>}</Card>
      </>}
      {user&&<Card><Heading title="Portfolio History" text="Saved allocations in your account" icon={History}/><PortfolioHistory rows={saved} remove={remove}/></Card>}
    </div>
  </>;
}
type SavedBacktest=Backtest & {id?:string;created_at?:string;selection?:string};
export function BacktestPage({user}:{user:User|null}){
  const [profile,setProfile]=useState('Moderate'),[source,setSource]=useState('sample'),[frequency,setFrequency]=useState('quarterly');
  const [start,setStart]=useState('2021-01-01'),[end,setEnd]=useState('2025-12-31'),[initial,setInitial]=useState('10000'),[fee,setFee]=useState('5'),[riskFree,setRiskFree]=useState('2');
  const [weights,setWeights]=useState(DEFAULT_WEIGHTS),[benchmarks,setBenchmarks]=useState(BENCHMARKS),[result,setResult]=useState<SavedBacktest>(),[saved,setSaved]=useState<SavedBacktest[]>([]),[portfolios,setPortfolios]=useState<Portfolio[]>([]),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [savedId,setSavedId]=useState('');
  useEffect(()=>{
    if(!user){setPortfolios([]);setSaved([]);return;}
    const controller=new AbortController();
    api<Portfolio[]>('/portfolios',undefined,'GET',controller.signal).then(setPortfolios).catch(()=>{});
    api<SavedBacktest[]>('/backtests',undefined,'GET',controller.signal).then(setSaved).catch(()=>{});
    return ()=>controller.abort();
  },[user]);
  async function run(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();setError('');setBusy(true);
    try{
      const current=portfolios.find(row=>row.id===savedId);
      const custom=profile==='Custom'?parseWeights(weights):profile==='Saved'&&current?Object.fromEntries(current.allocation.map(row=>[row.ticker,row.weight])):null;
      if(profile==='Saved'&&!custom)throw new Error('Select a saved portfolio.');
      const data=await api<SavedBacktest>('/backtests',{start,end,initial:Number(initial),frequency,fee_bps:Number(fee),risk_free:Number(riskFree)/100,
        source,benchmarks,...(custom?{weights:custom}:{profile})});
      setResult(data);
      if(data.id)setSaved(previous=>[data,...previous.filter(row=>row.id!==data.id)].slice(0,10));
    }catch(error){setError(errorText(error));}finally{setBusy(false);}
  }
  const today=new Date().toISOString().slice(0,10);
  const series=Object.keys(result?.stats||{});
  return <>
    <PageHead title="Portfolio Backtesting" subtitle="Simulate fixed portfolio allocations and compare them with benchmark ETFs."/>
    <div className="stack">
      <Card><Heading title="Backtest Configuration" text="The allocation is fixed at the start and rebalanced on the selected schedule." icon={Settings2}/><div className="section-body"><form onSubmit={run}>
        <div className="form-grid">
          <label className="form-field">Portfolio<select value={profile} onChange={event=>setProfile(event.target.value)}>{[...profiles,'Custom',...(portfolios.length?['Saved']:[])].map(option=><option key={option}>{option}</option>)}</select></label>
          <label className="form-field">Start date<input type="date" value={start} min="2000-01-01" max={end||today} onChange={event=>setStart(event.target.value)} required/></label>
          <label className="form-field">End date<input type="date" value={end} min={start||'2000-01-01'} max={today} onChange={event=>setEnd(event.target.value)} required/></label>
          <label className="form-field">Starting investment (USD)<input type="number" value={initial} min="100" max="1000000000" step="0.01" onChange={event=>setInitial(event.target.value)} required/></label>
          <label className="form-field">Rebalance frequency<select value={frequency} onChange={event=>setFrequency(event.target.value)}><option value="none">Buy and hold</option><option value="monthly">Monthly</option><option value="quarterly">Quarterly</option></select></label>
          <label className="form-field">Market history<select value={source} onChange={event=>setSource(event.target.value)}><option value="sample">Sample · Synthetic</option><option value="yahoo">Yahoo Finance · Adjusted close</option></select></label>
          <label className="form-field">Trading fee (basis points)<input type="number" min="0" max="250" step="0.1" value={fee} onChange={event=>setFee(event.target.value)} required/></label>
          <label className="form-field">Annual risk-free rate (%)<input type="number" min="-10" max="30" step="0.1" value={riskFree} onChange={event=>setRiskFree(event.target.value)} required/></label>
          {profile==='Saved'&&<label className="form-field">Saved portfolio<select required value={savedId} onChange={event=>setSavedId(event.target.value)}><option value="">Choose a portfolio</option>{portfolios.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label>}
        </div>
        {profile==='Custom'&&<label className="form-field custom-positions">Positions (ticker and percentage per line)<textarea value={weights} onChange={event=>setWeights(event.target.value)} required/></label>}
        <fieldset className="benchmark-select"><legend>Benchmarks</legend>{BENCHMARKS.map(option=><label key={option}><input type="checkbox" checked={benchmarks.includes(option)} onChange={()=>setBenchmarks(previous=>previous.includes(option)?previous.filter(item=>item!==option):[...previous,option])}/>{option}</label>)}</fieldset>
        <div className="form-actions"><Button className="primary" disabled={busy}><Play size={14}/>{busy?'Running simulation…':'Run backtest'}</Button></div><ErrorMessage message={error}/></form></div></Card>
      {result&&<>
        <Card><div className="card-head"><div><h2><ChartNoAxesCombined size={17}/> Equity Curve</h2><p>{result.start} to {result.end} · {result.observations} aligned sessions</p></div><SourceBadge source={result.source}/></div><EquityLines data={result.curve} series={series}/><ul className="chart-legend curve-legend">{series.map((name,i)=><li key={name}><i style={{background:['#6656ef','#21a587','#5794db','#e48d58'][i%4]}}/>{name}</li>)}</ul></Card>
        <Card><Heading title="Performance Metrics" text={result.selection||'Fixed allocation'} icon={Activity}/><Table heads={['Measure',...series]}>{Object.entries(statLabels).map(([key,label])=><tr key={key}><td>{label}</td>{series.map(name=>{const value=result.stats[name][key as keyof typeof statLabels];return <td key={name}>{value==null?'Unavailable':key==='sharpe'?num(value):signed(value)}</td>;})}</tr>)}</Table><div className="section-body"><p className="data-note">Benchmark ETF proxies include SPY (S&P 500), ONEQ (Nasdaq Composite), and DIA (Dow Jones). Fixed holdings can carry survivorship and selection bias. Historical returns do not predict future performance.</p>{result.assumptions&&<p className="data-note">{result.assumptions.rebalances} rebalances · {money(result.assumptions.feesPaid)} in simulated trading fees</p>}{result.warnings?.map(warning=><p key={warning} className="data-note">{warning}</p>)}</div></Card>
        <Card><Heading title="Annual Returns" icon={History}/><Table heads={['Year',...series]}>{Object.entries(result.annual).reverse().map(([year,values])=><tr key={year}><td>{year}</td>{series.map(name=><td key={name} className={values[name]>=0?'positive':'negative'}>{values[name]==null?'Unavailable':signed(values[name])}</td>)}</tr>)}</Table></Card>
      </>}
      {user&&<Card><Heading title="Backtest History" text="The most recent simulations in your account" icon={History}/>{saved.length?<Table heads={['Portfolio','Period','Source','Portfolio return','Action']}>{saved.map((row,i)=><tr key={row.id||i}><td>{row.selection||'Portfolio'}</td><td>{row.start} – {row.end}</td><td>{row.source}</td><td>{row.stats.Portfolio?.total!=null?signed(row.stats.Portfolio.total):'Unavailable'}</td><td><Button className="outline" onClick={()=>setResult(row)}>View results</Button></td></tr>)}</Table>:<p className="empty">Run a backtest to save it here.</p>}</Card>}
    </div>
  </>;
}
