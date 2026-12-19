import { useCallback, useEffect, useState } from 'react';
import { authHeaders } from '../lib/api';

type Model = { id: string; provider: string; model: string; free: boolean; usable: boolean; gb?: number; big?: boolean; label?: string };

const PROVIDER_LABEL: Record<string, string> = {
  ollama: 'Ollama (this PC)',
  comfyui: 'ComfyUI (images/video, this PC)',
  lmstudio: 'LM Studio (this PC)',
  hermes: 'Hermes / Magnitude (this PC)',
  nvidia: 'NVIDIA',
  openrouter: 'OpenRouter',
};
type Hub = {
  models: { models: Model[]; roles: Record<string, string> };
  roles: string[];
  providers: string[];
  skills: {
    pending: Record<string, { url: string; summary: string }>;
    installed: { name: string; about: string }[];
  };
  persona: { personality: string; rules: string };
};

const ROLE_LABEL: Record<string, string> = {
  chat: 'Chat',
  tools: 'Tools / Pilot',
  screen: 'Screen (local Ollama only)',
  fallback: 'Fallback',
  video: 'Video (ComfyUI on this PC)',
};

/** Settings > Models, Skills and Personality: saved on this PC, no code edits. */
export default function HubSettings() {
  const [hub, setHub] = useState<Hub | null>(null);
  const [provider, setProvider] = useState('openrouter');
  const [modelId, setModelId] = useState('');
  const [repo, setRepo] = useState('');
  const [persona, setPersona] = useState({ personality: '', rules: '' });
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const r = await fetch('/v1/ultron/hub', { headers: authHeaders() });
    if (r.ok) {
      const d: Hub = await r.json();
      setHub(d);
      setPersona(d.persona);
    }
  }, []);
  useEffect(() => {
    void load();
  }, [load]);

  const send = async (body: Record<string, unknown>, done?: string) => {
    setBusy(true);
    setNote('');
    try {
      const r = await fetch('/v1/ultron/hub', {
        method: 'POST',
        headers: authHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify(body),
      });
      const d = await r.json();
      if (d.error) setNote(d.error);
      else if (body.action === 'test') setNote(d.ok ? `Works: answered in ${d.ms} ms` : `Didn't work: ${d.error}`);
      else if (body.action === 'import_local')
        setNote(`Found ${d.found} local models, ${d.new} new.${d.big.length ? ` ${d.big.length} may be slow on a 12 GB GPU.` : ''} Nothing is loaded until you pick one.`);
      else if (done) setNote(done);
      await load();
    } catch {
      setNote('Alfred is not answering right now.');
    } finally {
      setBusy(false);
    }
  };

  if (!hub) return null;
  const models = hub.models.models;

  return (
    <div className="hub">
      <fieldset>
        <legend>Models</legend>
        <p className="hub-hint">Free models work right away. Paid ones are saved locked until you approve on Telegram.</p>
        <ul className="hub-list">
          {models.map((m) => (
            <li key={m.id}>
              <span>
                <b>{m.label || m.model}</b> <em>{m.provider}</em>{m.gb ? ` · ${m.gb} GB` : ''}{' '}
                {m.big && <span className="hub-tag locked">may be slow on 12GB GPU (CPU offload)</span>}{' '}
                <span className={`hub-tag ${m.free ? 'free' : m.usable ? '' : 'locked'}`}>
                  {m.free ? 'free' : m.usable ? 'paid · approved' : 'locked · needs Elias’s Approve on Telegram'}
                </span>
              </span>
              <span className="hub-btns">
                <button disabled={busy} onClick={() => void send({ action: 'test', id: m.id })}>Test</button>
                <button disabled={busy} onClick={() => void send({ action: 'remove_model', id: m.id })} aria-label={`Remove ${m.model}`}>
                  Remove
                </button>
              </span>
            </li>
          ))}
          {!models.length && <li className="hub-hint">No models added yet. Alfred uses his built-in free brain.</li>}
        </ul>
        <div className="hub-row">
          <select value={provider} onChange={(e) => setProvider(e.target.value)} aria-label="Provider">
            {hub.providers.map((p) => (
              <option key={p} value={p}>
                {PROVIDER_LABEL[p] ?? p}
              </option>
            ))}
          </select>
          <input value={modelId} onChange={(e) => setModelId(e.target.value)} placeholder="model id, e.g. qwen/qwen3-coder:free" aria-label="Model id" />
          <button
            disabled={busy || !modelId.trim()}
            onClick={() => void send({ action: 'add_model', provider, model: modelId }, 'Added.').then(() => setModelId(''))}
          >
            Add
          </button>
          <button disabled={busy} onClick={() => void send({ action: 'import_local' })} title="Ollama, LM Studio, Hermes and .gguf files on this PC. Loads nothing.">
            Import all local models
          </button>
        </div>
        {hub.roles.map((role) => (
          <label key={role}>
            {ROLE_LABEL[role] ?? role}
            <select
              value={hub.models.roles[role] ?? ''}
              onChange={(e) => void send({ action: 'roles', roles: { [role]: e.target.value } }, 'Saved. Applies on the next answer.')}
            >
              <option value="">Built-in default</option>
              {models
                .filter((m) => m.usable && (role === 'video' ? m.provider === 'comfyui' : m.provider !== 'comfyui' && (role !== 'screen' || m.provider === 'ollama')))
                .map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.label || m.model} ({m.provider}{m.gb ? `, ${m.gb} GB` : ''}{m.big ? ', slow' : ''})
                  </option>
                ))}
            </select>
          </label>
        ))}
      </fieldset>

      <fieldset>
        <legend>Skills from GitHub</legend>
        <p className="hub-hint">Alfred downloads the repo into quarantine, checks it, and asks you on Telegram. Nothing from it ever runs.</p>
        <div className="hub-row">
          <input value={repo} onChange={(e) => setRepo(e.target.value)} placeholder="https://github.com/owner/repo" aria-label="GitHub repo link" />
          <button
            disabled={busy || !repo.trim()}
            onClick={() => void send({ action: 'add_skill', url: repo }, 'Checked. Approve or skip it on Telegram.').then(() => setRepo(''))}
          >
            Check
          </button>
        </div>
        <ul className="hub-list">
          {Object.entries(hub.skills.pending).map(([id, p]) => (
            <li key={id}>
              <span>
                <b>{id}</b> <span className="hub-tag locked">waiting for your Approve on Telegram</span>
                <br />
                <small>{p.summary}</small>
              </span>
            </li>
          ))}
          {hub.skills.installed.map((s) => (
            <li key={s.name}>
              <span>
                <b>{s.name}</b> <small>{s.about}</small>
              </span>
              <button disabled={busy} onClick={() => void send({ action: 'remove_skill', name: s.name })} aria-label={`Remove ${s.name}`}>
                Remove
              </button>
            </li>
          ))}
          {!hub.skills.installed.length && !Object.keys(hub.skills.pending).length && <li className="hub-hint">No skills added yet.</li>}
        </ul>
      </fieldset>

      <fieldset>
        <legend>Personality and rules</legend>
        <label>
          Personality
          <textarea
            rows={2}
            value={persona.personality}
            onChange={(e) => setPersona({ ...persona, personality: e.target.value })}
            placeholder="e.g. Dry British wit, short answers, calls me sir"
          />
        </label>
        <label>
          Rules
          <textarea
            rows={3}
            value={persona.rules}
            onChange={(e) => setPersona({ ...persona, rules: e.target.value })}
            placeholder="One rule per line, e.g. Never send anything without asking me"
          />
        </label>
        <button disabled={busy} onClick={() => void send({ action: 'persona', ...persona }, 'Saved. Alfred uses it from his next answer.')}>
          Save personality
        </button>
      </fieldset>
      {note && (
        <p className="hub-note" role="status">
          {note}
        </p>
      )}
      <style>{`
.hub{display:flex;flex-direction:column;gap:18px}
.hub-hint{margin:2px 0 8px;font-size:12px;opacity:.75}
.hub-list{list-style:none;margin:0 0 10px;padding:0;display:flex;flex-direction:column;gap:6px}
.hub-list li{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:6px 8px;border:1px solid var(--line);border-radius:8px;font-size:13px;overflow-wrap:anywhere}
.hub-list em{opacity:.7;font-style:normal}
.hub-tag{font-size:11px;padding:1px 7px;border-radius:999px;border:1px solid var(--line);white-space:nowrap}
.hub-tag.free{border-color:#3fb37f;color:#7fe0b0}
.hub-tag.locked{border-color:var(--acc);color:var(--acc)}
.hub-btns{display:flex;gap:6px;flex:0 0 auto}
.hub button{white-space:nowrap}
.hub-list li>span:first-child{flex:1;min-width:0}
.hub-row{display:flex;gap:6px;margin-bottom:8px}
.hub-row input{flex:1;min-width:0}
.hub textarea{width:100%;resize:vertical}
.hub-row input,.hub textarea{height:44px;padding:0 10px;border:1px solid var(--line);border-radius:10px;background:#0a1a22;color:var(--text);font:inherit;font-size:14px}
.hub textarea{height:auto;padding:8px 10px}
.hub-row select{flex:0 1 42%;min-width:0}
.hub-row input{min-width:120px}
.hub button{cursor:pointer;min-height:36px;padding:0 14px;border:1px solid var(--acc);border-radius:10px;background:transparent;color:var(--acc);font:inherit;font-size:13px}
.hub button:hover:not(:disabled){background:color-mix(in srgb,var(--acc) 14%,transparent)}
.hub button:disabled{opacity:.45;cursor:default}
.hub button:focus-visible,.hub input:focus-visible,.hub textarea:focus-visible{outline:2px solid var(--acc);outline-offset:2px}
.hub-row button{min-height:44px}
.hub-row{flex-wrap:wrap}
.hub-note{margin-top:8px;font-size:13px;color:var(--acc)}
`}</style>
    </div>
  );
}
