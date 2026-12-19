import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { RotateCcw, X } from 'lucide-react';
import { authHeaders } from '../lib/api';
import { hub } from '../lib/phone';

// "Working on" card, top centre of the HUD, for long background jobs (server: ultron/server/jobs.py).
// Shows the job, its step and part, a heartbeat, and the words the local model is writing right now.
// Click the title for the full log and output.
export type Job = {
  job: string | null; label?: string; step?: number; steps?: number; step_name?: string; part?: number; parts?: number;
  detail?: string; state?: string; stuck?: boolean; age?: number; live_text?: string; decision_id?: string | null; log_text?: string; output_text?: string;
};

/** Polls the job status every 1.5 s (`full` adds the log and output). */
export function useJob(full = false): Job | null {
  const [job, setJob] = useState<Job | null>(null);
  useEffect(() => {
    let alive = true;
    const load = () =>
      fetch(`${hub()}/v1/ultron/job${full ? '?full=1' : ''}`, { headers: authHeaders() })
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => { if (alive) setJob(d); })
        .catch(() => {});
    load();
    const t = setInterval(load, 1500);
    return () => { alive = false; clearInterval(t); };
  }, [full]);
  return job;
}

/** A running job, or a finished one still waiting for Approve / Deny (others hide 10 minutes after finishing). */
export const jobActive = (j: Job | null): j is Job =>
  !!j?.job && !(j.state === 'done' && (j.age ?? 0) > 600 && !j.decision_id);

/** Records Approve / Deny for an Outputs item (server: outputs.py, written to decisions.jsonl). */
export const decide = (id: string, decision: 'approved' | 'denied') =>
  fetch(`${hub()}/v1/ultron/outputs/${id}/decide`, {
    method: 'POST', headers: { ...authHeaders(), 'Content-Type': 'application/json' }, body: JSON.stringify({ decision }),
  });

/** Approve and Deny buttons, used on the job card and on Outputs items. */
export function Decide({ id, onDone }: { id: string; onDone?: (d: 'approved' | 'denied') => void }) {
  const [sent, setSent] = useState<string | null>(null);
  const go = (d: 'approved' | 'denied') => { setSent(d); void decide(id, d).then(() => onDone?.(d)); };
  if (sent) return <span className={`jv-dec-tag jv-dec-${sent}`}>{sent === 'approved' ? 'Approved' : 'Denied'}</span>;
  return (
    <span className="jv-dec">
      <button className="jv-dec-yes" onClick={(e) => { e.stopPropagation(); go('approved'); }}>Approve</button>
      <button className="jv-dec-no" onClick={(e) => { e.stopPropagation(); go('denied'); }}>Deny</button>
    </span>
  );
}

/** "Step 2/5 What worked · part 26/32 · Ampstead 30 Nov" */
export function jobLine(j: Job): string {
  const bits = [`Step ${j.step ?? 1}/${j.steps ?? 5} ${j.step_name ?? ''}`.trim()];
  if (j.parts) bits.push(`part ${j.part ?? 0}/${j.parts}`);
  if (j.detail) bits.push(j.detail.replace(/(\d{4})-(\d{2})-(\d{2})/, (_, y, m, d) =>
    new Date(+y, +m - 1, +d).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })));
  return bits.join(' · ');
}

export function JobBar({ job }: { job: Job | null }) {
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const liveRef = useRef<HTMLPreElement>(null);

  useEffect(() => {
    if (liveRef.current) liveRef.current.scrollTop = liveRef.current.scrollHeight;
  }, [job?.live_text]);

  if (!jobActive(job)) return null;
  const done = job.state === 'done';
  const failed = job.state === 'failed';
  const bad = !!job.stuck || failed;
  const word = done ? 'Done' : failed ? 'Failed' : job.stuck ? `Stuck · ${Math.floor((job.age ?? 0) / 60)}m` : 'Updating';
  const pct = done ? 100 : job.steps ? (((job.step ?? 1) - 1 + (job.parts ? (job.part ?? 0) / job.parts : 0)) / job.steps) * 100 : 0;

  const restart = () => {
    setBusy(true);
    void fetch(`${hub()}/v1/ultron/job/restart`, { method: 'POST', headers: authHeaders() }).finally(() => setTimeout(() => setBusy(false), 4000));
  };

  return createPortal(
    <>
      <style>{CSS}</style>
      <section className={`jv-job ${bad ? 'jv-job-bad' : done ? 'jv-job-done' : ''}`} role="status" aria-live="polite" aria-label="Background job">
        <header>
          <button className="jv-job-title" onClick={() => setOpen(true)} title="Open the full log">{job.job}</button>
          <span className="jv-job-beat"><span key={job.live_text?.length} className="jv-job-dot" />{word}</span>
          {done && job.decision_id && <Decide id={job.decision_id} />}
          {bad && (
            <button className="jv-job-restart" onClick={restart} disabled={busy} title="Restart (resumes from the last finished part)">
              <RotateCcw size={13} /> {busy ? 'Restarting…' : 'Restart'}
            </button>
          )}
        </header>
        <p className="jv-job-line">{jobLine(job)}</p>
        <span className="jv-job-track"><span style={{ width: `${pct}%` }} /></span>
        {!done && <pre ref={liveRef} className="jv-job-text">{job.live_text || 'Waiting for the model to start writing…'}</pre>}
      </section>
      {open && <JobViewer word={word} name={job.job ?? ''} onClose={() => setOpen(false)} />}
    </>,
    document.body,
  );
}

function JobViewer({ word, name, onClose }: { word: string; name: string; onClose: () => void }) {
  const full = useJob(true);
  const logRef = useRef<HTMLPreElement>(null);
  const outRef = useRef<HTMLPreElement>(null);
  useEffect(() => {
    for (const el of [logRef.current, outRef.current]) if (el) el.scrollTop = el.scrollHeight;
  }, [full?.log_text, full?.output_text]);
  return (
    <div className="jv-viewer" role="dialog" aria-label="Live job view" onClick={onClose}>
      <div className="jv-viewer-box" onClick={(e) => e.stopPropagation()}>
        <header>
          <b>{word}: {name}</b>
          <button onClick={onClose} title="Close"><X size={18} /></button>
        </header>
        <div className="jv-job-live">
          <section><h3>Live log</h3><pre ref={logRef}>{full?.log_text || '…'}</pre></section>
          <section><h3>Output so far</h3><pre ref={outRef}>{full?.output_text || 'Nothing yet.'}</pre></section>
        </div>
      </div>
    </div>
  );
}

const CSS = `
.jv-job{position:fixed;top:14px;left:50%;transform:translateX(-50%);z-index:9000;width:min(620px,46vw);padding:12px 14px;border:1px solid #c9a24a66;border-radius:14px;background:rgba(11,26,51,.94);backdrop-filter:blur(8px);color:#e8dcc0;font-size:12px;box-shadow:0 10px 30px rgba(0,0,0,.4)}
.jv-job button{all:unset;box-sizing:border-box;cursor:pointer;border-radius:8px}
.jv-job header{display:flex;align-items:center;gap:10px}
.jv-job-title{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-weight:600;font-size:14px;color:#f3e6c4}
.jv-job-title:hover,.jv-job-title:focus-visible{text-decoration:underline}
.jv-job-beat{display:inline-flex;align-items:center;gap:6px;font:11px "Cascadia Mono",Consolas,monospace;color:#3ddc84;white-space:nowrap}
.jv-job-dot{width:9px;height:9px;border-radius:50%;background:#3ddc84;animation:jv-beat 1.2s ease-out}
.jv-job-bad .jv-job-beat{color:#ff6b6b}.jv-job-bad .jv-job-dot{background:#ff5a5a;box-shadow:0 0 8px #ff5a5a;animation:none}
.jv-job-done .jv-job-beat{color:#c9a24a}.jv-job-done .jv-job-dot{background:#c9a24a;animation:none}
.jv-job-bad{border-color:#ff5a5a99}
.jv-job-line{margin:4px 0 8px;font:11px "Cascadia Mono",Consolas,monospace;color:#e8dcc0b3;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.jv-job-track{display:block;height:4px;border-radius:4px;background:#ffffff1a;overflow:hidden}
.jv-job-track span{display:block;height:100%;background:#c9a24a;transition:width .6s ease}
.jv-job-bad .jv-job-track span{background:#ff5a5a}
.jv-job-text{margin:10px 0 0;height:96px;overflow:auto;padding:8px 10px;border-radius:8px;background:#060f20;white-space:pre-wrap;word-break:break-word;font:11px/1.5 "Cascadia Mono",Consolas,monospace;color:#d9cfb5}
.jv-job-restart{display:inline-flex;align-items:center;gap:5px;padding:4px 10px;border:1px solid #ff5a5a99;color:#ffd0d0;font-size:12px}
.jv-job-restart:hover{background:#ff5a5a22}.jv-job-restart:disabled{opacity:.6;cursor:default}
.jv-job-live{flex:1;min-height:0;display:grid;grid-template-columns:1fr 1fr;gap:1px;background:#c9a24a33}
.jv-job-live section{display:flex;flex-direction:column;min-height:0;background:#0b1a33}
.jv-job-live h3{margin:0;padding:8px 14px;font:600 11px "Cascadia Mono",Consolas,monospace;letter-spacing:.08em;color:#c9a24a;text-transform:uppercase}
.jv-job-live pre{flex:1;min-height:0;overflow:auto;margin:0;padding:6px 14px 14px;white-space:pre-wrap;font:12px/1.5 "Cascadia Mono",Consolas,monospace;color:#e8dcc0}
.jv-dec{display:inline-flex;gap:6px}
.jv-dec button{all:unset;box-sizing:border-box;cursor:pointer;padding:4px 12px;border-radius:8px;font:600 12px system-ui,sans-serif}
.jv-dec-yes{background:#3ddc84;color:#06240f}.jv-dec-yes:hover{background:#5ee89c}
.jv-dec-no{border:1px solid #ff5a5a99;color:#ffd0d0}.jv-dec-no:hover{background:#ff5a5a22}
.jv-dec-tag{font:600 11px "Cascadia Mono",Consolas,monospace;padding:3px 8px;border-radius:6px}
.jv-dec-approved{color:#3ddc84;border:1px solid #3ddc8466}.jv-dec-denied{color:#ff8a8a;border:1px solid #ff5a5a66}
@keyframes jv-beat{0%{box-shadow:0 0 0 0 #3ddc84aa}100%{box-shadow:0 0 0 8px #3ddc8400}}
@media (max-width:900px){.jv-job{width:92vw}.jv-job-live{grid-template-columns:1fr}}
@media (prefers-reduced-motion:reduce){.jv-job-dot{animation:none}.jv-job-track span{transition:none}}
`;
