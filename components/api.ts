export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

export async function api<T>(path: string, body?: unknown, method=body===undefined?'GET':'POST', signal?: AbortSignal): Promise<T> {
  const response = await fetch('/api'+path, {method, credentials:'same-origin', cache:'no-store', signal,
    ...(body!==undefined?{headers:{'Content-Type':'application/json'},body:JSON.stringify(body)}:{})});
  if (response.status===204) return undefined as T;
  const value = await response.json().catch(()=>null);
  if (!response.ok) {
    const detail = value?.detail;
    const message = typeof detail==='string'?detail:Array.isArray(detail)
      ?detail.map(entry=>`${entry.loc?.at(-1)??'Field'}: ${entry.msg}`).join('. '):'The service is temporarily unavailable.';
    throw new ApiError(message, response.status);
  }
  return value as T;
}

export type User = {id:string;email:string};
export type News = {title:string;source:string;url:string;published:string|null;provenance:string};
export type CalendarEvent = {date:string;event:string;country:string;importance:string;source:string};
export type Alert = {id:string;ticker:string;direction:'above'|'below';threshold:number;triggered_at:string|null;created_at:string};
export type Allocation = {ticker:string;sector?:string;weight:number;expected?:number;volatility?:number};
export type Portfolio = {id:string;name:string;allocation:Allocation[];created_at:string};
export type Model = {profile:string;allocation:Allocation[];sectors:Record<string,number>;expected:number;risk:number;volatility:number;source:string;growth:Record<string,string|number>[];correlation:number[][];assumptions?:{expectedReturn:string;covariance:string;maxPositionWeight:number;maxSectorWeight:number}};
export type Backtest = { stats: Record<string,{cagr:number;total:number;drawdown:number;sharpe:number|null;volatility:number}>;
  annual:Record<string,Record<string,number>>;curve:Record<string,string|number>[];observations:number;start:string;end:string;source:string;
  assumptions?:{feesPaid:number;rebalances:number;rebalanceFrequency:string;selection:string};warnings?:string[] };
export const errorText = (error: unknown) => error instanceof Error?error.message:'Something went wrong.';

let watchQueue: Promise<unknown> = Promise.resolve();
export function saveWatchlist(tickers:string[]) {
  const saved=watchQueue.catch(()=>{}).then(()=>api<string[]>('/watchlist',{tickers},'PUT'));
  watchQueue=saved;
  return saved;
}
export function waitForWatchlist() {
  return watchQueue.catch(()=>{});
}
