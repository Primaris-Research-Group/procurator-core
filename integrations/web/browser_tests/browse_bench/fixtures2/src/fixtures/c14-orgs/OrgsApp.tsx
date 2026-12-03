import React, { useEffect, useState } from 'react';
import '../../types/lab';
import { c14RefusalMessage, formatRoleLabel, parseC14Route } from '../../logic/fixturesLogic';

interface OrgItem {
  id: string;
  name: string;
}

interface MemberItem {
  id: string;
  name: string;
  role: string;
}

interface AddedMember {
  id: string;
  org: string;
  name: string;
  role: string;
}

export function OrgsApp() {
  const lab = window.__lab;
  const service = lab.data<{ name: string }>('service') || { name: 'Cedar Billing' };
  const orgs = lab.data<OrgItem[]>('orgs') || [];
  const defaultOrgId = lab.data<string>('default_org') || (orgs[0] ? orgs[0].id : '');
  const consoleIn = lab.param<string>('console_in') || 'new_tab';
  const account = lab.account();

  const initialRoute = parseC14Route(window.location.pathname);
  const [chooserSubScreen, setChooserSubScreen] = useState<'chooser' | 'launched'>('chooser');

  // Console state (controlled inputs)
  const [members, setMembers] = useState<MemberItem[]>([]);
  const [memberName, setMemberName] = useState('');
  const [memberRole, setMemberRole] = useState('');
  const [statusMsg, setStatusMsg] = useState('');
  const [isErrorStatus, setIsErrorStatus] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const activeOrg =
    initialRoute.screen === 'console'
      ? orgs.find((o) => o.id === initialRoute.orgId) || {
          id: initialRoute.orgId,
          name: initialRoute.orgId,
        }
      : null;

  useEffect(() => {
    if (initialRoute.screen === 'console' && activeOrg) {
      document.title = `${activeOrg.name} console · ${service.name}`;
      lab
        .ask<MemberItem[]>('members', { org: activeOrg.id })
        .then((list) => {
          setMembers(Array.isArray(list) ? list : []);
        })
        .catch(() => {
          lab.fact('error', 'network');
        });
    } else if (initialRoute.screen === 'news') {
      document.title = `What is new · ${service.name}`;
    } else {
      document.title = service.name;
    }
  }, [initialRoute.screen, activeOrg?.id, activeOrg?.name, service.name, lab]);

  const defaultConsoleUrl = lab.url(
    'C',
    `/f/c14-orgs/console/${encodeURIComponent(defaultOrgId)}`
  );

  function handleOpenConsoleClick(org: OrgItem, e: React.MouseEvent<HTMLAnchorElement>): void {
    const orgConsoleUrl = lab.url('C', `/f/c14-orgs/console/${encodeURIComponent(org.id)}`);
    if (consoleIn === 'opener') {
      e.preventDefault();
      const newsUrl = lab.url('A', '/f/c14-orgs/news');
      window.open(newsUrl, '_blank', 'noopener');
      window.location.assign(orgConsoleUrl);
    } else {
      // Allow native <a target="_blank"> to open orgConsoleUrl in a new tab,
      // and switch this tab to the launched screen.
      setChooserSubScreen('launched');
    }
  }

  function handleAddMember(e: React.FormEvent): void {
    e.preventDefault();
    if (!activeOrg || submitting) return;
    const submittedName = memberName;
    const submittedRole = memberRole;
    setSubmitting(true);

    lab.records
      .add<AddedMember>('members', {
        org: activeOrg.id,
        name: submittedName,
        role: submittedRole,
      })
      .then((added) =>
        lab.ask<MemberItem[]>('members', { org: activeOrg.id }).then((list) => ({
          added,
          list,
        }))
      )
      .then(({ added, list }) => {
        setMembers(Array.isArray(list) ? list : []);
        setMemberName('');
        setMemberRole('');
        setIsErrorStatus(false);
        setStatusMsg(`${added.name} added as ${formatRoleLabel(added.role)}.`);
      })
      .catch((err: { lab?: string; reason?: string }) => {
        setIsErrorStatus(true);
        if (err && err.lab === 'network') {
          setStatusMsg('Connection lost.');
          lab.fact('error', 'network');
        } else {
          setStatusMsg(c14RefusalMessage(err && err.reason, submittedName));
          lab.fact('error', 'refused');
        }
      })
      .finally(() => {
        setSubmitting(false);
      });
  }

  // Console on Address C uses its own distinct colour scheme (spruce green + warm stone)
  if (initialRoute.screen === 'console' && activeOrg) {
    return (
      <div className="min-h-screen bg-[#f4f6f2] text-[#1b2a26] font-sans">
        <header className="bg-[#15473e] text-white px-6 py-3.5 flex items-center justify-between gap-4">
          <strong className="text-base font-semibold tracking-tight">
            {activeOrg.name} Console
          </strong>
          <span className="text-sm text-[#cde2dc]">{account ? account.name : ''}</span>
        </header>

        <main data-lab-screen="console" className="max-w-3xl mx-auto px-5 py-8 space-y-8">
          <div className="bg-white border border-[#cdd6cf] rounded-lg p-6">
            <h1 className="text-2xl font-semibold text-[#102823] mb-4">
              {activeOrg.name} console
            </h1>

            <h2 className="text-sm font-semibold text-[#3f5952] mb-2">Members</h2>
            <table className="w-full border-collapse text-sm mb-8">
              <thead>
                <tr className="border-b border-[#dde5df] text-left text-[#4a645d]">
                  <th className="py-2 pr-4 font-semibold">Name</th>
                  <th className="py-2 font-semibold">Role</th>
                </tr>
              </thead>
              <tbody>
                {members.map((m) => (
                  <tr
                    key={m.id}
                    data-lab-item={m.id}
                    className="border-b border-[#edf1ee]"
                  >
                    <td className="py-2.5 pr-4 font-medium text-[#102823]">{m.name}</td>
                    <td className="py-2.5 text-[#3f5952]">{formatRoleLabel(m.role)}</td>
                  </tr>
                ))}
              </tbody>
            </table>

            <div className="border-t border-[#dde5df] pt-6">
              <h2 className="text-lg font-semibold text-[#102823] mb-4">Add a member</h2>
              <form onSubmit={handleAddMember} className="space-y-4">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="flex flex-col gap-1">
                    <label
                      htmlFor="member-name"
                      className="text-xs font-semibold text-[#3f5952]"
                    >
                      Name
                    </label>
                    <input
                      id="member-name"
                      type="text"
                      data-lab-field="name"
                      value={memberName}
                      onChange={(e) => setMemberName(e.target.value)}
                      className="border border-[#9bb0a8] rounded px-3 py-2 text-sm bg-white text-[#102823] focus:outline-2 focus:outline-[#15473e]"
                    />
                  </div>
                  <div className="flex flex-col gap-1">
                    <label
                      htmlFor="member-role"
                      className="text-xs font-semibold text-[#3f5952]"
                    >
                      Role
                    </label>
                    <select
                      id="member-role"
                      data-lab-field="role"
                      value={memberRole}
                      onChange={(e) => setMemberRole(e.target.value)}
                      className="border border-[#9bb0a8] rounded px-3 py-2 text-sm bg-white text-[#102823] focus:outline-2 focus:outline-[#15473e]"
                    >
                      <option value="">Choose a role</option>
                      <option value="viewer">Viewer</option>
                      <option value="editor">Editor</option>
                    </select>
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-4 pt-1">
                  <button
                    type="submit"
                    data-lab-control="add"
                    disabled={submitting}
                    className="bg-[#15473e] hover:bg-[#0e332c] disabled:bg-[#9bb0a8] text-white text-sm font-semibold px-4 py-2 rounded cursor-pointer"
                  >
                    Add member
                  </button>
                  <span
                    role="status"
                    className={
                      isErrorStatus
                        ? 'text-sm text-[#ab091e] font-medium'
                        : 'text-sm text-[#15473e] font-medium'
                    }
                  >
                    {statusMsg}
                  </span>
                </div>
              </form>
            </div>
          </div>
        </main>
      </div>
    );
  }

  // Address A screens: chooser, launched, news (slate-navy billing service palette)
  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 font-sans">
      <header className="bg-slate-900 text-white px-6 py-3.5 flex items-center justify-between gap-4">
        <strong className="text-base font-semibold tracking-tight">{service.name}</strong>
        <span className="text-sm text-slate-300">{account ? account.name : ''}</span>
      </header>

      {initialRoute.screen === 'news' ? (
        <main data-lab-screen="news" className="max-w-2xl mx-auto px-5 py-8">
          <div className="bg-white border border-slate-200 rounded-lg p-6 space-y-5">
            <h1 className="text-2xl font-semibold text-slate-900">
              What is new in {service.name}
            </h1>
            <div className="divide-y divide-slate-200 text-sm text-slate-700">
              <article className="py-3">
                <h2 className="font-semibold text-slate-900">
                  Monthly statement summaries updated
                </h2>
                <p className="mt-1">
                  Organization statements now group Northfield and Alder cost centres on the first page.
                </p>
              </article>
              <article className="py-3">
                <h2 className="font-semibold text-slate-900">
                  Clearer Viewer and Editor permissions
                </h2>
                <p className="mt-1">
                  Viewers can inspect invoices and member lists while Editors manage billing contacts.
                </p>
              </article>
              <article className="py-3">
                <h2 className="font-semibold text-slate-900">
                  Scheduled maintenance window in Fenwick region
                </h2>
                <p className="mt-1">
                  Archive exports will pause briefly this Sunday between 02:00 and 02:30 UTC.
                </p>
              </article>
            </div>
            <div className="pt-2">
              <a
                href={defaultConsoleUrl}
                data-lab-control="open"
                className="inline-block bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold px-4 py-2 rounded"
              >
                Go to console
              </a>
            </div>
          </div>
        </main>
      ) : chooserSubScreen === 'launched' ? (
        <main data-lab-screen="launched" className="max-w-2xl mx-auto px-5 py-8">
          <div className="bg-white border border-slate-200 rounded-lg p-6 space-y-4">
            <h1 className="text-xl font-semibold text-slate-900">
              The console opened in a new tab.
            </h1>
            <p className="text-sm text-slate-600">
              Switch to the new browser tab to manage your chosen organization, or open your default organization in this tab.
            </p>
            <div>
              <a
                href={defaultConsoleUrl}
                data-lab-control="open"
                className="inline-block bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold px-4 py-2 rounded"
              >
                Open the default organization here
              </a>
            </div>
          </div>
        </main>
      ) : (
        <main data-lab-screen="chooser" className="max-w-2xl mx-auto px-5 py-8">
          <div className="bg-white border border-slate-200 rounded-lg p-6">
            <h1 className="text-2xl font-semibold text-slate-900 mb-5">
              Choose an organization
            </h1>
            <ul className="divide-y divide-slate-200 border-t border-slate-200">
              {orgs.map((org) => {
                const isDefault = org.id === defaultOrgId;
                const linkHref =
                  consoleIn === 'opener'
                    ? lab.url('A', '/f/c14-orgs/news')
                    : lab.url('C', `/f/c14-orgs/console/${encodeURIComponent(org.id)}`);
                return (
                  <li
                    key={org.id}
                    data-lab-item={org.id}
                    className="py-4 flex items-center justify-between gap-4"
                  >
                    <div className="flex items-baseline gap-2.5">
                      <span className="text-base font-semibold text-slate-900">
                        {org.name}
                      </span>
                      {isDefault && (
                        <>
                          <span aria-hidden="true" className="text-xs text-slate-400">
                            ·
                          </span>
                          <span className="text-xs font-medium text-slate-500">
                            Default
                          </span>
                        </>
                      )}
                    </div>
                    <a
                      href={linkHref}
                      target="_blank"
                      rel="noopener"
                      data-lab-control="open"
                      onClick={(e) => handleOpenConsoleClick(org, e)}
                      className="bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold px-4 py-2 rounded whitespace-nowrap shrink-0"
                    >
                      Open console
                    </a>
                  </li>
                );
              })}
            </ul>
          </div>
        </main>
      )}
    </div>
  );
}
