import Link from 'next/link';

export default function NotFound(){
  return <main className="main" style={{maxWidth:720}}>
    <section className="card">
      <header className="card-head"><div><h1>Page not found</h1><p>The URL may be incorrect or the ticker may be outside the tracked universe.</p></div></header>
      <div className="section-body"><Link href="/" className="button primary">Return to dashboard</Link></div>
    </section>
  </main>;
}
