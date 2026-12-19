import { useCallback, useEffect, useState } from 'react';

type Model = { id: string; provider: string; model: string; free: boolean; usable: boolean; gb?: number; big?: boolean; label?: string };

const PROVIDER_LABEL: Record<string, string> = {
  ollama: 'Ollama (this PC)',
  comfyui: 'ComfyUI (images/video, this PC)',
  lmstudio: 'LM Studio (this PC)',
  hermes: 'Hermes / Magnitude (this PC)',
  nvidia: 'NVIDIA',
  openrouter: 'OpenRouter',
};

/** Generate a short description for each model */
function makeDesc(m: Model): string {
  const mid = m.model.split(':')[0] || '';
  const label = m.label || m.model;
  
  // Handle uncensored/abliterated models
  if (mid.includes('abliterated') || mid.includes('uncensored')) {
    return `private chat only, not for agents that send or spend`;
  }
  
  // Specific model descriptions
  if (mid.includes('qwen3.5:9b')) return 'fast everyday answers and tool use';
  if (mid.includes('north-mini-code') || mid.includes('coding')) return 'coding';
  if (mid.includes('gemma4:12b')) return 'general chat';
  if (mid.includes('qwen3:14b')) return 'safe backup';
  if (mid.includes('Qwen4-35B') || mid.includes('qwen4')) return 'smartest but slow';
  if (mid.includes('nemotron')) return 'smartest but slow';
  if (mid.includes('phi') || mid.includes('luna')) return 'fast everyday answers and tool use';
  
  // Default: show model name and size
  return `${label}${m.gb ? ` (${m.gb} GB)` : ''}`;
}

interface ModelSwitchProps {
  models: Model[];
  currentRole: 'chat' | 'tools' | 'screen' | 'fallback' | 'video';
  currentModel: string;
  onPick: (modelId: string) => void;
}

/** A modal that lists all models with descriptions and lets you pick one */
export function ModelSwitch({ models, currentRole, currentModel, onPick }: ModelSwitchProps) {
  const [showModal, setShowModal] = useState(false);

  useEffect(() => {
    // Close modal on Escape
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setShowModal(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const pick = useCallback((mid: string) => {
    // Call the server to update the chat role and save to localStorage
    void (async () => {
      try {
        const url = window.location.origin + '/v1/ultron/hub';
        const body = JSON.stringify({ 
          action: 'roles', 
          roles: { [currentRole]: mid } 
        });
        await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body,
        });
        // Also save to localStorage
        localStorage.setItem('ultron.selectedModel', mid);
      } catch {
        // Silently fail
      }
      setShowModal(false);
    })();
  }, [currentRole]);

  const close = () => setShowModal(false);

  if (!showModal) return null;

  return (
    <div className="jv-modal-scrim" onClick={close} role="dialog" aria-modal="true" aria-label="Model switcher">
      <div className="jv-modal-panel" style={{ maxWidth: 680, width: '90%', margin: 'auto' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 12 }}>
          <h2 style={{ margin: 0, fontSize: 18, color: 'var(--text)' }}>Switch model</h2>
          <button className="jv-icon" onClick={close} aria-label="Close" title="Close">
            <X size={18} />
          </button>
        </div>
        
        <p style={{ color: 'var(--muted)', fontSize: 14, marginBottom: 12 }}>
          Pick a model to use. This choice is saved and survives restarts.
        </p>
        
        <div style={{ maxHeight: 520, overflowY: 'auto', display: 'grid', gap: 6 }}>
          <div style={{
            fontSize: 11, color: 'var(--muted)', textAlign: 'center', padding: '8px',
            background: 'var(--panel)', borderRadius: 8, marginBottom: 8, border: '1px solid var(--line)'
          }}>
            Current: <b style={{ color: 'var(--text)' }}>{currentModel || 'none'}</b>
          </div>
          
          {models.map((m) => {
            const desc = makeDesc(m);
            return (
              <button
                key={m.id}
                onClick={() => onPick(m.id)}
                style={{
                  padding: 10, borderRadius: 8, border: '1px solid var(--line)',
                  background: 'var(--panel)',
                  color: 'var(--text)', cursor: 'pointer', fontSize: 13, textAlign: 'left',
                  transition: 'background .2s', outline: 'none'
                }}
                title={desc}
              >
                <div style={{ fontWeight: 600 }}>{m.label || m.model}</div>
                <div style={{ fontSize: 11, color: 'var(--muted)', marginTop: 2 }}>{desc}</div>
              </button>
            );
          })}
          
          {!models.length && (
            <p style={{ color: 'var(--muted)', textAlign: 'center', padding: 20 }}>
              No models loaded yet. Alfred will use his built-in free brain.
            </p>
          )}
        </div>
        
        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 12 }}>
          <button className="jv-reset" onClick={close}>Close</button>
        </div>
      </div>
    </div>
  );
}

const CSS = `
.jv-modal-scrim{position:fixed;inset:0;background:rgba(0,0,0,.55);display:flex;justify-content:center;align-items:center;z-index:25;animation:jv-fade .2s ease-out}
.jv-modal-panel{position:relative;background:#0a1620;border:1px solid var(--line);border-radius:14px;padding:16px;box-shadow:0 20px 60px rgba(0,0,0,.6),inset 0 1px 0 color-mix(in srgb,var(--acc) 18%,transparent)}
`;

function X({ size }: { size?: number }) {
  return (
    <svg width={size || 24} height={size || 24} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M18 6 6 18" />
      <path d="M6 6 18 18" />
    </svg>
  );
}

export { type Model };
export default ModelSwitch;
