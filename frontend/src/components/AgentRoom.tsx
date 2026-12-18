import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { X } from 'lucide-react';
import { authHeaders } from '../lib/api';
import { hub } from '../lib/phone';
import { WINGS, placeAgent, type OrgAgent, type Wing } from '../lib/agentOrg';

/**
 * The Agent Room: Gamma HQ's AI office in 3D (CSS 3D, no library). Alfred's
 * Command office in the centre, six wings around it, one desk per agent from
 * lib/agentOrg.ts. A desk is bright and moving when its agent worked in the last
 * 15 minutes, dim when idle, amber when it waits on Elias, dark when the agent
 * isn't built yet. Data: GET /v1/ultron/room (the server proxies Gamma HQ's
 * read-only API), polled every 30 s; practice data, clearly labelled, until then.
 */

type Item = { id: number; created_at: string; agent: string; action: string; details?: string };
type AgentRow = { agent: string; last_at?: string; last_action?: string; last_details?: string; actions_24h?: number };
type Approval = { agent: string; title: string; detail: string };
type Feed = { live: boolean; why?: string; activity?: { agents: AgentRow[]; items: Item[] }; summary?: Record<string, unknown>; approvals?: Approval[] };
type Status = 'working' | 'idle' | 'waiting' | 'soon';
type Desk = { agent: OrgAgent; wing: Wing | null; rows: AgentRow[]; items: Item[]; status: Status };

const WAITING = /approv|waiting|needs? (elias|you|review)|awaiting|pending/i;
const WORKING_MS = 15 * 60 * 1000;

function parse(iso?: string): number {
  if (!iso) return NaN;
  return Date.parse(iso.includes('T') || iso.endsWith('Z') ? iso : iso.replace(' ', 'T') + 'Z');
}

function ago(iso?: string): string {
  const t = parse(iso);
  if (!Number.isFinite(t)) return iso || 'never';
  const s = Math.max(0, (Date.now() - t) / 1000);
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

function statusOf(agent: OrgAgent, rows: AgentRow[]): Status {
  if (!rows.length) return agent.built ? 'idle' : 'soon';
  if (rows.some((r) => WAITING.test(`${r.last_action} ${r.last_details}`))) return 'waiting';
  return rows.some((r) => Date.now() - parse(r.last_at) < WORKING_MS) ? 'working' : 'idle';
}

/** Practice data (built agents only) so the room can be seen before Gamma HQ is connected. */
function demo(): Feed {
  const at = (min: number) => new Date(Date.now() - min * 60000).toISOString();
  const items: Item[] = [
    { id: 6, created_at: at(2), agent: 'Scout', action: 'search', details: 'Roofers in Jeffersonville, IN: 14 found' },
    { id: 5, created_at: at(4), agent: 'Qualifier', action: 'score', details: 'Armour Electric: 7/10, no mobile site' },
    { id: 4, created_at: at(3), agent: 'Alfred', action: 'report', details: 'Preparing the 5 PM summary' },
    { id: 3, created_at: at(55), agent: 'Record Keeper', action: 'log', details: 'Saved last night’s Scout run' },
    { id: 2, created_at: at(120), agent: 'Pool Refresher', action: 'refresh', details: 'Lead pool topped up: 40 new' },
  ];
  const agents = items.map((i) => ({ agent: i.agent, last_at: i.created_at, last_action: i.action, last_details: i.details, actions_24h: 2 + (i.id % 6) }));
  return { live: false, activity: { agents, items } };
}

/** A little robot at its desk with a glowing monitor, drawn facing the camera (navy and gold). */
function Figure({ status }: { status: Status }) {
  const on = status !== 'soon';
  return (
    <svg viewBox="0 0 120 130" className="ar-fig" aria-hidden>
      <ellipse cx="60" cy="122" rx="48" ry="7" fill="var(--ar-c)" opacity=".18" />
      <rect className="ar-screen" x="68" y="58" width="40" height="30" rx="4" fill="#0A192F" stroke="var(--ar-c)" strokeWidth="2" />
      <rect x="73" y="63" width="16" height="3" rx="1.5" fill="var(--ar-c)" opacity=".55" />
      {status === 'working' &&
        [0, 1, 2].map((i) => (
          <rect key={i} className="ar-line" x="73" y={70 + i * 5} width={26 - i * 7} height="2" rx="1" fill="var(--ar-c)" style={{ animationDelay: `${i * 0.35}s` }} />
        ))}
      <rect x="86" y="88" width="4" height="5" fill="var(--ar-c)" opacity=".6" />
      {on && (
        <g className="ar-bot">
          <line x1="44" y1="30" x2="44" y2="38" stroke="var(--ar-c)" strokeWidth="2.5" />
          <circle className="ar-ant" cx="44" cy="28" r="3.5" fill="var(--ar-c)" />
          <rect x="27" y="38" width="34" height="28" rx="11" fill="var(--ar-c)" />
          <rect x="31" y="45" width="26" height="14" rx="7" fill="#0A192F" />
          <rect className="ar-eye" x="36" y="48.5" width="5" height="7" rx="2.5" fill="#FFF4C8" />
          <rect className="ar-eye" x="47" y="48.5" width="5" height="7" rx="2.5" fill="#FFF4C8" />
          <path d="M30 94 Q30 68 44 68 Q58 68 58 94 Z" fill="color-mix(in srgb,var(--ar-c) 80%,#0A192F)" />
          <path className="ar-arm" d="M54 76 Q64 80 68 90" stroke="color-mix(in srgb,var(--ar-c) 80%,#0A192F)" strokeWidth="6" strokeLinecap="round" fill="none" />
        </g>
      )}
      <rect x="18" y="92" width="94" height="8" rx="3" fill="#1B3358" stroke="var(--ar-c)" strokeOpacity=".5" />
      <rect x="62" y="89" width="20" height="3" rx="1" fill="#2a4672" />
      <rect x="24" y="100" width="5" height="20" fill="#13284A" />
      <rect x="101" y="100" width="5" height="20" fill="#13284A" />
    </svg>
  );
}

/** Each wing's robot colour (Alfred's Command stays gold). */
const WING_COLOR: Record<string, string> = {
  command: '#D4AF37', leadgen: '#4DA3FF', studio: '#A97BFF', sales: '#FF5A5F', clients: '#3DDC97', growth: '#FF9F43',
};

/** The real pipeline order, for hand-off packets: a step's work flies in from the step before. */
const FLOW = ['Scout', 'Lead Scorer', 'Contact Finder', 'Researcher', 'Builder', 'QA', 'Critic', 'Outreach Writer'];
const NEXT_FALLBACK: Record<string, string> = { 'Call Prep': 'Critic', 'Approval Desk': 'Outreach Writer', Alfred: 'Record Keeper' };

/** Where desks sit inside a wing (percent of the tile), by how many there are. */
const SPOTS: Record<number, [number, number][]> = {
  1: [[55, 58]],
  2: [[38, 52], [72, 70]],
  3: [[30, 42], [64, 44], [52, 78]],
  4: [[30, 36], [66, 36], [32, 74], [70, 76]],
  5: [[26, 30], [60, 26], [80, 58], [28, 66], [56, 82]],
};

/** Command: Alfred in the middle, his staff in the corners. */
const COMMAND_SPOTS: [number, number][] = [[50, 46], [20, 84], [84, 84], [16, 22], [84, 50]];

export function AgentRoom({ onClose }: { onClose: () => void }) {
  const [feed, setFeed] = useState<Feed>(demo);
  const [focus, setFocus] = useState<string | null>(null);
  const [card, setCard] = useState<string | null>(null); // agent name
  const [tray, setTray] = useState(false);
  const [openOk, setOpenOk] = useState<number | null>(null);
  const seen = useRef(0);
  const packetsRef = useRef<HTMLDivElement>(null);
  // The whole office fits the window; a wing zooms in from there.
  const fitNow = () => Math.max(0.45, Math.min(window.innerWidth / 1250, (window.innerHeight - 170) / 600));
  const [fit, setFit] = useState(fitNow);
  useEffect(() => {
    const on = () => setFit(fitNow());
    window.addEventListener('resize', on);
    return () => window.removeEventListener('resize', on);
  }, []);

  const load = useCallback(() => {
    fetch(hub() + '/v1/ultron/room', { headers: authHeaders() })
      .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
      .then((d: Feed) => setFeed(d.live ? d : { ...demo(), why: d.why }))
      .catch(() => setFeed({ ...demo(), why: 'Alfred’s server isn’t answering' }));
  }, []);
  useEffect(() => {
    // Gamma HQ's free database has a daily read cap: poll every 2 min, never while minimized.
    load();
    const id = setInterval(() => { if (!document.hidden) load(); }, 120_000);
    const back = () => { if (!document.hidden) load(); };
    document.addEventListener('visibilitychange', back);
    return () => { clearInterval(id); document.removeEventListener('visibilitychange', back); };
  }, [load]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      e.stopPropagation();
      if (card) setCard(null);
      else if (focus) setFocus(null);
      else onClose();
    };
    window.addEventListener('keydown', onKey, true);
    return () => window.removeEventListener('keydown', onKey, true);
  }, [card, focus, onClose]);

  /** Every desk: the org chart, plus a new-hire desk for each unknown agent name. */
  const desks = useMemo(() => {
    const map = new Map<string, Desk>();
    for (const wing of WINGS) for (const agent of wing.agents) map.set(agent.name, { agent, wing, rows: [], items: [], status: 'soon' });
    const deskOf = (name: string) => {
      const p = placeAgent(name);
      if (p) return map.get(p.agent.name)!;
      if (!map.has(`new:${name}`))
        map.set(`new:${name}`, { agent: { name, role: 'New agent: give it a desk in lib/agentOrg.ts', match: /$^/, built: true }, wing: null, rows: [], items: [], status: 'idle' });
      return map.get(`new:${name}`)!;
    };
    for (const r of feed.activity?.agents ?? []) deskOf(r.agent).rows.push(r);
    for (const i of feed.activity?.items ?? []) deskOf(i.agent).items.push(i);
    for (const d of map.values()) d.status = statusOf(d.agent, d.rows);
    return map;
  }, [feed]);

  /** Fly a gold packet from one desk to another (Web Animations, transform/opacity only). */
  const fly = useCallback((from: string, to: string, faint = false) => {
    const box = packetsRef.current;
    const at = (n: string) => document.querySelector(`[data-agent="${window.CSS.escape(n)}"] .ar-fig, [data-agent="${window.CSS.escape(n)}"] .ar-logo`)?.getBoundingClientRect();
    const a = at(from), b = at(to);
    if (!box || !a || !b || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const el = document.createElement('div');
    el.className = `ar-packet${faint ? ' ar-faint' : ''}`;
    const c = WING_COLOR[placeAgent(from)?.wing.key ?? 'command'] ?? '#D4AF37';
    el.style.background = c;
    el.style.boxShadow = `0 0 10px ${c},0 0 22px ${c}`;
    box.appendChild(el);
    const x0 = a.left + a.width / 2, y0 = a.top + a.height / 3, x1 = b.left + b.width / 2, y1 = b.top + b.height / 3;
    const lift = Math.min(160, Math.hypot(x1 - x0, y1 - y0) / 2.5);
    el.animate(
      [
        { transform: `translate(${x0}px,${y0}px) scale(.4)`, opacity: 0 },
        { transform: `translate(${(x0 + x1) / 2}px,${(y0 + y1) / 2 - lift}px) scale(1)`, opacity: 1, offset: 0.5 },
        { transform: `translate(${x1}px,${y1}px) scale(.5)`, opacity: 0 },
      ],
      { duration: 1600, easing: 'cubic-bezier(.4,0,.2,1)' },
    ).onfinish = () => el.remove();
  }, []);

  // Real hand-offs: each new Gamma HQ event flies in from the step before it in the pipeline.
  useEffect(() => {
    const items = feed.activity?.items ?? [];
    if (!feed.live || !items.length) return;
    const top = Math.max(...items.map((i) => i.id));
    if (seen.current) {
      const fresh = items.filter((i) => i.id > seen.current).sort((p, q) => p.id - q.id).slice(-6);
      fresh.forEach((i, k) => {
        const to = placeAgent(i.agent)?.agent.name;
        if (!to) return;
        const n = FLOW.indexOf(to);
        const from = n > 0 ? FLOW[n - 1] : NEXT_FALLBACK[to] ?? 'Alfred';
        setTimeout(() => fly(from, to), k * 700);
      });
    }
    seen.current = top;
  }, [feed, fly]);

  // Ambient: a faint packet between two lit desks every few seconds, so the room never looks dead.
  useEffect(() => {
    const id = setInterval(() => {
      const lit = [...document.querySelectorAll<HTMLElement>('.ar-desk.ar-working[data-agent], .ar-desk.ar-idle[data-agent], .ar-chief[data-agent]')].map((e) => e.dataset.agent!);
      if (lit.length < 2) return;
      const a = lit[Math.floor(Math.random() * lit.length)];
      const b = lit.filter((x) => x !== a)[Math.floor(Math.random() * (lit.length - 1))];
      fly(a, b, true);
    }, 5000);
    return () => clearInterval(id);
  }, [fly]);

  const asks = feed.approvals ?? [];
  const needsOk = (d: Desk) => d.status === 'waiting' || asks.some((x) => x.agent === d.agent.name);

  // New hires (agents logging work without a desk in agentOrg.ts) sit in Command, beside Alfred.
  const wingDesks = (w: Wing): Desk[] => [
    ...w.agents.map((a) => desks.get(a.name)!),
    ...(w.key === 'command' ? [...desks.entries()].filter(([k]) => k.startsWith('new:')).map(([, d]) => d) : []),
  ];
  const wingStatus = (w: Wing): Status => {
    const s = wingDesks(w).map((d) => d.status);
    return s.includes('waiting') ? 'waiting' : s.includes('working') ? 'working' : s.includes('idle') ? 'idle' : 'soon';
  };
  const wings = WINGS;

  const fw = wings.find((w) => w.key === focus);
  const slot = fw?.slot ?? 4;
  const camera = fw ? `translate(${(1 - (slot % 3)) * 300}px, ${(0.5 - Math.floor(slot / 3)) * 300}px)` : 'translate(0px, 0px)';
  const zoom = fit * (fw ? 1.8 : 1) * (feed.live && !card && window.innerWidth > 1100 ? 0.82 : 1);
  const sel = card ? [...desks.values()].find((d) => d.agent.name === card) : undefined;
  const pipe = (feed.summary?.pipeline ?? null) as Record<string, number> | null;
  const demos = (feed.summary?.latest_demos ?? []) as { business_name: string; city?: string; qualifier_score?: number; preview_url: string; qa_status?: string }[];
  const recent = (feed.activity?.items ?? []).slice(0, 6);
  const lit = [...desks.values()].filter((d) => d.status !== 'soon').length;
  const leads = (feed.summary?.leads ?? null) as { total?: number; added_today?: number } | null;
  const label = (st: Status, d: Desk) =>
    st === 'working' ? 'working' : st === 'waiting' ? 'waiting on you' : st === 'soon' ? 'coming soon' : d.rows.length ? `idle · ${ago(d.rows[0].last_at)}` : 'ready';

  return (
    <div className={`ar ${feed.live && !card ? 'ar-has-today' : ''}`} role="dialog" aria-label="Agent Room">
      <style>{CSS}</style>
      <header className="ar-top">
        <div>
          <h1>The Office</h1>
          <p aria-live="polite">
            Gamma Web Innovations · {lit} of {desks.size} agents at work · {feed.live ? 'live from Gamma HQ' : 'practice data'}
            {leads?.total != null && ` · ${leads.total} leads, ${leads.added_today ?? 0} today`}
          </p>
        </div>
        {!feed.live && <span className="ar-demo" title={feed.why || ''}>DEMO DATA{feed.why ? ` · ${feed.why}` : ''}</span>}
        <button className="ar-x" onClick={onClose} aria-label="Close the room (Esc)">
          <X size={20} />
        </button>
      </header>

      {feed.live && !card && (
        <aside className="ar-today" aria-label="Today at Gamma HQ">
          <h2>Today</h2>
          {pipe && (
            <dl className="ar-stats">
              <div><dt>Leads</dt><dd>{pipe.leads_today ?? 0}</dd></div>
              <div><dt>Scored</dt><dd>{pipe.scored_today ?? 0}</dd></div>
              <div><dt>Demo sites</dt><dd>{pipe.demos_today ?? 0}</dd></div>
              <div className={pipe.drafts_waiting ? 'ar-hot' : ''}><dt>Drafts for you</dt><dd>{pipe.drafts_waiting ?? 0}</dd></div>
            </dl>
          )}
          {demos.length > 0 && (
            <>
              <h3>Demo sites</h3>
              <ul className="ar-demos">
                {demos.slice(0, 4).map((d) => (
                  <li key={d.preview_url}>
                    <a href={d.preview_url} target="_blank" rel="noopener noreferrer">
                      <img className="ar-thumb" src={`${d.preview_url.replace(/\/$/, '')}/img/0`} alt="" loading="lazy" width={56} height={42}
                        onError={(e) => { e.currentTarget.style.display = 'none'; }} />
                      <div className="ar-demo-txt"><b>{d.business_name}</b>
                      <span>{[d.city, d.qualifier_score != null && `score ${d.qualifier_score}`, d.qa_status === 'passed' && 'QA passed'].filter(Boolean).join(' · ')}</span></div>
                    </a>
                  </li>
                ))}
              </ul>
            </>
          )}
          <h3>Just now</h3>
          <ul className="ar-feed">
            {recent.map((i) => (
              <li key={i.id}><b>{i.agent}</b> {i.details || i.action}<time>{ago(i.created_at)}</time></li>
            ))}
            {!recent.length && <li>Quiet for now.</li>}
          </ul>
          <p className="ar-note">Nothing is ever sent without you.</p>
        </aside>
      )}

      <div className="ar-stage" onClick={() => (setCard(null), setFocus(null))}>
        <div className="ar-floor" style={{ transform: `translate(-50%,-50%) rotateX(56deg) rotateZ(-38deg) scale(${zoom}) ${camera}` }}>
          {Array.from({ length: 6 }, (_, i) => {
            const w = wings.find((x) => x.slot === i);
            if (!w) return <div key={i} className="ar-tile ar-empty" />;
            const ds = wingDesks(w);
            const spots = w.key === 'command' ? COMMAND_SPOTS : SPOTS[Math.min(5, Math.max(1, ds.length))];
            return (
              <div key={w.key} style={{ '--wing': WING_COLOR[w.key] ?? '#D4AF37' } as React.CSSProperties} className={`ar-tile ar-w-${wingStatus(w)} ${w.key === 'command' ? 'ar-command' : ''} ${focus === w.key ? 'ar-sel' : ''}`}
                onClick={(e) => (e.stopPropagation(), setFocus(w.key))}>
                <div className="ar-wall ar-wall-back" />
                <div className="ar-wall ar-wall-left" />
                <div className="ar-plate">{w.name}</div>
                {ds.slice(0, 5).map((d, j) => {
                  const chief = d.agent.name === 'Alfred';
                  const [x, y] = spots[j] ?? [50, 50];
                  return (
                    <div key={d.agent.name} data-agent={d.agent.name} className={`ar-desk ar-${d.status} ${chief ? 'ar-chief' : ''} ${card === d.agent.name ? 'ar-picked' : ''}`} style={{ left: `${x}%`, top: `${y}%` }}
                      role="button" tabIndex={0} aria-label={`${d.agent.name}: ${label(d.status, d)}`}
                      onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.stopPropagation(); setFocus(w.key); setCard(d.agent.name); } }}
                      onClick={(e) => (e.stopPropagation(), setFocus(w.key), setCard(d.agent.name))}>
                      <div className="ar-rug" />
                      <div className="ar-bill">
                        {needsOk(d) && <span className="ar-ok-pill">⌛ Needs your OK</span>}
                        {chief ? <img className="ar-logo" src="/gamma-mark.png" alt="" /> : <Figure status={d.status} />}
                        <div className="ar-tag">
                          <b>{d.agent.name}</b>
                          <span>{label(d.status, d)}</span>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            );
          })}
        </div>
      </div>

      {sel && (
        <aside className="ar-card" aria-label={`${sel.agent.name} details`}>
          <button className="ar-x" onClick={() => setCard(null)} aria-label="Close card">
            <X size={18} />
          </button>
          <small className={`ar-pill ar-${sel.status}`}>{label(sel.status, sel)}</small>
          <h2>{sel.agent.name}</h2>
          <p className="ar-role">{sel.agent.role}{sel.wing ? ` · ${sel.wing.name}` : ''}</p>
          {sel.agent.skills?.length ? <p className="ar-role">Skills: {sel.agent.skills.join(', ')}</p> : null}
          <p className="ar-role">Model: {sel.agent.model ?? 'Alfred’s brain'}</p>
          {sel.status === 'soon' ? (
            <p className="ar-role">Not built yet. This desk lights up the moment it logs its first job in Gamma HQ.</p>
          ) : sel.rows.length ? (
            sel.rows.map((a) => (
              <dl key={a.agent} className="ar-now">
                <dt>Doing now</dt>
                <dd>{a.last_action}{a.last_details ? `: ${a.last_details}` : ''}</dd>
                <dt>Last run</dt>
                <dd>{ago(a.last_at)}</dd>
                <dt>Today</dt>
                <dd>{a.actions_24h ?? 0} actions in 24 h</dd>
              </dl>
            ))
          ) : (
            <p className="ar-role">Built and ready. No activity logged yet.</p>
          )}
          {sel.status !== 'soon' && (
            <>
              <h3>Last 10 actions</h3>
              <ol className="ar-log">
                {sel.items.slice(0, 10).map((i) => (
                  <li key={i.id}>
                    <span>{ago(i.created_at)}</span>
                    {i.action}
                    {i.details ? ` · ${i.details}` : ''}
                  </li>
                ))}
                {!sel.items.length && <li>Nothing logged yet.</li>}
              </ol>
            </>
          )}
        </aside>
      )}

      {fw && !sel && (
        <aside className="ar-card ar-wingpanel" aria-label={`${fw.name}: live`}>
          <button className="ar-x" onClick={() => setFocus(null)} aria-label="Close wing">
            <X size={18} />
          </button>
          <small className={`ar-pill ar-${wingStatus(fw)}`}>{feed.live ? 'live · every 2 min' : 'practice data'}</small>
          <h2>{fw.name}</h2>
          <p className="ar-role">{fw.blurb}</p>
          {wingDesks(fw).map((d) => (
            <section key={d.agent.name} className={`ar-agentrow ar-${d.status}`}>
              <button className="ar-agenthead" onClick={() => setCard(d.agent.name)}>
                <b>{d.agent.name}</b>
                <span>{label(d.status, d)}{d.rows[0]?.actions_24h != null ? ` · ${d.rows[0].actions_24h} today` : ''}</span>
              </button>
              {d.rows[0] && <p className="ar-doing">{d.rows[0].last_action}{d.rows[0].last_details ? `: ${d.rows[0].last_details}` : ''}</p>}
              {d.items.length > 0 && (
                <ol className="ar-log ar-mini">
                  {d.items.slice(0, 5).map((i) => (
                    <li key={i.id}><span>{ago(i.created_at)}</span>{i.details || i.action}</li>
                  ))}
                </ol>
              )}
              {d.status === 'soon' && <p className="ar-doing">Coming soon.</p>}
            </section>
          ))}
        </aside>
      )}

      <div className="ar-packets" ref={packetsRef} aria-hidden />

      <section className={`ar-tray ${tray ? 'ar-tray-open' : ''}`} aria-label="Waiting for your OK">
        <button className="ar-tray-head" onClick={() => setTray(!tray)} aria-expanded={tray}>
          YOUR OK <span className="ar-badge">{asks.length}</span>
          <small>{asks.length ? 'tap to see what’s waiting' : 'nothing waiting'}</small>
        </button>
        {tray && (
          <ul className="ar-tray-list">
            {asks.map((x, k) => (
              <li key={k}>
                <button onClick={() => setOpenOk(openOk === k ? null : k)} aria-expanded={openOk === k}>
                  <b>{x.title}</b>
                  <span>{x.agent}{openOk === k ? '' : ` · ${x.detail.slice(0, 60)}${x.detail.length > 60 ? '…' : ''}`}</span>
                  {openOk === k && <p>{x.detail}</p>}
                </button>
              </li>
            ))}
            {!asks.length && <li className="ar-tray-empty">All clear, sir.</li>}
          </ul>
        )}
      </section>

      <nav className="ar-tour" aria-label="Tour the office">
        <button className={!focus ? 'ar-on' : ''} onClick={() => (setFocus(null), setCard(null))}>Overview</button>
        {[WINGS[0], ...WINGS.slice(1).sort((p, q) => p.slot - q.slot)].map((w) => (
          <button key={w.key} className={`${focus === w.key ? 'ar-on' : ''} ar-dot-${wingStatus(w)}`} onClick={() => (setFocus(w.key), setCard(null))} title={w.blurb}>
            {w.name}
          </button>
        ))}
      </nav>
    </div>
  );
}

const CSS = `
.ar{position:fixed;inset:0;z-index:60;display:flex;flex-direction:column;color:#F4F1EA;
  background:radial-gradient(ellipse at 50% 40%,#13294a 0%,#0A192F 60%,#050d1a 100%);font:15px/1.5 "Segoe UI Variable","Segoe UI",system-ui,sans-serif;
  animation:ar-in .45s cubic-bezier(.2,.8,.2,1)}
@keyframes ar-in{from{opacity:0;transform:scale(1.03)}}
.ar-top{position:relative;z-index:3;display:flex;align-items:center;gap:16px;padding:18px 24px}
.ar-top h1{margin:0;font:600 30px/1.1 "Playfair Display",Georgia,"Times New Roman",serif;color:#D4AF37;letter-spacing:.02em}
.ar-top p{margin:4px 0 0;font:12px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.14em;text-transform:uppercase;color:#9FB0C8}
.ar-demo{margin-left:auto;padding:6px 12px;border:1px solid #FFB020;border-radius:999px;color:#FFB020;font:600 11px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.12em}
.ar-x{margin-left:auto;display:grid;place-items:center;width:40px;height:40px;border-radius:12px;border:1px solid rgba(212,175,55,.35);background:rgba(10,25,47,.6);color:#F4F1EA;cursor:pointer}
.ar-demo+.ar-x{margin-left:0}
.ar-x:hover{border-color:#D4AF37}
.ar-stage{position:relative;flex:1;min-height:0;perspective:1900px;perspective-origin:50% 30%;overflow:hidden}
.ar-floor{position:absolute;left:50%;top:50%;width:900px;height:600px;display:grid;grid-template:repeat(2,1fr)/repeat(3,1fr);
  transform-style:preserve-3d;transition:transform 1.1s cubic-bezier(.2,.8,.2,1);
  background:linear-gradient(rgba(212,175,55,.07) 1px,transparent 1px) 0 0/60px 60px,linear-gradient(90deg,rgba(212,175,55,.07) 1px,transparent 1px) 0 0/60px 60px,#0c1d36;
  box-shadow:0 0 0 2px rgba(212,175,55,.35),0 0 120px rgba(212,175,55,.12)}
.ar-tile{position:relative;transform-style:preserve-3d;border:1px solid rgba(212,175,55,.2);cursor:pointer;transition:background .4s}
.ar-tile:hover{background:rgba(212,175,55,.05)}
.ar-empty{cursor:default;pointer-events:none;border-color:rgba(212,175,55,.06)}
.ar-command{background:radial-gradient(circle at 50% 50%,rgba(212,175,55,.16),transparent 65%)}
.ar-sel{background:rgba(212,175,55,.08);box-shadow:inset 0 0 0 2px rgba(212,175,55,.8)}
.ar-wall{position:absolute;background:linear-gradient(to top,rgba(212,175,55,.2),rgba(212,175,55,.02));border:1px solid rgba(212,175,55,.32);pointer-events:none}
.ar-wall-back{left:0;top:0;width:100%;height:40px;transform-origin:top;transform:rotateX(90deg)}
.ar-wall-left{left:0;top:0;width:40px;height:100%;transform-origin:left;transform:rotateY(-90deg)}
.ar-plate{position:absolute;left:10px;bottom:8px;font:600 17px/1 "Playfair Display",Georgia,serif;color:var(--wing,#D4AF37);opacity:.85;letter-spacing:.04em;pointer-events:none}
.ar-desk{position:absolute;width:0;height:0;transform-style:preserve-3d;--ar-c:var(--wing,#D4AF37)}
.ar-rug{position:absolute;left:-46px;top:-46px;width:92px;height:92px;border-radius:50%;background:radial-gradient(circle,color-mix(in srgb,var(--ar-c) 40%,transparent),transparent 70%);opacity:.45}
.ar-chief .ar-rug{left:-120px;top:-120px;width:240px;height:240px;opacity:.75;animation:ar-rug 4s ease-in-out infinite}
.ar-bill{position:absolute;left:-60px;top:-150px;width:120px;height:150px;transform-origin:50% 100%;transform:rotateZ(38deg) rotateX(-56deg);
  display:flex;flex-direction:column;align-items:center;justify-content:flex-end;cursor:pointer}
.ar-chief .ar-bill{left:-80px;top:-200px;width:160px;height:200px}
.ar-fig{width:86px;height:93px;overflow:visible;filter:drop-shadow(0 0 8px color-mix(in srgb,var(--ar-c) 45%,transparent))}
.ar-logo{width:120px;height:120px;margin-bottom:6px;filter:drop-shadow(0 0 22px rgba(212,175,55,.75));animation:ar-breathe 4s ease-in-out infinite}
.ar-tag{display:flex;flex-direction:column;align-items:center;padding:2px 8px;border-radius:8px;background:rgba(10,25,47,.85);border:1px solid color-mix(in srgb,var(--ar-c) 50%,transparent);max-width:150px}
.ar-tag b{font:600 12.5px/1.25 "Playfair Display",Georgia,serif;color:var(--ar-c);white-space:nowrap}
.ar-tag span{font:8.5px/1.4 "Cascadia Mono",Consolas,monospace;letter-spacing:.08em;text-transform:uppercase;color:#C9D3E2;white-space:nowrap}
.ar-chief .ar-tag b{font-size:16px}
.ar-chief .ar-tag span{font-size:10px}
.ar-picked .ar-tag{box-shadow:0 0 0 2px #D4AF37,0 0 18px rgba(212,175,55,.6)}
.ar-idle{--ar-c:color-mix(in srgb,var(--wing,#D4AF37) 78%,#0A192F)}
.ar-idle .ar-fig{opacity:.7}
.ar-idle .ar-rug{opacity:.18}
.ar-soon{--ar-c:#3C4C66}
.ar-soon .ar-fig{opacity:.55;filter:none}
.ar-soon .ar-rug{opacity:0}
.ar-soon .ar-tag{border-style:dashed}
.ar-soon .ar-tag b{color:#7D8CA5}
.ar-working .ar-head{animation:ar-bob 1.6s ease-in-out infinite}
.ar-working .ar-rug{animation:ar-rug 2.4s ease-in-out infinite}
.ar-working .ar-screen{animation:ar-screen 1.2s ease-in-out infinite}
.ar-line{animation:ar-type 1.05s steps(4) infinite}
.ar-waiting{--ar-c:var(--wing,#D4AF37)}
.ar-waiting .ar-rug{opacity:.7;animation:ar-rug 1.4s ease-in-out infinite}
@keyframes ar-bob{50%{transform:translateY(-3px)}}
@keyframes ar-rug{50%{opacity:.9;transform:scale(1.1)}}
@keyframes ar-screen{50%{fill:#132c52}}
@keyframes ar-type{0%{opacity:.25}50%{opacity:1}}
@keyframes ar-breathe{50%{filter:drop-shadow(0 0 36px rgba(212,175,55,.95));transform:translateY(-4px)}}
.ar-card{position:absolute;z-index:4;right:22px;top:90px;bottom:84px;width:min(380px,calc(100% - 44px));overflow-y:auto;padding:20px 22px;
  border-radius:16px;border:1px solid rgba(212,175,55,.45);background:rgba(10,25,47,.93);backdrop-filter:blur(10px);box-shadow:0 20px 60px rgba(0,0,0,.5);
  animation:ar-card .35s cubic-bezier(.2,.8,.2,1)}
@keyframes ar-card{from{opacity:0;transform:translateX(20px)}}
.ar-card .ar-x{position:absolute;right:14px;top:14px;width:34px;height:34px}
.ar-card h2{margin:10px 0 2px;font:600 28px/1.1 "Playfair Display",Georgia,serif;color:#D4AF37}
.ar-card h3{margin:18px 0 8px;font:600 11px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.18em;text-transform:uppercase;color:#D4AF37}
.ar-role{margin:0 0 10px;color:#9FB0C8;font-size:14px}
.ar-pill{display:inline-block;padding:3px 10px;border-radius:999px;font:600 10px/1.4 "Cascadia Mono",Consolas,monospace;letter-spacing:.14em;text-transform:uppercase;
  border:1px solid var(--ar-c,#D4AF37);color:var(--ar-c,#D4AF37)}
.ar-pill.ar-working{--ar-c:#D4AF37}.ar-pill.ar-idle{--ar-c:#B8973A}.ar-pill.ar-soon{--ar-c:#7D8CA5}.ar-pill.ar-waiting{--ar-c:#FFB020}
.ar-now{display:grid;grid-template-columns:auto 1fr;gap:6px 14px;margin:10px 0;padding:12px;border-radius:12px;background:rgba(212,175,55,.06);border:1px solid rgba(212,175,55,.18)}
.ar-now dt{font:11px/1.6 "Cascadia Mono",Consolas,monospace;letter-spacing:.1em;text-transform:uppercase;color:#9FB0C8}
.ar-now dd{margin:0;font-size:14px}
.ar-log{margin:0;padding:0;list-style:none;display:flex;flex-direction:column;gap:8px;font-size:13.5px}
.ar-log li{padding:8px 10px;border-left:2px solid rgba(212,175,55,.5);background:rgba(255,255,255,.02)}
.ar-log span{display:block;font:10.5px/1.4 "Cascadia Mono",Consolas,monospace;color:#9FB0C8;letter-spacing:.08em}
.ar-tour{position:relative;z-index:3;display:flex;gap:8px;justify-content:center;flex-wrap:wrap;padding:14px 18px 20px}
.ar-tour button{padding:8px 16px;border-radius:999px;border:1px solid rgba(212,175,55,.35);background:rgba(10,25,47,.7);color:#F4F1EA;cursor:pointer;
  font:500 13px/1 "Segoe UI",system-ui,sans-serif;transition:border-color .2s,background .2s}
.ar-tour button:hover{border-color:#D4AF37}
.ar-tour button.ar-on{background:#D4AF37;color:#0A192F;border-color:#D4AF37;font-weight:600}
.ar-tour button[class*=ar-dot-]::before{content:"";display:inline-block;width:7px;height:7px;margin-right:7px;border-radius:50%;background:#3C4C66;vertical-align:1px}
.ar-tour button.ar-dot-idle::before{background:#B8973A}
.ar-tour button.ar-dot-working::before{background:#D4AF37;box-shadow:0 0 8px #D4AF37}
.ar-tour button.ar-dot-waiting::before{background:#FFB020;box-shadow:0 0 8px #FFB020}

.ar-today{position:absolute;z-index:4;left:22px;top:96px;bottom:84px;width:280px;box-sizing:border-box;overflow-x:hidden;overflow-y:auto;padding:18px 18px 14px;border-radius:16px;
  background:rgba(10,25,47,.78);border:1px solid rgba(212,175,55,.28);backdrop-filter:blur(10px);box-shadow:0 18px 50px rgba(0,0,0,.4);animation:ar-card .5s .2s both}
.ar-today h2{margin:0 0 12px;font:600 20px/1.1 "Playfair Display",Georgia,serif;color:#D4AF37}
.ar-today h3{margin:16px 0 8px;font:600 10.5px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.16em;text-transform:uppercase;color:#9FB0C8}
.ar-stats{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:0}
.ar-stats div{padding:10px 12px;border-radius:12px;background:rgba(212,175,55,.06);border:1px solid rgba(212,175,55,.16)}
.ar-stats dt{font-size:11.5px;color:#9FB0C8}
.ar-stats dd{margin:2px 0 0;font:600 22px/1.1 "Playfair Display",Georgia,serif;color:#F4F1EA;font-variant-numeric:tabular-nums}
.ar-stats .ar-hot{border-color:#FFB020}.ar-stats .ar-hot dd{color:#FFB020}
.ar-demos,.ar-feed{list-style:none;margin:0;padding:0;display:grid;gap:6px}
.ar-demos a{display:block;padding:9px 12px;border-radius:10px;border:1px solid rgba(212,175,55,.2);color:#F4F1EA;text-decoration:none;transition:border-color .2s,background .2s}
.ar-demos a:hover,.ar-demos a:focus-visible{border-color:#D4AF37;background:rgba(212,175,55,.08);outline:none}
.ar-demos a{display:flex;align-items:center;gap:10px}.ar-demo-txt{min-width:0}
.ar-thumb{flex:none;width:56px;height:42px;border-radius:6px;object-fit:cover;background:#13294a}
.ar-demos a::after{content:'';display:block;clear:both}
.ar-demos b{display:block;font-weight:600}.ar-demos span{font-size:12px;color:#9FB0C8}
.ar-feed li{position:relative;min-width:0;overflow-wrap:anywhere;padding:6px 0 6px 12px;font-size:13px;line-height:1.4;color:#C9D3E2;border-left:2px solid rgba(212,175,55,.35)}
.ar-feed b{color:#D4AF37;font-weight:600}
.ar-feed time{display:block;font:11px/1.2 "Cascadia Mono",Consolas,monospace;color:#7F8FA8;margin-top:2px}
.ar-note{margin:14px 0 0;font-size:11.5px;color:#7F8FA8}
@media (min-width:1101px){.ar-has-today .ar-floor{left:calc(50% + 150px)}}
@media (max-width:1100px){.ar-today{display:none}}
.ar-desk:focus-visible{outline:none}.ar-desk:focus-visible .ar-tag{outline:2px solid #D4AF37;outline-offset:3px}
@media (max-width:760px){.ar-card{top:auto;height:55%;right:12px;left:12px;width:auto}}
.ar-floor{background:linear-gradient(rgba(212,175,55,.13) 1px,transparent 1px) 0 0/60px 60px,linear-gradient(90deg,rgba(212,175,55,.13) 1px,transparent 1px) 0 0/60px 60px,#0c1d36}
.ar-screen{filter:drop-shadow(0 0 5px var(--ar-c))}
.ar-eye{filter:drop-shadow(0 0 3px #FFF4C8);animation:ar-blink 5s infinite}
.ar-working .ar-arm{animation:ar-typing .45s ease-in-out infinite alternate;transform-origin:54px 76px}
.ar-working .ar-bot{animation:ar-bob 1.6s ease-in-out infinite}
.ar-working .ar-ant,.ar-waiting .ar-ant{animation:ar-ant 1.2s ease-in-out infinite}
.ar-soon .ar-screen{filter:none}
@keyframes ar-blink{0%,92%,100%{transform:scaleY(1)}95%{transform:scaleY(.1)}}
@keyframes ar-typing{to{transform:rotate(9deg)}}
@keyframes ar-ant{50%{opacity:.35}}
.ar-ok-pill{margin-bottom:4px;padding:2px 9px;border-radius:999px;border:1.5px solid #D4AF37;background:rgba(10,25,47,.9);color:#F4D77A;
  font:600 10px/1.5 "Segoe UI",system-ui,sans-serif;white-space:nowrap;box-shadow:0 0 12px rgba(212,175,55,.55);animation:ar-float 2.4s ease-in-out infinite}
@keyframes ar-float{50%{transform:translateY(-4px)}}
.ar-packets{position:fixed;inset:0;pointer-events:none;z-index:5}
.ar-packet{position:absolute;left:-7px;top:-5px;width:14px;height:10px;border-radius:2px;background:#F4D77A;
  box-shadow:0 0 10px #D4AF37,0 0 22px rgba(212,175,55,.7);will-change:transform,opacity}
.ar-packet.ar-faint{width:7px;height:7px;border-radius:50%;left:-3px;top:-3px;background:#D4AF37;box-shadow:0 0 8px rgba(212,175,55,.6);opacity:.5}
.ar-wingpanel .ar-agentrow{margin:10px 0;padding:10px 12px;border-radius:12px;border:1px solid rgba(212,175,55,.18);background:rgba(212,175,55,.04)}
.ar-wingpanel .ar-agentrow.ar-soon{opacity:.55}
.ar-agenthead{all:unset;display:flex;justify-content:space-between;gap:10px;width:100%;cursor:pointer}
.ar-agenthead b{font:600 16px/1.3 "Playfair Display",Georgia,serif;color:#D4AF37}
.ar-agenthead span{font:10px/1.8 "Cascadia Mono",Consolas,monospace;letter-spacing:.08em;text-transform:uppercase;color:#9FB0C8;text-align:right}
.ar-agenthead:focus-visible{outline:2px solid #D4AF37;outline-offset:3px;border-radius:6px}
.ar-doing{margin:4px 0 6px;font-size:13.5px;color:#F4F1EA}
.ar-mini{gap:4px;font-size:12.5px}.ar-mini li{padding:4px 8px}
.ar-tray{position:absolute;z-index:4;left:50%;bottom:66px;transform:translateX(-50%);width:min(560px,calc(100% - 24px));border-radius:14px;
  border:1px solid rgba(212,175,55,.45);background:rgba(10,25,47,.94);backdrop-filter:blur(10px);box-shadow:0 0 0 1px rgba(212,175,55,.1),0 -8px 40px rgba(0,0,0,.4)}
.ar-tray-head{all:unset;box-sizing:border-box;display:flex;align-items:center;gap:10px;width:100%;padding:10px 16px;cursor:pointer;
  font:700 15px/1 "Cascadia Mono",Consolas,monospace;letter-spacing:.2em;color:#D4AF37}
.ar-tray-head small{margin-left:auto;font:400 11px/1 "Segoe UI",system-ui,sans-serif;letter-spacing:0;color:#9FB0C8}
.ar-tray-head:focus-visible{outline:2px solid #D4AF37;outline-offset:-2px;border-radius:14px}
.ar-badge{display:grid;place-items:center;min-width:24px;height:24px;padding:0 6px;border-radius:999px;background:#D4AF37;color:#0A192F;font:700 13px/1 "Segoe UI",system-ui,sans-serif;letter-spacing:0}
.ar-tray-list{list-style:none;margin:0;padding:0 10px 10px;display:grid;gap:6px;max-height:40vh;overflow-y:auto}
.ar-tray-list button{all:unset;box-sizing:border-box;display:block;width:100%;padding:10px 12px;border-radius:10px;border:1px solid rgba(212,175,55,.22);background:rgba(212,175,55,.05);cursor:pointer}
.ar-tray-list button:hover,.ar-tray-list button:focus-visible{border-color:#D4AF37}
.ar-tray-list b{display:block;font:600 15px/1.3 "Playfair Display",Georgia,serif;color:#F4F1EA}
.ar-tray-list span{font-size:12px;color:#9FB0C8}
.ar-tray-list p{margin:6px 0 0;font-size:13px;color:#C9D3E2}
.ar-tray-empty{padding:8px 12px;color:#9FB0C8;font-size:13px}
@media (prefers-reduced-motion:reduce){.ar,.ar *{animation:none!important;transition:none!important}}
`;
