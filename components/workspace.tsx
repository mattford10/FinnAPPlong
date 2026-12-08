'use client';

import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { Activity, ArrowRight, Bell, CalendarDays, ChartNoAxesCombined, ChevronDown, ChevronRight, CircleHelp, LayoutDashboard, LineChart, Menu, Newspaper, PieChart, Search, Settings, Sparkles, Star, TrendingUp, X } from 'lucide-react';
import { api, saveWatchlist, waitForWatchlist, type Alert, type CalendarEvent, type News, type User } from './api';
import { Heatmap, IndexCards, PortfolioChart, Rankings, TickerMark } from './dashboard';
import { indices, sample, sectorNames, signed, type Stock } from './data';
import { AccountPage, AlertsPage, CalendarPage, NewsPage, StockPage } from './research';
import { BacktestPage, PortfolioPage } from './strategy';
import { Card, PageHead, SourceBadge, StockLink } from './ui';

const sections = [
  { title:'Discover', links:[
    {key:'dashboard',label:'Dashboard',icon:LayoutDashboard},
    {key:'rankings',label:'Stock Rankings',icon:TrendingUp},
    {key:'screener',label:'Stock Screener',icon:Search,ai:true},
  ]},
  { title:'Portfolio', links:[
    {key:'portfolio',label:'Portfolio Builder',icon:PieChart,ai:true},
    {key:'backtest',label:'Backtesting',icon:LineChart},
    {key:'watchlist',label:'Watchlist',icon:Star},
    {key:'alerts',label:'Alerts',icon:Bell},
  ]},
  { title:'Market', links:[
    {key:'news',label:'Market News',icon:Newspaper},
    {key:'calendar',label:'Economic Calendar',icon:CalendarDays},
  ]},
];
type Commentary={summary:string;source:string};
const label = (key:string) => sections.flatMap(group=>group.links).find(link=>link.key===key)?.label||({stock:'Stock Detail',settings:'Settings',reset:'Password Recovery'} as Record<string,string>)[key]||'Dashboard';
const route = (key:string) => key==='dashboard'?'/':'/'+key;

export default function Workspace({page,ticker,topScope=false,initialStocks}: {page:string;ticker?:string;topScope?:boolean;initialStocks?:Stock[]}) {
  const [stocks,setStocks]=useState<Stock[]>(initialStocks||sample);
  const [user,setUser]=useState<User|null>(null);
  const [watch,setWatch]=useState<string[]>([]);
  const [watchReady,setWatchReady]=useState(false);
  const [watchError,setWatchError]=useState('');
  const [alerts,setAlerts]=useState<Alert[]>([]);
  const [navOpen,setNavOpen]=useState(false);
  const [search,setSearch]=useState('');
  const [indexData,setIndexData]=useState<typeof indices>();
  const [commentary,setCommentary]=useState<Commentary>();
  const [news,setNews]=useState<News[]>([]);
  const [calendar,setCalendar]=useState<CalendarEvent[]>([]);
  const searchDialog=useRef<HTMLDialogElement>(null);
  const activeWatch=useRef<string[]>([]);

  useEffect(()=>{
    const controller=new AbortController();
    const {signal}=controller;
    const get=<T,>(path:string)=>api<T>(path,undefined,'GET',signal);
    get<Stock[]>('/stocks').then(rows=>{if(rows?.length)setStocks(rows);}).catch(()=>{});
    if(page==='dashboard'){
      get<Commentary>('/market/commentary').then(setCommentary).catch(()=>{});
      get<(typeof indices)[number][]>('/market/indices').then(rows=>{
        if(rows?.length===indices.length)setIndexData(indices.map(item=>({...item,...rows.find(row=>row.symbol===item.symbol)})));
      }).catch(()=>{});
    }
    if(page==='dashboard'||page==='news')get<News[]>('/market/news').then(setNews).catch(()=>{});
    if(page==='dashboard'||page==='calendar')get<CalendarEvent[]>('/market/calendar').then(setCalendar).catch(()=>{});
    return ()=>controller.abort();
  },[page]);

  function loadGuestWatchlist(){
    try {
      const stored:unknown=JSON.parse(localStorage.getItem('equitylens-watchlist')||'[]');
      if(Array.isArray(stored)){
        activeWatch.current=stored.filter((value):value is string=>typeof value==='string');
        setWatch(activeWatch.current);
      }
    } catch {}
    setWatchReady(true);
  }
  useEffect(()=>{
    const controller=new AbortController();
    api<User|null>('/auth/me',undefined,'GET',controller.signal).then(value=>{
      if(value)setUser(value);
      else loadGuestWatchlist();
    }).catch(()=>{if(!controller.signal.aborted)loadGuestWatchlist();});
    return ()=>controller.abort();
  },[]);

  useEffect(()=>{
    if(!user)return;
    const controller=new AbortController();
    setWatchReady(false);
    waitForWatchlist().then(()=>api<string[]>('/watchlist',undefined,'GET',controller.signal)).then(rows=>{
      if(controller.signal.aborted)return;
      activeWatch.current=rows;
      setWatch(rows);
      setWatchReady(true);
      setWatchError('');
    }).catch(()=>{if(!controller.signal.aborted)setWatchError('Your saved watchlist could not be loaded.');});
    api<Alert[]>('/alerts',undefined,'GET',controller.signal).then(setAlerts).catch(()=>{});
    return ()=>controller.abort();
  },[user]);

  function updateUser(next:User|null){
    setWatchReady(false);
    activeWatch.current=[];
    setWatch([]);
    setAlerts([]);
    setUser(next);
    if(!next)loadGuestWatchlist();
  }
  function toggle(symbol:string) {
    if(!watchReady)return;
    const next=activeWatch.current.includes(symbol)?activeWatch.current.filter(item=>item!==symbol):[...activeWatch.current,symbol];
    activeWatch.current=next;
    setWatch(next);
    if(user){
      saveWatchlist(next).then(()=>setWatchError(''),()=>setWatchError('Could not save your watchlist. Reload for the last saved version.'));
    }else{
      try{localStorage.setItem('equitylens-watchlist',JSON.stringify(next));}catch{}
    }
  }
  function openSearch(){
    setSearch('');
    if(searchDialog.current&&!searchDialog.current.open)searchDialog.current.showModal();
  }
  useEffect(()=>{
    function shortcut(event:KeyboardEvent){
      if(event.key==='Escape')setNavOpen(false);
      if((event.metaKey||event.ctrlKey)&&event.key.toLowerCase()==='k'){event.preventDefault();openSearch();}
    }
    document.addEventListener('keydown',shortcut);
    return ()=>document.removeEventListener('keydown',shortcut);
  },[]);

  const live=stocks.filter(item=>item.source==='Yahoo Finance');
  const source=live.length===stocks.length?'Yahoo Finance':live.length?'Yahoo Finance + Sample':'Sample data';
  const searched=stocks.filter(item=>(item.ticker+' '+item.name).toLowerCase().includes(search.toLowerCase().trim())).slice(0,9);
  const initials=user?.email.split('@')[0]?.slice(0,2).toUpperCase()||'EL';

  return <div className="app-shell">
    <aside className={'sidebar '+(navOpen?'nav-open':'')} aria-label="Primary navigation">
      <Link href="/" className="brand" onClick={()=>setNavOpen(false)}><span className="brand-mark"><ChartNoAxesCombined size={22}/></span><span><span className="brand-name">EquityLens</span><span className="brand-meta">Market Intelligence</span></span></Link>
      <nav aria-label="Workspace">{sections.map(group=><div className="nav-group" key={group.title}><span className="nav-title">{group.title}</span>
        {group.links.map(item=><Link href={route(item.key)} key={item.key} className={'nav-link '+(item.key===page?'active':'')} aria-current={item.key===page?'page':undefined} onClick={()=>setNavOpen(false)}><item.icon size={16}/>{item.label}{'ai' in item&&item.ai&&<span className="nav-pill">AI</span>}</Link>)}</div>)}</nav>
      <div className="sidebar-foot"><Link href="/settings" className={'nav-link '+(page==='settings'?'active':'')} onClick={()=>setNavOpen(false)}><Settings size={16}/> Settings</Link>
        <Link className="sidebar-user" href="/settings" onClick={()=>setNavOpen(false)}><span className="avatar">{initials}</span><span className="profile-name">{user?.email||'Guest workspace'}<small>{user?'Manage account':'Sign in or register'}</small></span><ChevronDown size={13} className="profile-chev"/></Link></div>
    </aside>
    {navOpen&&<button className="mobile-overlay" aria-label="Close navigation" onClick={()=>setNavOpen(false)} />}
    <div className="main-shell">
      <header className="topbar">
        <div className="breadcrumb"><button className="icon-btn menu-toggle" aria-label="Open navigation" aria-expanded={navOpen} onClick={()=>setNavOpen(!navOpen)}><Menu size={19}/></button><span>Workspace</span><ChevronRight size={13}/><strong>{label(page)}</strong>{ticker&&<><ChevronRight size={13}/><strong>{ticker}</strong></>}</div>
        <div className="topbar-actions"><button type="button" className="global-search" aria-label="Search stocks" onClick={openSearch}><Search size={15}/><span>Search stocks…</span><kbd>Ctrl K</kbd></button>
          <Link href="/alerts" className={'icon-btn '+(alerts.some(item=>item.triggered_at)?'notice-button':'')} aria-label="View alerts"><Bell size={17}/></Link><Link href="/settings" className="avatar" aria-label="Account settings">{initials}</Link></div>
      </header>
      <main className="main" id="workspace-main">
        {watchError&&<p role="status" className="form-msg error">{watchError}</p>}
        {page==='dashboard'&&<>
          <PageHead title="Market Dashboard" subtitle="Market performance, portfolio analytics, and AI stock rankings." actions={<><SourceBadge source={source}/><Link href="/portfolio" className="button primary"><Sparkles size={14}/> Build portfolio</Link></>}/>
          <IndexCards market={indexData}/>
          <div className="dashboard-grid"><PortfolioChart/><Heatmap stocks={stocks}/></div>
          <Rankings stocks={stocks.slice(0,25)} mini watch={watch} toggle={toggle} watchReady={watchReady}/>
          <DashboardModules stocks={stocks} source={source} watch={watch} alerts={alerts} news={news} calendar={calendar} commentary={commentary}/>
        </>}
        {(page==='rankings'||page==='screener')&&<>
          <PageHead title={page==='rankings'?(topScope?'Top 25 Stock Rankings':'Stock Rankings'):'AI Stock Screener'}
            subtitle={page==='rankings'?(`${stocks.length} U.S. equities evaluated on fundamentals, valuation, and risk.`):'Use a plain-language prompt or filters to screen the stock universe.'}
            actions={<><SourceBadge source={source}/>{topScope&&<Link href="/rankings" className="button outline">All companies <ArrowRight size={14}/></Link>}</>}/>
          <Rankings key={page+topScope} stocks={stocks} watch={watch} toggle={toggle} watchReady={watchReady} screen={page==='screener'} topScope={topScope}/>
        </>}
        {page==='stock'&&<StockPage key={ticker} stock={stocks.find(item=>item.ticker===ticker)||sample.find(item=>item.ticker===ticker)!} watched={watch.includes(ticker!)} watchReady={watchReady} toggle={()=>toggle(ticker!)}/>}
        {page==='portfolio'&&<PortfolioPage user={user}/>}
        {page==='backtest'&&<BacktestPage user={user}/>}
        {page==='watchlist'&&<>
          <PageHead title="Watchlist" subtitle={user?'Follow your saved companies across sessions.':'Follow companies on this device, or sign in to save a watchlist to your account.'} actions={<Link href="/rankings" className="button primary"><Star size={14}/> Browse stocks</Link>}/>
          {watch.length?<Rankings stocks={stocks.filter(item=>watch.includes(item.ticker))} watch={watch} toggle={toggle} watchReady={watchReady}/>:<Card><p className="empty">Your watchlist is empty. Select the star next to a company in Stock Rankings to add it.</p></Card>}
        </>}
        {page==='alerts'&&<AlertsPage user={user} stocks={stocks} alerts={alerts} onChange={setAlerts}/>}
        {page==='news'&&<NewsPage news={news}/>}
        {page==='calendar'&&<CalendarPage calendar={calendar}/>}
        {(page==='settings'||page==='reset')&&<AccountPage user={user} onChange={updateUser} reset={page==='reset'}/>}
        <footer className="site-footer"><span>EquityLens Market Intelligence</span><span>Research and analysis for informational use.</span></footer>
      </main>
    </div>
    <dialog className="modal" ref={searchDialog} aria-labelledby="search-title" onClick={event=>{if(event.target===event.currentTarget)event.currentTarget.close();}}>
      <div className="card-head"><h2 id="search-title"><Search size={17}/> Find a stock</h2><button className="icon-btn" aria-label="Close search" onClick={()=>searchDialog.current?.close()}><X size={17}/></button></div>
      <input className="search-input" autoFocus value={search} placeholder="Company or ticker" aria-label="Company or ticker" onChange={event=>setSearch(event.target.value)}/>
      <div className="modal-results">{searched.length?searched.map(item=><StockLink ticker={item.ticker} className="modal-result" key={item.ticker} onClick={()=>searchDialog.current?.close()}><TickerMark ticker={item.ticker}/><strong>{item.ticker}</strong><span>{item.name}</span></StockLink>):<p className="empty">No matches for “{search}”.</p>}</div>
    </dialog>
  </div>;
}

function DashboardModules({stocks,source,watch,alerts,news,calendar,commentary}: {stocks:Stock[];source:string;watch:string[];alerts:Alert[];news:News[];calendar:CalendarEvent[];commentary?:Commentary}) {
  const trending=[...stocks].sort((a,b)=>Math.abs(b.change)-Math.abs(a.change)).slice(0,4);
  const groups=new Map<string,number[]>();
  const observed=stocks.filter(stock=>stock.source!=='Sample'&&!stock.stale);
  for(const stock of observed.length?observed:stocks){
    if(!groups.has(stock.sector))groups.set(stock.sector,[]);
    groups.get(stock.sector)!.push(stock.change);
  }
  const averages=[...groups.entries()].map(([sector,values])=>[sector,values.reduce((a,b)=>a+b,0)/values.length] as const).sort((a,b)=>b[1]-a[1]).slice(0,4);
  const comment=averages[0];
  const latest=calendar.slice(0,3);
  return <div className="module-grid">
    <Module title="Sector Performance" icon={Activity} path="/rankings">{averages.map(([sector,change])=><div className="list-line" key={sector}><span>{sectorNames[sector]||sector}</span><strong className={change>=0?'positive':'negative'}>{signed(change)}</strong></div>)}</Module>
    <Module title="Trending Stocks" icon={TrendingUp} path="/rankings">{trending.map(stock=><div className="list-line" key={stock.ticker}><StockLink ticker={stock.ticker}><strong>{stock.ticker}</strong>{stock.source==='Sample'?' · Sample':''}</StockLink><strong className={stock.change>=0?'positive':'negative'}>{signed(stock.change)}</strong></div>)}</Module>
    <Module title="Market Commentary" icon={Sparkles} path="/news"><p>{commentary?.summary||(comment?`${sectorNames[comment[0]]||comment[0]} leads the covered sectors at ${signed(comment[1])} on an equal-weighted basis. `:'Sector coverage is unavailable. ')}{source.endsWith('Sample')||source==='Sample data'?' Sample data is available in this dashboard.':''}</p></Module>
    <Module title="Watchlist" icon={Star} path="/watchlist">{watch.length?stocks.filter(stock=>watch.includes(stock.ticker)).slice(0,4).map(stock=><div className="list-line" key={stock.ticker}><StockLink ticker={stock.ticker}>{stock.ticker}</StockLink><span className={stock.change>=0?'positive':'negative'}>{signed(stock.change)}</span></div>):<p>Select a star in Stock Rankings to follow a company.</p>}</Module>
    <Module title="Alerts" icon={Bell} path="/alerts">{alerts.length?<p>{alerts.filter(item=>item.triggered_at).length} triggered out of {alerts.length} configured.</p>:<p>Set price thresholds to monitor companies you follow.</p>}</Module>
    <Module title="Economic Calendar" icon={CalendarDays} path="/calendar">{latest.length?latest.map(event=><div className="list-line" key={event.date+event.event}><span>{event.event}</span><span>{event.date}</span></div>):<p>Review upcoming economic releases and policy decisions.</p>}</Module>
    <Module title="Market News" icon={Newspaper} path="/news">{news.length?news.slice(0,3).map(item=><div className="list-line" key={item.url}><a href={item.url} rel="noreferrer" target="_blank">{item.title}</a></div>):<p>Check the market news page for the latest available headlines.</p>}</Module>
  </div>;
}
function Module({title,icon:Icon,path,children}: {title:string;icon:typeof CircleHelp;path:string;children:React.ReactNode}) {
  return <Card><div className="card-head"><h2><Icon size={15}/> {title}</h2><Link href={path} aria-label={'Open '+title} className="icon-btn"><ArrowRight size={14}/></Link></div><div className="module-body">{children}</div></Card>;
}
