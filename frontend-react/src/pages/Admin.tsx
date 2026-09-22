import type { ReactNode } from 'react';
import Icon from '../components/Icon';
import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import { ApiError, apiFetch } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useToast } from '../lib/toast';
import Spinner from '../components/Spinner';
import { formatShortDate } from '../lib/format';
import type { AdminCosts, AdminGeneration, AdminStats, AdminUser } from '../types';

type Tab = 'users' | 'generations';

const TYPE_ICONS: Record<string, ReactNode> = {
  lore: <Icon name="flag" />, mission: <Icon name="target" />, npc: <Icon name="user" />, business: <Icon name="building" />, script: <Icon name="code" />, convert: <Icon name="convert" />, from_prompt: <Icon name="sparkles" />, script_prompt: <Icon name="lightbulb" />,
};

export default function Admin() {
  const { user, token, logout } = useAuth();
  const { show } = useToast();
  const [access, setAccess] = useState<'loading' | 'granted' | 'denied'>('loading');
  const [accessMsg, setAccessMsg] = useState('You need admin privileges to view this page.');

  const [stats, setStats] = useState<AdminStats | null>(null);
  const [costs, setCosts] = useState<AdminCosts | null>(null);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [usersLoading, setUsersLoading] = useState(true);
  const [userQuery, setUserQuery] = useState('');

  const [tab, setTab] = useState<Tab>('users');
  const [gens, setGens] = useState<AdminGeneration[]>([]);
  const [gensLoading, setGensLoading] = useState(false);
  const [gensOffset, setGensOffset] = useState(0);
  const [gensHasMore, setGensHasMore] = useState(false);
  const [genTypeFilter, setGenTypeFilter] = useState('');

  const [creditsModal, setCreditsModal] = useState<AdminUser | null>(null);
  const [creditsDelta, setCreditsDelta] = useState('10');
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    if (!token) {
      setAccess('denied');
      setAccessMsg('You must be logged in to access this page.');
      return;
    }
    apiFetch<AdminStats>('/admin/stats')
      .then((s) => { setStats(s); setAccess('granted'); })
      .catch((err) => {
        setAccess('denied');
        if (err instanceof ApiError) {
          if (err.status === 401) {
            setAccessMsg('Session expired. Please log in again.');
            logout();
          } else if (err.status === 403) {
            setAccessMsg('Admin privileges required.');
          } else {
            setAccessMsg('Could not connect to server.');
          }
        }
      });
  }, [token, logout]);

  useEffect(() => {
    if (access !== 'granted') return;
    loadUsers();
    loadCosts();
  }, [access]);

  async function loadCosts() {
    try {
      setCosts(await apiFetch<AdminCosts>('/admin/costs'));
    } catch {
      /* non-fatal — the cost panel just won't render */
    }
  }

  useEffect(() => {
    if (tab === 'generations' && gens.length === 0 && access === 'granted') {
      loadGenerations(true);
    }
  }, [tab, access]);

  async function loadUsers() {
    setUsersLoading(true);
    try {
      const list = await apiFetch<AdminUser[]>('/admin/users');
      setUsers(list);
    } catch {
      show('Failed to load users', 'error');
    } finally {
      setUsersLoading(false);
    }
  }

  async function loadGenerations(reset: boolean) {
    setGensLoading(true);
    const offset = reset ? 0 : gensOffset;
    try {
      const list = await apiFetch<AdminGeneration[]>(`/admin/generations?limit=50&offset=${offset}`);
      setGens((prev) => (reset ? list : [...prev, ...list]));
      setGensOffset(offset + list.length);
      setGensHasMore(list.length === 50);
    } catch {
      show('Failed to load generations', 'error');
    } finally {
      setGensLoading(false);
    }
  }

  async function refreshAll() {
    setRefreshing(true);
    try {
      const s = await apiFetch<AdminStats>('/admin/stats');
      setStats(s);
      await loadUsers();
      await loadCosts();
      if (tab === 'generations') await loadGenerations(true);
      show('Refreshed', 'success');
    } catch {
      show('Refresh failed', 'error');
    } finally {
      setRefreshing(false);
    }
  }

  async function confirmAddCredits() {
    if (!creditsModal) return;
    const delta = parseInt(creditsDelta, 10);
    if (!Number.isFinite(delta) || delta === 0) {
      show('Enter a non-zero number of credits', 'error');
      return;
    }
    try {
      const r = await apiFetch<{ credits: number }>('/admin/add-credits', {
        method: 'POST',
        body: JSON.stringify({ user_id: creditsModal.id, credits: delta }),
      });
      show(`Balance is now ${r.credits} credits`, 'success');
      setCreditsModal(null);
      loadUsers();
    } catch (err: any) {
      show(err?.message || 'Failed', 'error');
    }
  }

  async function toggleAdmin(u: AdminUser) {
    const action = u.is_admin ? 'revoke admin from' : 'grant admin to';
    if (!confirm(`Are you sure you want to ${action} ${u.email}?`)) return;
    try {
      await apiFetch('/admin/toggle-admin', {
        method: 'POST',
        body: JSON.stringify({ user_id: u.id }),
      });
      show(u.is_admin ? 'Admin revoked' : 'Admin granted', 'success');
      loadUsers();
    } catch (err: any) {
      show(err?.message || 'Failed', 'error');
    }
  }

  async function deleteUser(u: AdminUser) {
    if (!confirm(`DELETE user ${u.email} and all their generations? This cannot be undone.`)) return;
    try {
      await apiFetch(`/admin/users/${u.id}`, { method: 'DELETE' });
      show(`Deleted ${u.email}`, 'success');
      loadUsers();
    } catch (err: any) {
      show(err?.message || 'Failed', 'error');
    }
  }

  const filteredUsers = useMemo(() => {
    const q = userQuery.trim().toLowerCase();
    return q ? users.filter((u) => u.email.toLowerCase().includes(q)) : users;
  }, [users, userQuery]);

  const filteredGens = useMemo(() => {
    return genTypeFilter ? gens.filter((g) => g.type === genTypeFilter) : gens;
  }, [gens, genTypeFilter]);

  if (access === 'loading') {
    return (
      <div className="min-h-[60vh] flex items-center justify-center">
        <Spinner size={32} />
      </div>
    );
  }

  if (access === 'denied') {
    return (
      <div className="min-h-[80vh] flex items-center justify-center px-4">
        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="text-center max-w-sm">
          <div className="text-5xl mb-4 text-red-400"><Icon name="ban" /></div>
          <h2 className="text-2xl font-bold mb-2 font-display">Access Denied</h2>
          <p className="text-gray-500 text-sm mb-6">{accessMsg}</p>
          <Link to="/dashboard" className="btn-primary">Back to Dashboard</Link>
        </motion.div>
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-4 pb-16 pt-8">
      <div className="flex items-center justify-between flex-wrap gap-4 mb-8">
        <div>
          <h1 className="text-2xl font-black mb-0.5 font-display">Admin Panel</h1>
          <p className="text-gray-500 text-sm">Monitor users, generations, and platform activity</p>
        </div>
        <button onClick={refreshAll} disabled={refreshing} className="btn-ghost text-sm">
          {refreshing ? '↻ Refreshing…' : '↻ Refresh'}
        </button>
      </div>

      {stats && (
        <>
          <div className="grid grid-cols-2 sm:grid-cols-5 gap-4 mb-8">
            <StatTile label="Total Users" value={stats.total_users} color="text-white" />
            <StatTile label="Total Generations" value={stats.total_generations} color="text-amber-400" />
            <StatTile label="Today" value={stats.today_generations} color="text-green-400" />
            <StatTile label="Failed" value={stats.failed_generations} color="text-red-400" />
            <StatTile label="Credits Outstanding" value={<><Icon name="credits" />{` ${stats.credits_outstanding}`}</>} color="text-amber-400" />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mb-8">
            <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl p-5">
              <h3 className="font-bold text-sm text-white mb-4">Credit Liability</h3>
              <CreditLiability outstanding={stats.credits_outstanding} costs={costs} />
            </div>
            <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl p-5">
              <h3 className="font-bold text-sm text-white mb-4">Generations by Type</h3>
              <TypeBreakdown breakdown={stats.type_breakdown} />
            </div>
          </div>
        </>
      )}

      {costs && costs.tiers.length > 0 && <TierCosts costs={costs} />}

      <div className="flex bg-[#0d0d13] border border-white/[0.07] rounded-xl p-1 mb-6 w-fit">
        <TabBtn active={tab === 'users'} onClick={() => setTab('users')}>Users</TabBtn>
        <TabBtn active={tab === 'generations'} onClick={() => setTab('generations')}>Generations</TabBtn>
      </div>

      {tab === 'users' && (
        <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 border-b border-[#1e1e1e]">
            <h2 className="font-bold text-white">All Users</h2>
            <input
              type="text"
              value={userQuery}
              onChange={(e) => setUserQuery(e.target.value)}
              placeholder="Search email…"
              className="input-dark text-sm py-1.5 px-3 w-56"
            />
          </div>

          {usersLoading && (
            <div className="px-5 py-10 text-center">
              <div className="flex justify-center mb-3"><Spinner size={28} /></div>
              <p className="text-gray-600 text-sm">Loading users…</p>
            </div>
          )}

          {!usersLoading && filteredUsers.length === 0 && (
            <div className="px-5 py-10 text-center text-gray-500 text-sm">No users found.</div>
          )}

          {!usersLoading && filteredUsers.length > 0 && (
            <div className="table-scroll">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-[#1e1e1e] text-gray-500 text-xs uppercase tracking-wider">
                    <th className="text-left px-5 py-3">User</th>
                    <th className="text-left px-4 py-3">Credits</th>
                    <th className="text-left px-4 py-3">Generated</th>
                    <th className="text-left px-4 py-3">Joined</th>
                    <th className="text-left px-4 py-3">Role</th>
                    <th className="text-right px-5 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1a1a1a]">
                  {filteredUsers.map((u) => (
                    <UserRow
                      key={u.id}
                      u={u}
                      meId={user?.id}
                      onCredits={() => { setCreditsModal(u); setCreditsDelta('10'); }}
                      onToggleAdmin={() => toggleAdmin(u)}
                      onDelete={() => deleteUser(u)}
                    />
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {tab === 'generations' && (
        <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl overflow-hidden">
          <div className="flex items-center justify-between px-5 py-4 border-b border-[#1e1e1e]">
            <h2 className="font-bold text-white">All Generations</h2>
            <select
              value={genTypeFilter}
              onChange={(e) => setGenTypeFilter(e.target.value)}
              className="input-dark text-sm py-1.5 px-3"
            >
              <option value="">All types</option>
              <option value="lore">Lore</option>
              <option value="mission">Mission</option>
              <option value="npc">NPC</option>
              <option value="business">Business</option>
              <option value="script">Script</option>
              <option value="convert">Convert</option>
            </select>
          </div>

          {gensLoading && gens.length === 0 && (
            <div className="px-5 py-10 text-center">
              <div className="flex justify-center mb-3"><Spinner size={28} /></div>
              <p className="text-gray-600 text-sm">Loading generations…</p>
            </div>
          )}

          {!gensLoading && filteredGens.length === 0 && (
            <div className="px-5 py-10 text-center text-gray-500 text-sm">No generations found.</div>
          )}

          {filteredGens.length > 0 && (
            <div className="divide-y divide-[#1a1a1a]">
              {filteredGens.map((g) => (
                <GenRow
                  key={g.id}
                  g={g}
                  onEmailClick={(email) => { setTab('users'); setUserQuery(email); }}
                />
              ))}
            </div>
          )}

          {gensHasMore && (
            <div className="px-5 py-4 border-t border-[#1e1e1e] text-center">
              <button
                onClick={() => loadGenerations(false)}
                disabled={gensLoading}
                className="btn-ghost text-sm"
              >
                {gensLoading ? 'Loading…' : 'Load 50 more'}
              </button>
            </div>
          )}
        </div>
      )}

      <AnimatePresence>
        {creditsModal && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="modal-overlay"
            onClick={(e) => { if (e.target === e.currentTarget) setCreditsModal(null); }}
          >
            <motion.div
              initial={{ opacity: 0, y: 20, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 20, scale: 0.96 }}
              transition={{ type: 'spring', damping: 24, stiffness: 260 }}
              className="modal-box"
            >
              <div className="flex justify-between items-center mb-5">
                <h2 className="text-lg font-bold font-display">Adjust Credits</h2>
                <button aria-label="Close" onClick={() => setCreditsModal(null)} className="text-gray-500 hover:text-white text-xl"><Icon name="close" /></button>
              </div>
              <p className="text-gray-400 text-sm mb-4">
                User: <span className="text-white font-semibold">{creditsModal.email}</span>
                <span className="mx-2 text-gray-600">·</span>
                Balance: <span className="text-amber-400 font-semibold"><Icon name="credits" /> {creditsModal.credits}</span>
              </p>
              <div className="space-y-2 mb-6">
                <label className="field-label">Credits to add (negative to remove)</label>
                <input
                  type="number"
                  value={creditsDelta}
                  onChange={(e) => setCreditsDelta(e.target.value)}
                  className="input-dark w-full"
                  step={1}
                />
              </div>
              <div className="flex gap-3">
                <button onClick={() => setCreditsModal(null)} className="btn-ghost flex-1 justify-center">Cancel</button>
                <button onClick={confirmAddCredits} className="btn-primary flex-1 justify-center">Apply</button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function StatTile({ label, value, color }: { label: string; value: ReactNode; color: string }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-[#0d0d13] border border-white/[0.07] rounded-xl p-5"
    >
      <div className="text-gray-500 text-xs font-semibold uppercase tracking-wider mb-1">{label}</div>
      <div className={`text-3xl font-black ${color}`}>{value}</div>
    </motion.div>
  );
}

function TabBtn({ active, onClick, children }: { active: boolean; onClick: () => void; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      className={`px-5 py-2 rounded-lg text-sm font-semibold transition-all ${
        active ? 'bg-[#1e1e1e] text-white' : 'text-gray-500'
      }`}
    >
      {children}
    </button>
  );
}

function TypeBreakdown({ breakdown }: { breakdown: Record<string, number> }) {
  const total = Object.values(breakdown).reduce((a, b) => a + b, 0) || 1;
  const sorted = Object.entries(breakdown).sort((a, b) => b[1] - a[1]);
  if (sorted.length === 0) return <div className="text-gray-600 text-sm">No generations yet.</div>;
  return (
    <div className="space-y-3">
      {sorted.map(([t, count]) => {
        const pct = Math.round((count / total) * 100);
        return (
          <div key={t}>
            <div className="flex justify-between text-xs mb-1">
              <span className="text-white font-semibold">
                {TYPE_ICONS[t] || <Icon name="credits" />} {t.charAt(0).toUpperCase() + t.slice(1)}
              </span>
              <span className="text-gray-400">{count} · {pct}%</span>
            </div>
            <div className="h-1.5 bg-[#1e1e1e] rounded-full overflow-hidden">
              <motion.div
                initial={{ width: 0 }}
                animate={{ width: `${pct}%` }}
                transition={{ duration: 0.6 }}
                className="h-full rounded-full bg-amber-500"
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}

/**
 * Outstanding-credit liability, priced from recorded Anthropic spend.
 *
 * This used to read "€0.15/generation" — three problems at once: the rate was a
 * hardcoded guess, it multiplied a *credit* count by a *per-generation* cost
 * (a credit is not a generation — Advanced costs 4), and it labelled a USD
 * figure with a euro sign. /admin/costs already carries real per-tier spend and
 * credits charged, so derive cost-per-credit from that and say when we cannot.
 */
function CreditLiability({ outstanding, costs }: { outstanding: number; costs: AdminCosts | null }) {
  const totals = (costs?.tiers ?? []).reduce(
    (acc, t) => ({ usd: acc.usd + t.usd_cost, credits: acc.credits + t.credits_charged }),
    { usd: 0, credits: 0 },
  );
  const perCredit = totals.credits > 0 ? totals.usd / totals.credits : null;
  return (
    <p className="text-gray-400 text-sm">
      Users hold <span className="text-amber-400 font-bold">{outstanding}</span> unspent credits
      {perCredit === null ? (
        <> — no recorded generations yet, so there is nothing to price the liability from.</>
      ) : (
        <> — roughly <span className="text-white font-semibold">${(outstanding * perCredit).toFixed(2)}</span> in
        future API cost, at ${perCredit.toFixed(4)}/credit measured from real spend
        ({totals.credits} credits charged so far). USD, like the cost column below.</>
      )}
    </p>
  );
}

function TierCosts({ costs }: { costs: AdminCosts }) {
  const usd = (n: number) => `$${n.toFixed(2)}`;
  const eur = (n: number) => `€${n.toFixed(2)}`;
  return (
    <div className="bg-[#0d0d13] border border-white/[0.07] rounded-xl overflow-hidden mb-8">
      <div className="px-5 py-4 border-b border-[#1e1e1e]">
        <h3 className="font-bold text-sm text-white">Model Tier Costs vs. Revenue</h3>
        <p className="text-gray-600 text-xs mt-1">
          Real Anthropic spend from recorded token usage. {costs.note}
        </p>
      </div>
      <div className="table-scroll">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-[#1e1e1e] text-gray-500 text-xs uppercase tracking-wider">
              <th className="text-left px-5 py-3">Tier</th>
              <th className="text-right px-4 py-3">Gens (ok/fail)</th>
              <th className="text-right px-4 py-3">Credits</th>
              <th className="text-right px-4 py-3">Revenue</th>
              <th className="text-right px-4 py-3">API cost</th>
              <th className="text-right px-4 py-3">Cost / gen</th>
              <th className="text-right px-5 py-3">Gross margin</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[#1a1a1a]">
            {costs.tiers.map((t) => (
              <tr key={t.tier} className="hover:bg-[#161616] transition-colors">
                <td className="px-5 py-3">
                  <div className="font-semibold text-white">{t.label}</div>
                  <div className="text-gray-600 text-xs font-mono">{t.model}</div>
                </td>
                <td className="px-4 py-3 text-right text-gray-300">
                  {t.generations}
                  <span className="text-gray-600 text-xs"> ({t.successes}/{t.failures})</span>
                </td>
                <td className="px-4 py-3 text-right text-amber-400 font-semibold"><Icon name="credits" /> {t.credits_charged}</td>
                <td className="px-4 py-3 text-right text-emerald-400">{eur(t.revenue_eur)}</td>
                <td className="px-4 py-3 text-right text-gray-300">{usd(t.usd_cost)}</td>
                <td className="px-4 py-3 text-right text-gray-400">{usd(t.usd_cost_per_generation)}</td>
                <td className={`px-5 py-3 text-right font-semibold ${t.gross_margin_eur >= 0 ? 'text-emerald-400' : 'text-red-400'}`}>
                  {t.gross_margin_eur >= 0 ? '' : '−'}€{Math.abs(t.gross_margin_eur).toFixed(2)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function UserRow({
  u,
  meId,
  onCredits,
  onToggleAdmin,
  onDelete,
}: {
  u: AdminUser;
  meId?: number;
  onCredits: () => void;
  onToggleAdmin: () => void;
  onDelete: () => void;
}) {
  const joined = u.created_at
    ? new Date(u.created_at.endsWith('Z') ? u.created_at : `${u.created_at}Z`)
        .toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
    : '—';
  const isMe = u.id === meId;

  return (
    <tr className="hover:bg-[#161616] transition-colors">
      <td className="px-5 py-3">
        <div className="font-semibold text-white text-sm">{u.email}</div>
        <div className="text-gray-600 text-xs">#{u.id}</div>
      </td>
      <td className="px-4 py-3">
        <span className={`font-bold text-sm ${u.credits === 0 ? 'text-red-400' : 'text-amber-400'}`}>
          <Icon name="credits" /> {u.credits}
        </span>
      </td>
      <td className="px-4 py-3 text-gray-400 text-xs">{u.generations_used}</td>
      <td className="px-4 py-3 text-gray-500 text-xs">{joined}</td>
      <td className="px-4 py-3">
        {u.is_admin ? (
          <span className="badge badge-amber text-xs">Admin</span>
        ) : (
          <span className="text-gray-600 text-xs">User</span>
        )}
      </td>
      <td className="px-5 py-3">
        <div className="flex items-center gap-2 justify-end flex-wrap">
          <button onClick={onCredits} className="btn-ghost text-xs py-1 px-2">Credits</button>
          {!isMe && (
            <>
              <button onClick={onToggleAdmin} className="btn-ghost text-xs py-1 px-2">
                {u.is_admin ? 'Revoke Admin' : 'Make Admin'}
              </button>
              <button onClick={onDelete} className="btn-ghost text-xs py-1 px-2 text-red-500 hover:text-red-400">
                Delete
              </button>
            </>
          )}
        </div>
      </td>
    </tr>
  );
}

function GenRow({
  g,
  onEmailClick,
}: {
  g: AdminGeneration;
  onEmailClick: (email: string) => void;
}) {
  const title =
    (g.output as any)?.title ||
    (g.output as any)?.name ||
    (g.type === 'script' ? 'Script' : g.type === 'convert' ? 'Conversion' : 'Generation');
  const icon = TYPE_ICONS[g.type] || <Icon name="credits" />;
  const failed = !g.output;

  return (
    <div className="flex items-center gap-4 px-5 py-3 hover:bg-[#161616] transition-colors">
      <div className="w-9 h-9 flex-shrink-0 bg-amber-500/10 border border-amber-500/20 rounded-lg flex items-center justify-center text-base">
        {icon}
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-semibold text-sm text-white truncate">{String(title)}</span>
          {failed && <span className="badge badge-red text-xs">Failed</span>}
        </div>
        <div className="text-xs text-gray-500 mt-0.5">
          <span className="text-amber-500/70">{g.type}</span>
          {g.tier && (
            <>
              <span className="mx-1">·</span>
              <span className="text-gray-400 capitalize" title={g.model || undefined}>{g.tier}</span>
            </>
          )}
          {typeof g.credits_charged === 'number' && g.credits_charged > 0 && (
            <>
              <span className="mx-1">·</span>
              <span className="text-amber-500/70"><Icon name="credits" />{g.credits_charged}</span>
            </>
          )}
          <span className="mx-1">·</span>
          <button onClick={() => onEmailClick(g.user_email)} className="hover:text-gray-300">
            {g.user_email}
          </button>
        </div>
      </div>
      <div className="text-right flex-shrink-0 text-gray-500 text-xs">
        {formatShortDate(g.created_at)}
      </div>
    </div>
  );
}
