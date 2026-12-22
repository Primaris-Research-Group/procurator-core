---
title: Languages
product: core
release: 0.58.8
status: tested
audience: engineer
---
# Languages

PROCURATOR writes to its owner in English or Spanish. This chapter says how the language is chosen, how the text is translated, what is never translated, and how the approval rules read a website that is not in English. For the owner's view, see [PROCURATOR in Spanish](../setup/spanish.md).

## One setting

The web broker keeps the owner's language in its own database and mirrors it to a one-word file, `/run/procurator-web/language`. The brokers and the three gateway plugins read that file, so a change applies everywhere without a restart. When nothing is set there, these are tried in order:

1. the choice made on the setup page (`config/owner.json`);
2. the choice made in the installer (`PROCURATOR_LANGUAGE` in `/etc/procurator/instance.env`);
3. English.

`/language`, the dashboard's Settings and `sudo procurator language` all write the same setting.

## Four layers

| Layer | Where | What it translates |
|---|---|---|
| **Messages** | `i18n.py`, `i18n.mjs`, `i18n/es.json` | Cards, replies and notices, line by line, from a catalogue of PROCURATOR's own sentences |
| **Pages** | `page_i18n.py`, `i18n/pages_es.json` | The dashboard, sign-in and passkey pages, on their way out of the server |
| **The rest** | `lang_rest.py` | A message line the catalogue does not know, by a small model, under the checks below |
| **The model's own replies** | A line in the prompt | The assistant is told which language to write to the owner in. What it writes to other people stays in their language |

The Python and JavaScript engines implement the same rules, and a shared list of cases (`i18n/cases.json`) keeps them equal. The installers carry their own strings: every message in them is written twice.

## What is never translated

- **What an approval covers.** Approvals bind the content's hash, never the card's wording, so a card in Spanish approves exactly what the same card in English does.
- **Data.** A name, an amount, an address or a page's own words sit in a placeholder, after a known label, or on a line the catalogue does not know. All three are left alone.
- **Commands, codes and links.**
- **What a page sends.** Ids, field names, form values, addresses and scripts' own names do not change. A page in English is byte for byte what the code built.
- **The body of an email.** It is marked, and passes through untouched.

What the catalogue does not know stays in English. It is never guessed at on a card.

## The small model's limits

`lang_rest.py` runs only on lines the catalogue left in English, and never on a message that carries an approval line. Its answer is used only when every command, number, amount, address, code and quoted text comes back exactly as it went in. Otherwise the line stays in English. Results are cached, spending stops at $0.50 a day, and the owner can switch it off.

## Approval rules on pages in Spanish

The rules that decide whether a click needs the owner are lists of words. `page_lang.py` lets the same rules read Spanish: a label is matched as written, or with its Spanish phrases replaced by the English words the rules already use ("Realizar pedido" becomes "place order"). No rule had to be written twice.

- **The standard:** a Spanish label is never treated more loosely than its English twin. Tests hold 208 pairs to it, along with 60 everyday buttons that must not ask.
- **Amounts** are read in both conventions: "1,284.20" and "1.284,20".
- **An action verb the list does not know** goes to the owner.
- **A page that is neither English nor Spanish** has no routine buttons. Rules that cannot read a language must not wave its buttons through.
- **English text** takes the same path as before.

The screens for hidden instructions, emergencies and saved preferences read Spanish too.

## An add-on's words

An add-on brings `i18n/es.<id>.json` and `i18n/pages_es.<id>.json`, lists them among its files, and they are read beside PROCURATOR's own. PROCURATOR-X uses both. See [Add-ons and layers](04-add-ons-and-layers.md).

## Adding or fixing a phrase

1. Find the English exactly as the code writes it.
2. Add the pair to `es.json` (a message) or `pages_es.json` (a page). Use `{placeholders}` where data goes; `{n}` and `{m}` match a number and nothing else.
3. Copy `es.json` to every folder that carries it. A test fails when the copies differ.
4. Run `python3 -m unittest test_language test_page_i18n test_page_lang` in `integrations/web` and `node --test i18n.test.mjs` in `integrations/web-plugin`.

## Status

**Tested** in 0.58.8, with unit tests and a full install in Spanish on a hosted runner. Not run live on a Spanish website or by a new owner, and not yet reviewed by a fluent reader.

## Not in this release

The browser worker's own two questions and its import page, `procurator setup` and `procurator doctor`, the manual, a vault sign-in on a sign-in page in Spanish, and any third language.
