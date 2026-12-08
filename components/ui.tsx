import { Slot } from '@radix-ui/react-slot';
import { cva, type VariantProps } from 'class-variance-authority';
import type { ComponentProps } from 'react';
import { cn } from './cn';

const buttonVariants = cva('button', {
  variants: {
    variant: { default: '', primary: 'primary', outline: 'outline' },
  },
  defaultVariants: { variant: 'default' },
});

export function Button({className, variant, asChild=false, ...props}: ComponentProps<'button'> & VariantProps<typeof buttonVariants> & {asChild?:boolean}) {
  const Component=asChild?Slot:'button';
  return <Component data-slot="button" className={cn(buttonVariants({variant}),className)} {...props}/>;
}
export function Card({className, ...props}: ComponentProps<'section'>) {
  return <section data-slot="card" className={cn('card',className)} {...props}/>;
}
export function PageHead({title,subtitle,actions}: {title:string;subtitle:string;actions?:React.ReactNode}) {
  return <header className="page-head"><div><h1>{title}</h1><p>{subtitle}</p></div>{actions&&<div className="page-actions">{actions}</div>}</header>;
}
export function SourceBadge({source}: {source:string}) {
  return <span className={cn('badge',source==='Yahoo Finance'&&'live')}><i className="dot"/>{source}</span>;
}

export function StockLink({ticker, ...props}: Omit<ComponentProps<'a'>, 'href' | 'target' | 'rel'> & {ticker: string}) {
  return <a {...props} href={'/stocks/'+encodeURIComponent(ticker)} target="_blank" rel="noopener noreferrer"
    aria-label={`View ${ticker} ratios (opens in a new tab)`} />;
}
