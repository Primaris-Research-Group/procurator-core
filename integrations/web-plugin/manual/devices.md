---
id: devices
title: Home devices, social posts and code builds
audience: both
status: not proven
keywords: [home device, thermostat, light, lock, garage, camera, smart home, social post, post, linkedin, x, publish, build, code, pull request, repo, coding, homeoff, postsend, buildapprove, connect github, github access, github token, workbench, builder]
commands: [/homeon, /homeoff, /homegrant, /homeapprove, /postsend, /postcancel, /poststatus, /connections, /buildapprove, /buildreview, /buildfrom, /buildstatus, /buildlog, /buildnote, /buildcancel]
tools: [home_devices, home_status, home_command, social_post_draft, social_post_review, social_post_status, build_prepare, build_status, build_cancel]
since: 0.27.0
---
## Home devices
- Comfort devices (thermostat, lights) inside a standing grant run by themselves: `/homegrant thermostat 19-25 07:00-23:00`, `/homegrant list`, `/homegrant revoke ID`.
- Locks, garage doors, alarms and cameras need `/homeapprove` every time and are refused from packets, schedules and events. Smoke, CO and leak devices are never disabled.
- `/homeoff` stops all device control at once (survives restarts); `/homeon` turns it back on.

## Social posts
Posts are drafted, previewed (account, visibility, media, exact text) and published only with `/postsend`. `/poststatus ID`, `/postcancel ID`; `/connections` lists connected accounts. Personal social sites are never browsed.

## Code builds
A build runs on your Mac or PC and ends as a **draft pull request**: `/buildreview ID` then `/buildapprove`; `/buildfrom SLUG` starts a build a coding packet describes; `/buildstatus`, `/buildlog ID`, `/buildnote ID message`, `/buildcancel ID`.

With PROCURATOR-X installed, **GitHub is connected with a token, not in a browser**: Dashboard › **Builds** › **GitHub access**, once per account, with your passkey. No vault login and no sign-in to github.com is needed for builds or for reading your repositories. Setting up the workbench box, connecting GitHub and updating the add-on: `/manual xsetup`.

## Status
Not proven: no real home device or social account is connected, and no recent live build is recorded. The safety rules above are Tested.

## Limits
No device or account is connected on a standard install; the commands answer that nothing is connected. Smoke, CO and leak devices are never turned off, and personal social sites are never browsed.
