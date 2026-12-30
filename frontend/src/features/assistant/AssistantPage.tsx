import React, { useState } from 'react';
import {
  AlertOctagon,
  Bot,
  Loader2,
  PhoneCall,
  Send,
  Workflow,
} from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';
import { AutomationPanel } from './AutomationPanel';

interface ActionCard {
  type: 'call_112' | 'trigger_sos' | 'open_places' | 'open_guardian';
  label: string;
  href?: string | null;
}

interface ChatEntry {
  role: 'user' | 'assistant';
  content: string;
  emergency?: boolean;
  isMock?: boolean;
  sourceType?: string;
  disclaimer?: string;
  actions?: ActionCard[];
}

interface AssistantPageProps {
  onNavigate?: (view: 'home' | 'places' | 'guardian') => void;
}

export const AssistantPage: React.FC<AssistantPageProps> = ({ onNavigate }) => {
  const { token, isAuthenticated, handleUnauthorized } = useAuth();
  const [tab, setTab] = useState<'chat' | 'automations'>('chat');
  const [language, setLanguage] = useState<'en' | 'hi' | 'pa'>('en');
  const [input, setInput] = useState('');
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatEntry[]>([]);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = input.trim();
    if (!trimmed) return;
    if (!isAuthenticated || !token) {
      setError('Sign in to use the AI Safety Assistant. For emergencies, call 112 directly.');
      return;
    }

    setSending(true);
    setError(null);
    setInput('');
    setMessages((prev) => [...prev, { role: 'user', content: trimmed }]);

    try {
      const res = await fetch(`${API_BASE_URL}/assistant/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          message: trimmed,
          language,
          conversation_id: conversationId,
        }),
      });
      if (res.status === 401) {
        await handleUnauthorized();
        throw new Error('Your session expired. Please sign in again.');
      }
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.message || `HTTP ${res.status}`);
      }
      const data = await res.json();
      setConversationId(data.conversation_id);
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: data.reply,
          emergency: data.emergency_detected,
          isMock: data.is_mock,
          sourceType: data.source_type,
          disclaimer: data.disclaimer,
          actions: data.actions,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Assistant request failed.');
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="min-h-screen bg-slate-900 text-white py-8 px-4">
      <div className="max-w-4xl mx-auto space-y-5">
        {/* Persistent emergency strip — AI never replaces SOS/112 */}
        <div className="bg-rose-950/70 border border-rose-700 rounded-2xl p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="text-xs text-rose-100">
            <strong className="uppercase tracking-wider">Emergency First:</strong>{' '}
            SafeHer&apos;s AI assistant never delays SOS and cannot dispatch police. In danger, act directly.
          </div>
          <div className="flex gap-2">
            <a
              href="tel:112"
              className="px-3 py-1.5 rounded-lg bg-emergency-red hover:bg-emergency-red-dark text-white text-xs font-bold inline-flex items-center gap-1"
            >
              <PhoneCall className="w-3.5 h-3.5" /> Call 112
            </a>
            {onNavigate && (
              <button
                type="button"
                onClick={() => onNavigate('home')}
                className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-rose-500 text-white text-xs font-bold inline-flex items-center gap-1 cursor-pointer"
              >
                <AlertOctagon className="w-3.5 h-3.5" /> Open SOS
              </button>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex gap-2 bg-slate-800 p-1 rounded-xl border border-slate-700">
            <button
              type="button"
              onClick={() => setTab('chat')}
              className={`px-4 py-2 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer ${
                tab === 'chat' ? 'bg-indigo-600 text-white' : 'text-slate-300'
              }`}
            >
              <Bot className="w-4 h-4" /> AI Assistant
            </button>
            <button
              type="button"
              onClick={() => setTab('automations')}
              className={`px-4 py-2 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer ${
                tab === 'automations' ? 'bg-emerald-600 text-white' : 'text-slate-300'
              }`}
            >
              <Workflow className="w-4 h-4" /> Automations
            </button>
          </div>

          {tab === 'chat' && (
            <div className="flex gap-1.5 text-xs">
              {([['en', 'English'], ['hi', 'हिन्दी'], ['pa', 'ਪੰਜਾਬੀ']] as const).map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => setLanguage(code)}
                  className={`px-3 py-1.5 rounded-lg font-semibold cursor-pointer ${
                    language === code ? 'bg-white text-slate-900' : 'bg-slate-800 text-slate-300'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
        </div>

        {tab === 'automations' ? (
          <AutomationPanel />
        ) : (
          <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-5 space-y-4">
            {error && (
              <div className="p-3 rounded-xl bg-rose-900/40 border border-rose-700 text-rose-200 text-xs">
                {error}
              </div>
            )}

            <div className="space-y-3 min-h-[260px] max-h-[420px] overflow-y-auto pr-1">
              {messages.length === 0 ? (
                <div className="py-12 text-center text-slate-400 text-xs space-y-1">
                  <Bot className="w-10 h-10 mx-auto opacity-40 mb-2" />
                  <p>Ask about SafeHer features, drafting an incident report, or general safety tips.</p>
                  <p>Crisis phrases immediately surface Call 112 &amp; SOS before any AI reply.</p>
                </div>
              ) : (
                messages.map((m, idx) => (
                  <div
                    key={idx}
                    className={`rounded-2xl p-3.5 text-xs space-y-2 ${
                      m.role === 'user'
                        ? 'bg-indigo-600/30 border border-indigo-500/40 ml-8'
                        : m.emergency
                          ? 'bg-rose-900/50 border-2 border-rose-500 mr-4'
                          : 'bg-slate-900/80 border border-slate-700 mr-8'
                    }`}
                  >
                    <div className="flex flex-wrap gap-2 items-center text-[10px] uppercase font-bold text-slate-400">
                      <span>{m.role === 'user' ? 'You' : 'SafeHer Assistant'}</span>
                      {m.sourceType === 'crisis_fast_path' && (
                        <span className="px-2 py-0.5 rounded bg-rose-600 text-white">Crisis Fast-Path</span>
                      )}
                      {m.isMock && (
                        <span className="px-2 py-0.5 rounded bg-amber-500/20 text-amber-300">[MOCK]</span>
                      )}
                    </div>
                    <p className="text-slate-100 whitespace-pre-wrap leading-relaxed">{m.content}</p>
                    {m.actions && m.actions.length > 0 && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {m.actions.map((a, aIdx) =>
                          a.href ? (
                            <a
                              key={aIdx}
                              href={a.href}
                              className="px-3 py-1.5 rounded-lg bg-emergency-red text-white font-bold"
                            >
                              {a.label}
                            </a>
                          ) : (
                            <button
                              key={aIdx}
                              type="button"
                              onClick={() => {
                                if (!onNavigate) return;
                                if (a.type === 'trigger_sos') onNavigate('home');
                                if (a.type === 'open_places') onNavigate('places');
                                if (a.type === 'open_guardian') onNavigate('guardian');
                              }}
                              className="px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 text-white font-semibold cursor-pointer"
                            >
                              {a.label}
                            </button>
                          )
                        )}
                      </div>
                    )}
                    {m.disclaimer && <p className="text-[10px] text-slate-500">{m.disclaimer}</p>}
                  </div>
                ))
              )}
            </div>

            <form onSubmit={handleSend} className="flex gap-2">
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Ask a safety question (EN / हिन्दी / ਪੰਜਾਬੀ)..."
                className="flex-1 rounded-xl bg-slate-900 border border-slate-700 px-4 py-2.5 text-xs text-white"
              />
              <button
                type="submit"
                disabled={sending}
                className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-bold inline-flex items-center gap-1.5 cursor-pointer disabled:opacity-60"
              >
                {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                Send
              </button>
            </form>
          </div>
        )}
      </div>
    </div>
  );
};
