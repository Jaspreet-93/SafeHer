import React, { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  Building2,
  CheckCircle2,
  Loader2,
  Plus,
  Trash2,
  Users,
} from 'lucide-react';
import { API_BASE_URL } from '../../config/api';
import { useAuth } from '../../contexts/AuthContext';

interface OrgItem {
  id: string;
  name: string;
  slug: string;
  org_type: string;
  is_verified: boolean;
}

interface MemberItem {
  id: string;
  email: string;
  org_role: string;
}

interface AnalyticsData {
  min_cohort_size: number;
  cohort_suppressed: boolean;
  active_member_count: number | null;
  sos_incident_count: number | null;
  journey_count: number | null;
  privacy_notice: string;
}

export const OrgDashboardPage: React.FC = () => {
  const { token, isAuthenticated } = useAuth();
  const [orgs, setOrgs] = useState<OrgItem[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState<string | null>(null);
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [name, setName] = useState('');
  const [slug, setSlug] = useState('');
  const [orgType, setOrgType] = useState('college');
  const [memberEmail, setMemberEmail] = useState('');

  const loadOrgs = useCallback(async () => {
    if (!token || !isAuthenticated) {
      setLoading(false);
      return;
    }
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE_URL}/orgs/mine`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const list: OrgItem[] = await res.json();
      setOrgs(list);
      if (list.length > 0 && !selectedOrgId) setSelectedOrgId(list[0].id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load organizations.');
    } finally {
      setLoading(false);
    }
  }, [token, isAuthenticated, selectedOrgId]);

  const loadOrgDetails = useCallback(async () => {
    if (!token || !selectedOrgId) return;
    setError(null);
    const [mRes, aRes] = await Promise.all([
      fetch(`${API_BASE_URL}/orgs/${selectedOrgId}/members`, {
        headers: { Authorization: `Bearer ${token}` },
      }),
      fetch(`${API_BASE_URL}/orgs/${selectedOrgId}/analytics`, {
        headers: { Authorization: `Bearer ${token}` },
      }),
    ]);
    if (mRes.ok) setMembers(await mRes.json());
    if (aRes.ok) setAnalytics(await aRes.json());
  }, [token, selectedOrgId]);

  useEffect(() => {
    loadOrgs();
  }, [loadOrgs]);

  useEffect(() => {
    loadOrgDetails();
  }, [loadOrgDetails]);

  const handleCreateOrg = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token) return;
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/orgs`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ name: name.trim(), slug: slug.trim().toLowerCase(), org_type: orgType }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || `HTTP ${res.status}`);
      setName('');
      setSlug('');
      setSelectedOrgId(body.id);
      await loadOrgs();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not create organization.');
    }
  };

  const handleAddMember = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!token || !selectedOrgId) return;
    setError(null);
    try {
      const res = await fetch(`${API_BASE_URL}/orgs/${selectedOrgId}/members`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` },
        body: JSON.stringify({ email: memberEmail.trim(), org_role: 'member' }),
      });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(body.message || `HTTP ${res.status}`);
      setMemberEmail('');
      await loadOrgDetails();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add member.');
    }
  };

  const handleRemoveMember = async (memberId: string) => {
    if (!token || !selectedOrgId) return;
    await fetch(`${API_BASE_URL}/orgs/${selectedOrgId}/members/${memberId}`, {
      method: 'DELETE',
      headers: { Authorization: `Bearer ${token}` },
    });
    await loadOrgDetails();
  };

  if (!isAuthenticated) {
    return (
      <div className="min-h-screen bg-slate-900 text-white flex items-center justify-center p-6">
        <p className="text-sm text-slate-300">Sign in to manage an organization workspace.</p>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-slate-900 text-white py-8 px-4">
      <div className="max-w-5xl mx-auto space-y-6 text-xs">
        <div>
          <h1 className="text-2xl font-black flex items-center gap-2">
            <Building2 className="w-6 h-6 text-sky-400" />
            Organization Dashboard
          </h1>
          <p className="text-slate-400 mt-1">
            Tenant-isolated workspaces. Organizations never see members&apos; live locations or private journeys.
          </p>
        </div>

        {error && (
          <div className="p-3 rounded-xl bg-rose-900/40 border border-rose-700 text-rose-200 flex gap-2">
            <AlertTriangle className="w-4 h-4 shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleCreateOrg} className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 flex flex-wrap gap-3 items-center">
          <input
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Organization name"
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white flex-1 min-w-[160px]"
          />
          <input
            required
            value={slug}
            onChange={(e) => setSlug(e.target.value)}
            placeholder="slug (lowercase-dashes)"
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white w-44"
          />
          <select
            value={orgType}
            onChange={(e) => setOrgType(e.target.value)}
            className="rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
          >
            <option value="college">College</option>
            <option value="university">University</option>
            <option value="company">Company</option>
            <option value="ngo">NGO</option>
          </select>
          <button type="submit" className="px-4 py-2 rounded-lg bg-sky-600 hover:bg-sky-500 font-bold inline-flex items-center gap-1 cursor-pointer">
            <Plus className="w-4 h-4" /> Create Org
          </button>
        </form>

        {loading ? (
          <div className="py-10 flex justify-center"><Loader2 className="w-7 h-7 animate-spin text-sky-400" /></div>
        ) : orgs.length === 0 ? (
          <div className="py-10 text-center bg-slate-800/40 border border-slate-700 rounded-2xl text-slate-400">
            No organizations yet. Create one above.
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap gap-2">
              {orgs.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  onClick={() => setSelectedOrgId(o.id)}
                  className={`px-3 py-1.5 rounded-full font-semibold inline-flex items-center gap-1.5 cursor-pointer ${
                    selectedOrgId === o.id ? 'bg-sky-600 text-white' : 'bg-slate-800 text-slate-300'
                  }`}
                >
                  {o.name}
                  {o.is_verified && <CheckCircle2 className="w-3.5 h-3.5 text-emerald-300" />}
                </button>
              ))}
            </div>

            {analytics && (
              <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-2">
                <h2 className="text-sm font-bold flex items-center gap-2">
                  <BarChart3 className="w-4 h-4 text-emerald-400" /> Aggregate Analytics
                </h2>
                <p className="text-slate-400">{analytics.privacy_notice}</p>
                {analytics.cohort_suppressed ? (
                  <div className="p-3 rounded-lg bg-amber-900/30 border border-amber-600/50 text-amber-200">
                    Analytics suppressed because active cohort is below minimum size ({analytics.min_cohort_size}).
                  </div>
                ) : (
                  <div className="grid grid-cols-3 gap-3 pt-1">
                    <div className="bg-slate-900/70 p-3 rounded-xl text-center">
                      <div className="text-xl font-black">{analytics.active_member_count}</div>
                      <div className="text-slate-400">Active Members</div>
                    </div>
                    <div className="bg-slate-900/70 p-3 rounded-xl text-center">
                      <div className="text-xl font-black">{analytics.sos_incident_count}</div>
                      <div className="text-slate-400">Total SOS Events</div>
                    </div>
                    <div className="bg-slate-900/70 p-3 rounded-xl text-center">
                      <div className="text-xl font-black">{analytics.journey_count}</div>
                      <div className="text-slate-400">Total Journeys</div>
                    </div>
                  </div>
                )}
              </div>
            )}

            <div className="bg-slate-800/70 border border-slate-700 rounded-2xl p-4 space-y-3">
              <h2 className="text-sm font-bold flex items-center gap-2">
                <Users className="w-4 h-4 text-sky-400" /> Members
              </h2>
              <form onSubmit={handleAddMember} className="flex gap-2">
                <input
                  required
                  type="email"
                  value={memberEmail}
                  onChange={(e) => setMemberEmail(e.target.value)}
                  placeholder="Existing user email to add..."
                  className="flex-1 rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-white"
                />
                <button type="submit" className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 font-bold cursor-pointer">
                  Add Member
                </button>
              </form>
              <div className="space-y-1.5">
                {members.map((m) => (
                  <div key={m.id} className="flex items-center justify-between bg-slate-900/60 px-3 py-2 rounded-lg">
                    <span>{m.email} · <strong className="text-sky-300">{m.org_role}</strong></span>
                    <button
                      type="button"
                      onClick={() => handleRemoveMember(m.id)}
                      aria-label={`Remove ${m.email}`}
                      className="text-rose-300 hover:text-rose-200 cursor-pointer"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
