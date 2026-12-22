---
id: conversations
title: Conversations with PROCURATOR-X and Master Runs, and what they share
audience: both
status: tested
keywords: [x, procurator-x, conversation, conversations, agent, agents, run agent, master run conversation, shared, share, shared context, decision, decisions, preference, what did x say, forget fact, dashboard conversations, open agent, what changed, update email, progress email, email jordan an update, what did we tell]
commands: [/x, /xrun, /shared]
tools: [shared_context_save, shared_context_search, progress_update_prepare, progress_update_handoff]
since: 0.59.0
---
## What it is
- Your chat is Core. With PROCURATOR-X installed you also have the **PROCURATOR-X agent**: an engineering conversation for planning builds and Master Runs. Each approved Master Run also gets **its own conversation**.
- Each keeps its own thread on the server. A message reaches the right one by its route, never by a guess. A replayed message is kept once; the same words sent again count as a new message.
- They share **facts**: one sentence each, with where it came from. When you tell Core "for Atlas, keep updates short", X and the Atlas run know it. When you decide something with X, Core knows it in its next turn.

## Talking to them
- `/x <message>`: the PROCURATOR-X agent answers, labelled **PROCURATOR-X:**. A long answer follows as its own message.
- `/xrun ID <message>`: one Master Run's conversation (the ID from /buildstatus). It explains progress and evidence and steers nothing.
- Your normal chat stays Core. Ask it "what did X and I decide about SSO?" and it searches what was said to X.

## On the dashboard
- **Conversations** (in Work, with PROCURATOR-X installed): the PROCURATOR-X conversation first, then each run's, newest first. Search finds a title, a run ID, a project or words said. **new** marks an answer you have not opened.
- Open one to read it and write to it. It is the same conversation as /x or /xrun: what you write on one shows on the other. The page shows only its own conversation, so an answer stays there even if you switch tabs while it is written.
- A message is sent once: a second click, a reload or a dropped connection does not send it twice. If the assistant does not pick it up within two minutes it says **Not run** and never runs late. If no answer comes back, it says **No answer**; ask again.
- **What changed?** lists the answers and the decisions, preferences and results recorded since you last opened it, and for a run its current state. It reads the server only; no model is asked.
- **Archive**: the conversation stays readable and still takes questions; it gets no tools.
- A run's page header (from PROCURATOR-X) shows its repository, last report, whether the builder is working and an open question. Talking there does not change the run: approvals, notes and answers stay on the Builds page and in Telegram.

## Update emails
- In your chat: "email Jordan an update on the Atlas installer since Monday". PROCURATOR reads the run's current state (checks as the builder reported them, the open question, the pull request), your decisions and preferences for it, and what you last told Jordan. Then it drafts the email and sends you the usual review. If two runs could be meant, it asks you which one first.
- The review comes in two parts. First a **private** message with what the email was written from (never in the email). Then the email itself with its /mailsend line and the one sentence your conversations will record after it is sent.
- Just before it sends, PROCURATOR checks the runs again:
  - Only a new report time: it sends.
  - A changed blocker, a new check result, a new decision or a new tested commit: it does **not** send, and that draft can never be sent. Ask for a refreshed update; it gets its own review.
  - The state cannot be read right now (the server restarting): nothing is sent. Send the same /mailsend line again in a minute.
- Only a send the mail provider confirmed is shared. Then PROCURATOR-X and the run can tell you what Jordan was told, and the next update starts from it ("since my last update"). A send that could not be confirmed is never resent; it counts as sent only once the mail record shows it.
- PROCURATOR-X or a run cannot draft or send mail. Asked for an update email, they pass the request to your chat (progress_update_handoff), and PROCURATOR drafts it there.
- On the server it needs the progress_drafts switch: sudo procurator features on progress_drafts (after conversations and shared_recall). Other email is unaffected, on or off.

## What each one sees
| Conversation | Sees |
|---|---|
| Your chat (Core) | Every shared fact, and the words of the X and run conversations |
| PROCURATOR-X | Every shared fact, and the runs' conversations |
| A Master Run | Its own run, its project and your general preferences and decisions. A sibling run on the same project only when it names it. Never X's or your chat's words |

- A **preference or decision** is yours only: it is saved as one only while your own message is at hand. That is your message in this turn (in your chat) or your message to that conversation in the last 30 minutes. Anything the assistant concludes by itself is kept as a note, and it says so.
- A private fact stays in the conversation that saved it. Health details are never shared.
- Personal context (missions, calls, your profile, pinned library) stays in your chat. X and run conversations get your language and who they are, nothing else.

## Controls
- `/shared`: what your conversations share, newest first. `/shared forget F12`: gone everywhere; deletion wins over any copy.
- A correction replaces a fact (the old one is kept as superseded, not shown).
- On the server: sudo procurator features list. Installing PROCURATOR-X 0.4 switches conversations and shared context on (the conversations and shared_recall switches); removing it switches them off. sudo procurator features off shared_recall stops the sharing at once; the conversations stay.

## Capacity
- Conversation turns never take your chat's model slot. The server reads the gateway's limit (agents.defaults.maxConcurrent). With 2 or more, one stays your chat's. With 1, an X turn waits for your chat and your chat may wait behind it, so set the limit to 2.
- One turn per conversation at a time. More than three waiting messages are refused, and a message that waits 10 minutes is dropped and says so. An idle conversation costs nothing.

## Status
Tested (0.59.0 candidate): unit tests on the broker store and sharing rules, the plugin's tools, prompts, /x and the turn gate, the dashboard pages and their message queue, and end-to-end tests of the real plugin against the real store with a stand-in model (/x, and two dashboard tabs on two runs). The update email is tested end to end through the real mail service and Core's real sources with a mail transport that cannot reach the network. Not yet run on a live server, in a browser or with a real mailbox.

## Limits
- No Telegram topics for these conversations yet: use /x and /xrun in your chat, or the dashboard.
- Your own conversation with PROCURATOR (Core) stays in Telegram; the dashboard talks to PROCURATOR-X and the runs.
- A run conversation does not steer its builder. Steering stays with PROCURATOR-X's own owner commands (build notes, pause, cancel).
