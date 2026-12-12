---
title: The household network
product: core
release: 0.57.5
status: not proven
audience: admin
---
# The household network

One person, the **household admin**, owns the servers and the shared computer and gives each family member an assistant of their own. Members can share a Windows PC, each in their own Windows account.

![The household network: one server per person, each person's own computer, and a shared Windows PC with one Windows account per person](../images/guides/household-network.png)

## Roles
| Role | Owns | Can | Cannot |
|---|---|---|---|
| **Household admin** | The servers (root, billing), the shared PC, the releases | Create a member's server, upgrade it, see its health and versions, set its spend cap, add the shared PC to it | Approve anything on a member's server; use a member's saved logins |
| **Member** | Their assistant, their accounts, their passkey, their own computer | Everything an owner can do on their own server | Manage another person's server |

## Four rules that do not bend
1. **One server per person.** A member's server runs plain PROCURATOR and the member is its owner. Approvals come only from that member: their chat bot, their passkey. The household adds no approval path, and the admin never approves for a member.
2. **The admin can read a member's data** at the operating-system level (root on the server, administrator on the PC). The system protects members from each other, from each other's assistants and from accidents. It does not protect a member from the admin. **Each member is told this before their server is made.**
3. **Saved logins stay the member's.** Every vault sign-in needs the member's Face ID on their phone.
4. **One model key per server**, in its own capped workspace, so spend and a leaked key stay with one person.

## The shared PC, by Windows account
Each member has their own **standard** (not administrator) Windows account on the PC, and installs the ordinary Windows worker inside it. Windows keeps their browser profiles, cookies and vault key apart from the others, and their browser windows open in their own Windows session, so they can sit at the PC for a bot check or a manual sign-in step. Details: [A shared Windows PC](shared-windows-pc.md).

## Limits
- A member's PC worker runs only while that member is signed in to Windows (locked or switched away is fine).
- Every assistant browses from the same home connection. Two assistants on one website at the same moment can draw a bot check.
- The PC's memory bounds how many people can have a browser open on it at once.

## Status
**Not proven.** The first member's server was installed on Dec 3, 2026 and has been in daily use since, but it was set up by hand before these pages were finished. This page, [Add a family member](add-a-family-member.md) and [For the family member](member-guide.md) stay *Not proven* until a member has been added by following them as written.

## Not in this release
A household layer on the admin's server (a registry of members, one-step "add a member", upgrades in order, spend caps and health in one place). Until then each member's server is made and upgraded by hand with the runbook.
