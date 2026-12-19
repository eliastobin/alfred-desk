import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { ChevronDown, Copy, ExternalLink, Trash2, X } from 'lucide-react';
import { authHeaders } from '../lib/api';
import { hub } from '../lib/phone';
import { Decide } from './JobBar';

// Screenshots, pages and files Alfred shows the user (server: ultron/server/outputs.py).
type Output = { id: string; title: string; name: string; kind: 'image' | 'page' | 'text'; ts: number; text?: string; decision?: 'pending' | 'approved' | 'denied' };

const src = (o: Output) => `${hub()}/v1/ultron/outputs/view/${o.id}/${encodeURIComponent(o.name)}`;

function ago(ts: number): string {
  const s = Math.max(0, Date.now() / 1000 - ts);
  return s < 60 ? 'now' : s < 3600 ? `${Math.floor(s / 60)}m ago` : `${Math.floor(s / 3600)}h ago`;
}

export function OutputsPanel({ folded, onFold }: { folded: boolean; onFold: () => void }) {
  const [items, setItems] = useState<Output[]>([]);
  const [open, setOpen] = useState<Output | null>(null);
  const [copied, setCopied] = useState(false);
  const loaded = useRef(false);

  useEffect(() => {
    let alive = true;
    const load = () =>
      fetch(hub() + '/v1/ultron/outputs', { headers: authHeaders() })
        .then((r) => (r.ok ? r.json() : { outputs: [] }))
        .then((d) => {
          if (!alive) return;
          setItems((old) => {
            const next: Output[] = d.outputs ?? [];
            // A new output arrived: open it straight away.
            if (loaded.current && next[0] && next[0].id !== old[0]?.id) setOpen(next[0]);
            loaded.current = true;
            return next;
          });
        })
        .catch(() => {});
    load();
    const t = setInterval(load, 3000);
    return () => { alive = false; clearInterval(t); };
  }, []);

  useEffect(() => {
    if (!open) return;
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(null);
    window.addEventListener('keydown', esc);
    return () => window.removeEventListener('keydown', esc);
  }, [open]);

  const copy = (text: string) => {
    void navigator.clipboard.writeText(text).then(() => { setCopied(true); setTimeout(() => setCopied(false), 1500); });
  };
  const remove = (o: Output) => {
    void fetch(`${hub()}/v1/ultron/outputs/${o.id}`, { method: 'DELETE', headers: authHeaders() });
    setItems((l) => l.filter((i) => i.id !== o.id));
    setOpen(null);
  };

  return (
    <>
      <style>{CSS}</style>
      <aside className={`jv-panel jv-out ${folded ? 'jv-folded' : ''}`} aria-label="Outputs">
        <button className="jv-fold" onClick={onFold} aria-expanded={!folded}>
          <h2>Outputs</h2>
          <span className="jv-sum">{items.length ? `${items.length} item${items.length > 1 ? 's' : ''}` : 'empty'}</span>
          <ChevronDown className="jv-chev" size={16} aria-hidden />
        </button>
        <div className="jv-body" inert={folded}>
          <div>
            <ul className="jv-out-list">
              {items.map((o) => (
                <li key={o.id}>
                  <button onClick={() => setOpen(o)} title={o.name}>
                    {o.kind === 'image' ? <img src={src(o)} alt="" loading="lazy" /> : <span className="jv-out-tag">{o.kind === 'page' ? 'PAGE' : 'TEXT'}</span>}
                    <span className="jv-out-name">{o.title}</span>
                    <time>{ago(o.ts)}</time>
                  </button>
                  {o.decision === 'pending' && <div className="jv-out-dec"><Decide id={o.id} /></div>}
                  {o.decision && o.decision !== 'pending' && <div className="jv-out-dec"><span className={`jv-dec-tag jv-dec-${o.decision}`}>{o.decision === 'approved' ? 'Approved' : 'Denied'}</span></div>}
                </li>
              ))}
              {!items.length && <li className="jv-hint">Screenshots, pages and prompts Alfred shows you appear here.</li>}
            </ul>
          </div>
        </div>
      </aside>

      {open && createPortal(
        <div className="jv-viewer" role="dialog" aria-label={open.title} onClick={() => setOpen(null)}>
          <div className="jv-viewer-box" onClick={(e) => e.stopPropagation()}>
            <header>
              <b>{open.title}</b>
              {open.decision === 'pending' && <Decide key={open.id} id={open.id} />}
              {open.kind === 'text' && open.text != null && (
                <button className="jv-viewer-main" onClick={() => copy(open.text ?? '')}><Copy size={15} /> {copied ? 'Copied' : 'Copy'}</button>
              )}
              <a href={src(open)} target="_blank" rel="noreferrer" title="Open in a new window"><ExternalLink size={16} /></a>
              <button onClick={() => remove(open)} title="Remove from Outputs"><Trash2 size={16} /></button>
              <button onClick={() => setOpen(null)} title="Close (Esc)"><X size={18} /></button>
            </header>
            <div className="jv-viewer-body">
              {open.kind === 'image' && <img src={src(open)} alt={open.title} />}
              {open.kind === 'page' && <iframe src={src(open)} title={open.title} sandbox="allow-scripts allow-forms allow-popups" />}
              {open.kind === 'text' && <pre>{open.text}</pre>}
            </div>
          </div>
        </div>,
        document.body,
      )}
    </>
  );
}

const CSS = `
.jv-out-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:6px;max-height:260px;overflow-y:auto;scrollbar-width:thin}
.jv-out-list button{all:unset;box-sizing:border-box;cursor:pointer;width:100%;display:grid;grid-template-columns:48px 1fr auto;align-items:center;gap:10px;padding:6px;border-radius:8px;border:1px solid transparent;transition:border-color .2s,background .2s}
.jv-out-list button:hover,.jv-out-list button:focus-visible{border-color:var(--acc);background:color-mix(in srgb,var(--acc) 8%,transparent)}
.jv-out-dec{padding:2px 6px 4px 64px}
.jv-dec-tag{font:600 11px "Cascadia Mono",Consolas,monospace;padding:3px 8px;border-radius:6px}.jv-dec-approved{color:#3ddc84;border:1px solid #3ddc8466}.jv-dec-denied{color:#ff8a8a;border:1px solid #ff5a5a66}
.jv-viewer header .jv-dec-yes{background:#3ddc84;color:#06240f;font-weight:600;padding:6px 14px}.jv-viewer header .jv-dec-no{border:1px solid #ff5a5a99;color:#ffd0d0;padding:6px 14px}
.jv-out-list .jv-dec button{all:unset;box-sizing:border-box;cursor:pointer;width:auto;display:inline-block;padding:3px 12px;border-radius:8px;font:600 11px system-ui,sans-serif}
.jv-out-list .jv-dec-yes{background:#3ddc84;color:#06240f}.jv-out-list .jv-dec-no{border:1px solid #ff5a5a99;color:#ffd0d0}
.jv-out-list img{width:48px;height:30px;object-fit:cover;border-radius:4px}
.jv-out-tag{width:48px;text-align:center;font:600 9px/30px "Cascadia Mono",Consolas,monospace;letter-spacing:.1em;color:var(--acc);border:1px solid var(--line);border-radius:4px}
.jv-out-name{font-size:12px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.jv-out-list time{font:10px "Cascadia Mono",Consolas,monospace;color:var(--muted)}
.jv-viewer{position:fixed;inset:0;z-index:9999;display:grid;place-items:center;padding:4vh 4vw;background:rgba(4,10,24,.72);backdrop-filter:blur(6px);animation:jv-out-in .2s ease}
.jv-viewer-box{width:100%;height:100%;display:flex;flex-direction:column;border:1px solid #c9a24a66;border-radius:14px;overflow:hidden;background:#0b1a33;box-shadow:0 20px 80px rgba(0,0,0,.6)}
.jv-viewer header{display:flex;align-items:center;gap:8px;padding:10px 14px;border-bottom:1px solid #c9a24a33;color:#e8dcc0}
.jv-viewer header b{flex:1;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.jv-viewer header button,.jv-viewer header a{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:6px;padding:6px 8px;border-radius:8px;color:#e8dcc0}
.jv-viewer header button:hover,.jv-viewer header a:hover{background:#c9a24a22}
.jv-viewer header .jv-viewer-main{background:#c9a24a;color:#0b1a33;font-weight:600;padding:6px 14px}
.jv-viewer header .jv-viewer-main:hover{background:#dcb75e}
.jv-viewer-body{flex:1;min-height:0;overflow:auto;display:grid;place-items:center}
.jv-viewer-body img{max-width:100%;max-height:100%;object-fit:contain}
.jv-viewer-body iframe{width:100%;height:100%;border:0;background:#fff}
.jv-viewer-body pre{align-self:start;justify-self:stretch;margin:0;padding:18px 22px;white-space:pre-wrap;font:13px/1.55 "Cascadia Mono",Consolas,monospace;color:#e8dcc0}
@keyframes jv-out-in{from{opacity:0}to{opacity:1}}
@media (prefers-reduced-motion:reduce){.jv-viewer{animation:none}.jv-out-list button{transition:none}}
`;
