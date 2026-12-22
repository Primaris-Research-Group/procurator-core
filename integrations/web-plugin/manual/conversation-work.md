---
id: conversation-work
title: Update emails and changes from conversations
audience: both
status: tested
keywords: [update email, progress email, email jordan an update, what did we tell, since my last update, propose a change, confirm a change, xconfirm, xproposals, steer a run, change review]
commands: [/xconfirm, /xproposals]
tools: [progress_update_prepare, progress_update_handoff, run_change_propose]
since: 0.59.0
---
## What it is
- Two things your conversations with PROCURATOR, PROCURATOR-X and the runs can do beyond talking: draft an update email about runs (it goes through the usual email review), and propose a change to a running build (you confirm it).
- Neither sends or changes anything by itself.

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

## Changes from a conversation
- Talking never changes a run. "Would skipping signing help?" gets an answer; nothing reaches the builder.
- When you ask a conversation to change a running build or master run (a note to its agent, pause, resume, stop), it **proposes** the change. You get a **CHANGE REVIEW** from PROCURATOR, not from the agent, with exactly what would happen and one line: /xconfirm OP CODE. Nothing changes until you send that line within 30 minutes, or press Confirm on the run's Builds page with your passkey.
- A "yes" in the chat confirms nothing; neither does the line typed into a conversation's message box. A second /xconfirm says it was already applied.
- It is checked again when you confirm: the same plan, the run still working, not expired. A newer proposal of the same kind replaces the older one.
- A run's conversation proposes changes to its own run only.
- To change what a run is approved to do (add SSO, drop a platform), start a new plan review: revise its packet and start a linked follow-up run. The approved plan never changes.
- Answering the builder's question from a conversation needs a builder that checks which question an answer is for. None does yet, so answer it yourself with /buildnote ID answer.
- /xproposals lists what was proposed and where each stands: queued (written for the builder), then delivered (the builder took it). Whether the agent acted on it is not reported.
- On the server: sudo procurator features on controls. Without it, conversations cannot propose changes.

## Status
Tested (0.59.0 candidate): the update email end to end through the real mail service and Core's real sources, with a mail transport that cannot reach the network; proposals and their confirmation through PROCURATOR-X's own build writer, with a stand-in builder. Not yet run on a live server or with a real mailbox.

## Limits
- An update email names its sources in your private review, not sentence by sentence.
- A request from PROCURATOR-X or a run to draft an update waits in your chat; it sends you no message of its own.
- Answers to a builder's question cannot come from a conversation yet (see above).
