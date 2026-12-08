'use client';

import Link from 'next/link';
import dynamic from 'next/dynamic';
import { useEffect, useState } from 'react';
import { Activity, ArrowLeft, BarChart3, Bell, CalendarDays, ChartCandlestick, ExternalLink, Landmark, LockKeyhole, Newspaper, Sparkles, Star, Trash2, TrendingUp } from 'lucide-react';
import type { CandlestickData } from 'lightweight-charts';
import { api, errorText, waitForWatchlist, type Alert, type CalendarEvent, type News, type User } from './api';

import { TickerMark } from './dashboard';
import { capText, money, num, signed, type Stock } from './data';
import { Button, Card, PageHead, SourceBadge, StockLink } from './ui';

const Candles=dynamic(()=>import('./candles'),{ssr:false,loading:()=> <p className="empty">Loading chart…</p>});

type Detail = {
  stock:Stock; bars:CandlestickData[];
  financials:Record<string,Record<string,Record<string,number>>>;
  earnings:{date:string;actual:number|null;estimate:number|null;surprise:number|null}[];
  dividends:{date:string;amount:number}[];
  analysts:Record<string,string|number|null>[];
  technicals:Record<string,number|null>;
  valuation:Record<string,number|null>;
  summary:string;strengths:string[];weaknesses:string[];outlook:string;estimated:string[];source:string;
};
const names:Record<string,string>={
  revenueGrowth:'Revenue growth',earningsGrowth:'Earnings growth',profitMargins:'Profit margin',fcfYield:'Free cash flow yield',
  returnOnEquity:'Return on equity',debtToEquity:'Debt-to-equity',trailingPE:'Trailing P/E',priceToSalesTrailing12Months:'Price-to-sales',
  enterpriseToEbitda:'EV/EBITDA',momentum:'Six-month momentum',technical:'20-session trend',volatility:'Annualized volatility',sharpe:'Sharpe ratio',
  recommendationMean:'Analyst consensus',dividendYield:'Dividend yield',sma20:'20-session moving average',sma50:'50-session moving average',
  rsi14:'RSI (14 sessions)',historicalReturn:'Historical adjusted return',freeCashflow:'Free cash flow',
};
const percentMetrics=new Set(['revenueGrowth','earningsGrowth','profitMargins','fcfYield','returnOnEquity','momentum','technical','volatility','historicalReturn','dividendYield']);
const multiples=new Set(['trailingPE','priceToSalesTrailing12Months','enterpriseToEbitda']);
const valuationFields=['trailingPE','priceToSalesTrailing12Months','enterpriseToEbitda','revenueGrowth','earningsGrowth','profitMargins','fcfYield','returnOnEquity','debtToEquity','dividendYield'];
function metricText(key:string,value:number|null|undefined){
  if(value==null)return 'Unavailable';
  if(multiples.has(key))return num(value)+'×';
  if(percentMetrics.has(key))return signed(value*100);
  if(key==='debtToEquity')return num(value)+'%';
  if(key==='sma20'||key==='sma50'||key==='freeCashflow')return money(value);
  return num(value);
}
function Empty({children}:{children:React.ReactNode}){return <p className="empty">{children}</p>;}
function Rows({headers,rows}:{headers:string[];rows:React.ReactNode[][]}){
  if(!rows.length)return <Empty>No observations are available.</Empty>;
  return <div className="table-wrap"><table><thead><tr>{headers.map(key=><th key={key}>{key}</th>)}</tr></thead><tbody>{rows.map((row,i)=><tr key={i}>{row.map((value,j)=><td key={j}>{value}</td>)}</tr>)}</tbody></table></div>;
}
type RatioEvaluation = {
  sector:string; asOf:string|null; stale:boolean;
  ratios:{key:string; name:string; group:string; unit:'percent'|'multiple'; value:number|null; median:number|null;
    peerCount:number; comparison:string; source:string; note:string}[];
};
function ratioText(value:number,unit:'percent'|'multiple'){
  return unit==='percent'?num(value*100)+'%':num(value)+'×';
}
function RatiosPanel({evaluation,error}:{evaluation?:RatioEvaluation;error:string}){
  if(!evaluation)return <Card><Empty>{error||'Loading financial ratios…'}</Empty></Card>;
  const groups=[...new Set(evaluation.ratios.map(row=>row.group))];
  return <Card>
    <div className="card-head"><div><h2><Activity size={17}/> Financial Ratio Evaluation</h2>
      <p>{evaluation.sector} peers{evaluation.asOf?' · Fundamentals retrieved '+evaluation.asOf.slice(0,10):''}{evaluation.stale?' · Stale fundamentals':''}</p></div></div>
    <div className="section-body">
      {groups.map(group=><section className="ratio-group" key={group}>
        <h3>{group}</h3><dl className="ratio-grid">
          {evaluation.ratios.filter(row=>row.group===group).map(row=><div className="ratio-entry" key={row.key}>
            <dt>{row.name}</dt>
            <dd className="ratio-value">{row.value===null?'Unavailable':ratioText(row.value,row.unit)} <small>{row.value===null?null:row.source}</small></dd>
            {(row.value!==null||row.median!==null)&&<dd className="ratio-comparison">
              {row.value===null?'':row.comparison}{row.median===null?'':`${row.value===null?'':' · '}${ratioText(row.median,row.unit)} median (${row.peerCount} peers)`}
            </dd>}
            <dd>{row.note}</dd>
          </div>)}
        </dl>
      </section>)}
      <p className="muted ratio-method">Medians use at least five other tracked companies in the same sector with usable values from the same source.</p>
    </div>
  </Card>;
}
export function StockPage({stock,watched,watchReady,toggle}:{stock:Stock;watched:boolean;watchReady:boolean;toggle:()=>void}){
  const [detail,setDetail]=useState<Detail>(),[error,setError]=useState(''),[tab,setTab]=useState('Ratios'),[range,setRange]=useState('1Y');
  const [evaluation,setEvaluation]=useState<RatioEvaluation>(),[ratioError,setRatioError]=useState('');
  const needsDetail=tab!=='Ratios';
  useEffect(()=>{
    const controller=new AbortController();
    api<RatioEvaluation>('/stocks/'+stock.ticker+'/ratios',undefined,'GET',controller.signal).then(setEvaluation).catch(error=>{
      if(!controller.signal.aborted)setRatioError(errorText(error));
    });
    return ()=>controller.abort();
  },[stock.ticker]);
  useEffect(()=>{
    if(!needsDetail||detail)return;
    const controller=new AbortController();
    api<Detail>('/stocks/'+stock.ticker,undefined,'GET',controller.signal).then(result=>{
      setError('');
      setDetail(result);
    }).catch(error=>{if(!controller.signal.aborted)setError(errorText(error));});
    return ()=>controller.abort();
  },[stock.ticker,needsDetail,detail]);
  const actual=detail?.stock||stock;
  const bars=detail?.bars.slice(range==='1M'?-22:range==='3M'?-65:range==='6M'?-130:0);
  return <>
    <Link href="/rankings" className="button outline stock-back"><ArrowLeft size={15} aria-hidden="true"/> Back to rankings</Link>
    <PageHead title={actual.ticker+' · '+actual.name} subtitle={[actual.sector,actual.industry,actual.asOf&&`Close as of ${actual.asOf}${actual.stale?' (stale)':''}`].filter(Boolean).join(' · ')} actions={<><SourceBadge source={detail?.source||actual.source}/><Button className={watched?'primary':'outline'} onClick={toggle} disabled={!watchReady} aria-pressed={watched}><Star size={14}/> {watched?'Watching':'Add to watchlist'}</Button></>}/>
    <div className="metric-grid">
      <Metric label="Price" value={money(actual.price)} note={signed(actual.change)}/>
      <Metric label="AI score" value={actual.score+'/100'} note={actual.source==='Sample'?'Sample score':'Composite factor score'}/>
      <Metric label="Model rating" value={actual.rating} note={actual.ratingProvisional?"Provisional research signal":"Research signal"}/>
      <Metric label="Market cap" value={capText(actual.cap)} note={actual.source==='Sample'?'Sample market cap':actual.capEstimated?'Estimated':undefined}/>
    </div>
    <div className="tabs" aria-label="Stock research sections">{['Ratios','Overview','Financials','Valuation','Earnings','Dividends','Analysts','Technicals'].map(item=><Button key={item} className={tab===item?'selected':'outline'} aria-pressed={tab===item} onClick={()=>setTab(item)}>{item}</Button>)}</div>
    {tab==='Ratios'&&<RatiosPanel evaluation={evaluation} error={ratioError}/>}
    {needsDetail&&error&&<p className="form-msg error" role="status">{error}</p>}
    {needsDetail&&!detail&&tab!=='Overview'&&<Card><Empty>{error?'Stock research is temporarily unavailable.':'Loading stock research…'}</Empty></Card>}
    {tab==='Overview'&&<div className="detail-grid">
      <Card><div className="card-head"><div><h2><ChartCandlestick size={17}/> Price History</h2><p>Daily open, high, low, and close{detail?.source.includes('Sample')?' · Sample':''}</p></div><div className="segments">{['1M','3M','6M','1Y'].map(value=><button key={value} className={range===value?'selected':''} aria-pressed={range===value} onClick={()=>setRange(value)}>{value}</button>)}</div></div>
        {bars?.length?<Candles bars={bars}/>:<Empty>{detail||error?'Price history is unavailable.':'Loading price history…'}</Empty>}</Card>
      <Card><div className="card-head"><div><h2><Sparkles size={17}/> AI Stock Summary</h2><p>Factor-based research</p></div></div><div className="section-body"><p>{detail?.summary||`${actual.ticker} has a ${actual.source==='Sample'?'sample ':''}score of ${actual.score} and a model rating of ${actual.rating}.`}</p>
        {detail&&<><ResearchList title="Strengths" entries={detail.strengths}/><ResearchList title="Weaknesses" entries={detail.weaknesses}/><h3 className="minor-title">Growth outlook</h3><p className="muted">{detail.outlook}</p></>}</div></Card>
      {detail&&<Card><div className="card-head"><div><h2><TrendingUp size={17}/> Historical Performance</h2><p>{detail.source}</p></div></div><MetricGrid entries={['historicalReturn','momentum','volatility','sharpe'].map(key=>[names[key],metricText(key,detail.technicals[key])])}/></Card>}
    </div>}
    {detail&&tab==='Financials'&&<div className="stack">{[['income','Income Statement'],['balance','Balance Sheet'],['cashflow','Cash Flow']].map(([type,title])=>{
      const data=detail.financials[type]||{};
      const periods=Object.keys(data).sort().reverse();
      const fields=[...new Set(periods.flatMap(period=>Object.keys(data[period])))];
      return <Card key={type}><div className="card-head"><div><h2><Landmark size={16}/> {title}</h2><p>Annual reports · {detail.source}</p></div></div><Rows headers={['Metric',...periods]} rows={fields.map(key=>[key,...periods.map(period=>data[period][key]==null?'Unavailable':money(data[period][key]))])}/></Card>;
    })}</div>}
    {detail&&(tab==='Valuation'||tab==='Technicals')&&<Card><div className="card-head"><div><h2><Activity size={17}/> {tab==='Valuation'?'Valuation and Fundamentals':'Technical Analysis'}</h2><p>{detail.source}</p></div></div><Rows headers={['Metric','Value','Provenance']} rows={(tab==='Valuation'?valuationFields:Object.keys(detail.technicals)).map(key=>{
      const value=(tab==='Valuation'?detail.valuation:detail.technicals)[key];
      const estimated=detail.estimated.includes(key);
      return [names[key]||key,metricText(key,value),value==null?(estimated?'Estimated in score (neutral)':'Unavailable'):detail.source.includes('Sample')?'Sample · Estimated':estimated?'Estimated':tab==='Technicals'?'Calculated from price history':'Yahoo Finance'];
    })}/></Card>}
    {detail&&tab==='Earnings'&&<Card><div className="card-head"><div><h2><BarChart3 size={17}/> Earnings History</h2><p>Reported and consensus EPS · {detail.source}</p></div></div><Rows headers={['Date','EPS actual','EPS estimate','Surprise']} rows={detail.earnings.map(e=>[e.date,e.actual==null?'Unavailable':money(e.actual),e.estimate==null?'Unavailable':money(e.estimate),e.surprise==null?'Unavailable':signed(e.surprise)])}/></Card>}
    {detail&&tab==='Dividends'&&<Card><div className="card-head"><div><h2><Landmark size={17}/> Dividend History</h2><p>{detail.source}</p></div></div><Rows headers={['Ex-dividend date','Dividend per share']} rows={detail.dividends.map(e=>[e.date,money(e.amount)])}/></Card>}
    {detail&&tab==='Analysts'&&<Card><div className="card-head"><div><h2><TrendingUp size={17}/> Analyst Ratings</h2><p>Recommendations by period · {detail.source}</p></div></div><Rows headers={['Period','Strong buy','Buy','Hold','Sell','Strong sell']} rows={detail.analysts.map(e=>['period','strongBuy','buy','hold','sell','strongSell'].map(key=>e[key]??'Unavailable'))}/></Card>}
  </>;
}
function ResearchList({title,entries}:{title:string;entries:string[]}){
  return <><h3 className="minor-title">{title}</h3>{entries.length?<ul className="prose-list">{entries.map(entry=><li key={entry}>{entry}</li>)}</ul>:<p className="muted">No standout factors in this category.</p>}</>;
}
export function Metric({label,value,note}:{label:string;value:React.ReactNode;note?:string}){
  return <Card className="metric"><span>{label}</span><strong>{value}</strong>{note&&<small>{note}</small>}</Card>;
}
function MetricGrid({entries}:{entries:[string,string][]}){
  return <div className="inline-metrics">{entries.map(([label,value])=><div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>;
}
export function NewsPage({news}:{news:News[]}){
  return <><PageHead title="Market News" subtitle="Headlines and reference material for U.S. equity investors."/><Card><div className="card-head"><div><h2><Newspaper size={17}/> News Feed</h2><p>Coverage depends on provider availability.</p></div></div>
    {news.length?news.map(item=><article className="headline" key={item.url}><ExternalLink size={14}/><div><h3><a href={item.url} target="_blank" rel="noreferrer">{item.title}</a></h3><p>{[item.source,item.published?.slice(0,10),item.provenance].filter(Boolean).join(' · ')}</p></div></article>):<Empty>Market news is currently unavailable.</Empty>}</Card></>;
}
export function CalendarPage({calendar}:{calendar:CalendarEvent[]}){
  return <><PageHead title="Economic Calendar" subtitle="Economic reports and policy releases to watch."/><Card><div className="card-head"><div><h2><CalendarDays size={17}/> Upcoming Releases</h2><p>Sample dates are illustrative.</p></div></div>
    <Rows headers={['Date','Event','Country','Importance','Source']} rows={calendar.map(event=>[event.date,event.event,event.country,event.importance,event.source])}/></Card></>;
}
export function AlertsPage({user,stocks,alerts,onChange}:{user:User|null;stocks:Stock[];alerts:Alert[];onChange:(value:Alert[])=>void}){
  const [ticker,setTicker]=useState('NVDA'),[direction,setDirection]=useState('above'),[threshold,setThreshold]=useState(''),[message,setMessage]=useState(''),[busy,setBusy]=useState(false);
  async function save(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();setBusy(true);setMessage('');
    try{const row=await api<Alert>('/alerts',{ticker,direction,threshold:Number(threshold)});onChange([row,...alerts]);setThreshold('');}
    catch(error){setMessage(errorText(error));}finally{setBusy(false);}
  }
  async function remove(id:string){
    setBusy(true);setMessage('');
    try{await api('/alerts/'+id,undefined,'DELETE');onChange(alerts.filter(item=>item.id!==id));}
    catch(error){setMessage(errorText(error));}finally{setBusy(false);}
  }
  return <><PageHead title="Alerts" subtitle="Monitor price thresholds using refreshed market observations."/>
    {!user?<Card><div className="section-body"><p className="minor-title">Sign in to manage alerts.</p><Link href="/settings" className="button primary">Open account settings</Link></div></Card>:
    <div className="stack"><Card><div className="card-head"><div><h2><Bell size={17}/> Create Price Alert</h2><p>Alerts are evaluated as part of the live market refresh.</p></div></div><div className="section-body">
      <form onSubmit={save}><div className="form-grid"><label className="form-field">Ticker<select value={ticker} onChange={e=>setTicker(e.target.value)}>{stocks.map(stock=><option key={stock.ticker} value={stock.ticker}>{stock.ticker} · {stock.name}</option>)}</select></label>
        <label className="form-field">Trigger when close is<select value={direction} onChange={e=>setDirection(e.target.value)}><option value="above">At or above</option><option value="below">At or below</option></select></label>
        <label className="form-field">Threshold in USD<input value={threshold} type="number" min=".01" step=".01" required onChange={e=>setThreshold(e.target.value)}/></label></div>
        <div className="form-actions"><Button className="primary" disabled={busy}>Create alert</Button>{message&&<span className="form-msg error" role="status">{message}</span>}</div></form></div></Card>
      <Card><div className="card-head"><div><h2>Your Alerts</h2></div></div><Rows headers={['Ticker','Condition','Status','Action']} rows={alerts.map(row=>[<StockLink ticker={row.ticker} className="company" key={row.id}><TickerMark ticker={row.ticker}/>{row.ticker}</StockLink>,`${row.direction==='above'?'≥':'≤'} ${money(row.threshold)}`,row.triggered_at?`Triggered ${row.triggered_at.slice(0,10)}`:'Monitoring',<Button key={row.id} className="outline" disabled={busy} aria-label={`Delete ${row.ticker} alert`} onClick={()=>remove(row.id)}><Trash2 size={14}/></Button>])}/></Card></div>}
  </>;
}
type AuthMode='login'|'register'|'forgot'|'reset';
export function AccountPage({user,onChange,reset}:{user:User|null;onChange:(value:User|null)=>void;reset:boolean}){
  const [mode,setMode]=useState<AuthMode>(reset?'reset':'login'),[email,setEmail]=useState(''),[password,setPassword]=useState(''),[message,setMessage]=useState(''),[busy,setBusy]=useState(false),[failed,setFailed]=useState(false),[complete,setComplete]=useState(false);
  async function submit(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();setBusy(true);setMessage('');setFailed(false);
    try{
      if(mode==='forgot'){await api('/auth/forgot',{email});setMessage('If the account exists, a recovery email will be sent when mail delivery is configured.');}
      else if(mode==='reset'){
        const token=new URLSearchParams(location.search).get('token')||'';
        if(!token)throw new Error('Open the password recovery link from your email.');
        await api('/auth/reset',{token,password});history.replaceState(null,'','/reset');setComplete(true);setMessage('Password updated.');
      }else{onChange(await api<User>('/auth/'+mode,{email,password}));setMessage('');}
      setPassword('');
    }catch(error){setFailed(true);setMessage(errorText(error));}finally{setBusy(false);}
  }
  async function logout(){
    setBusy(true);setMessage('');setFailed(false);
    try{await waitForWatchlist();await api('/auth/logout',{},'POST');onChange(null);}
    catch(error){setFailed(true);setMessage(errorText(error));}finally{setBusy(false);}
  }
  function change(next:AuthMode){setMode(next);setMessage('');setPassword('');}
  const titles={login:'Sign In',register:'Create Account',forgot:'Send Recovery Email',reset:'Reset Password'};
  return <><PageHead title={reset?'Password Recovery':'Account Settings'} subtitle={reset?'Choose a new password for your EquityLens account.':'Manage access to saved watchlists, portfolios, and alerts.'}/>
    <Card><div className="card-head"><div><h2><LockKeyhole size={17}/> {user&&!reset?'Your Account':titles[mode]}</h2></div></div>
      {user&&!reset?<div className="section-body"><p>Signed in as <strong>{user.email}</strong></p><div className="form-actions"><Button className="outline" onClick={logout} disabled={busy}>Sign out</Button></div>{message&&<p className="form-msg error" role="status">{message}</p>}</div>:
      <form className="auth-form" onSubmit={submit}>
        {mode!=='reset'&&<label>Email<input type="email" value={email} onChange={e=>setEmail(e.target.value)} required autoComplete="email"/></label>}
        {mode!=='forgot'&&!complete&&<label>Password<input type="password" value={password} onChange={e=>setPassword(e.target.value)} required minLength={mode==='login'?1:12} maxLength={128} autoComplete={mode==='login'?'current-password':'new-password'}/></label>}
        {!complete&&<Button className="primary" disabled={busy}>{busy?'Please wait…':titles[mode]}</Button>}
        {message&&<p className={'form-msg '+(failed?'error':'')} role="status">{message}</p>}
        <div className="form-actions">
          {reset?<Link href="/settings" className="small-link">Back to sign in</Link>:<>
            {mode!=='login'&&<Button type="button" className="outline" onClick={()=>change('login')}>Sign in instead</Button>}
            {mode==='login'&&<><Button type="button" className="outline" onClick={()=>change('register')}>Create an account</Button><Button type="button" className="outline" onClick={()=>change('forgot')}>Forgot password?</Button></>}
          </>}
        </div>
      </form>}
    </Card></>;
}
