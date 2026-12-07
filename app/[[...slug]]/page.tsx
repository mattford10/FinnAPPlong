import { notFound } from 'next/navigation';
import Workspace from '../../components/workspace';
import type { Stock } from '../../components/data';
import universe from '../../public/universe.json';

const pages = ['', 'rankings', 'screener', 'portfolio', 'backtest', 'watchlist', 'alerts', 'news', 'calendar', 'settings', 'reset'];

async function observedStocks() {
  try {
    const base = process.env.BACKEND_URL || 'http://127.0.0.1:8002';
    const response = await fetch(`${base}/api/stocks`, {next:{revalidate:60},signal:AbortSignal.timeout(2200)});
    if (!response.ok) return undefined;
    const stocks: Stock[] = await response.json();
    return stocks.some(stock => stock.source !== 'Sample') ? stocks : undefined;
  } catch {
    return undefined;
  }
}

export default async function Page({params,searchParams}: {params: Promise<{slug?: string[]}>; searchParams: Promise<{scope?:string}>}) {
  const {slug = []} = await params;
  if (slug[0] === 'stocks' && slug.length === 2 && universe.some(stock => stock.ticker === slug[1])) {
    return <Workspace page="stock" ticker={slug[1]} initialStocks={await observedStocks()} />;
  }
  const page=slug[0]||'';
  if (slug.length > 1 || !pages.includes(page)) notFound();
  const initialStocks=['','rankings','screener'].includes(page)?await observedStocks():undefined;
  return <Workspace page={page || 'dashboard'} initialStocks={initialStocks} topScope={page==='rankings'&&(await searchParams).scope==='top25'} />;
}
