# The library

The library is the owner's reference shelf on their own server: documents, notes, exports of earlier ChatGPT or Claude chats, and (since 0.33.0) every file the owner sends the assistant in Telegram. The assistant and packets search and read it; nothing in it counts as an instruction.

## What gets saved
- **Automatically (Telegram):** each file sent to the assistant. One copy per file; a repeat only notes that it was sent again. `/library auto off` turns this off.
- **By you:** dashboard Library tab (upload, paste a note), `/library add DRIVE_FILE_ID COLLECTION`.
- Readable types are indexed (PDF, Word, text, Markdown, CSV, JSON, saved emails with attachments as parts, chat exports). Pictures, spreadsheets, drawings, videos, audio files and every other type are kept as originals without text. Voice notes are not saved. Limit: 25 MB per file.

## Pictures
A picture you send (JPEG, PNG, GIF, WebP) is described once (about 80 words, visible text transcribed) so it can be found by what it shows or says. Card, key, password and Social Security numbers are removed from the description; people are never identified. Limits: 100 pictures and $0.50 a day; extra pictures are described the next day. The original is kept unchanged. `/library caption off` turns this off.

## Copy in your Google Drive (optional)
`/library drive on [ACCOUNT]` mirrors each original to a "PROCURATOR Library" folder in your own Google Drive, one subfolder per collection. It uses the Google connection in Settings (scope `drive.file`: only files PROCURATOR created are visible to it). Your server stays the source of truth; search, text and labels never depend on Drive. Deleting a library item trashes its Drive copy; turning the mirror off leaves existing copies. Health files stay on the server unless `/library drive health on`; camera and presence files never leave.

## Drive inbox: a folder you drop files into (0.34.0)
`/library drive inbox set FOLDER_LINK [new] [collection NAME]` picks one Drive folder. Whatever is in it (and whatever you add later) is copied into the library, source Drive, collection `drive`; the files stay where they are in Drive. Google Docs, Sheets and Slides are exported as text/CSV. It runs every five minutes, ten files per check, ignores sub-folders, trashed files, shortcuts and anything over 25 MB, and fetches a file again only if it changed. `new` leaves the files already in the folder out. A file is looked at three times at most if Google keeps failing. `/library drive inbox status|pull|pause|resume|off`.
It reads the folder with the same read-only Google tool that opens your Drive documents for the assistant, so it asks Google for no new permission and writes nothing to Drive. It refuses the "PROCURATOR Library" mirror folder (and its sub-folders) so the two features can never feed each other, and a file the mirror uploaded is never pulled back.

## Documents the assistant writes (0.34.0)
`/library outputs on` (default off) lets the assistant save a report, plan, summary or draft it wrote: collection `assistant`, source Assistant, marked "Written by the assistant; not checked by the owner", never pinned, never used by packets, at most 10 a day and 300 in all, 5 MB each, card and key shapes scrubbed from text. Only in an ordinary chat with you, not inside a packet or task run. You get a line (`📚 I saved to your library: …`) and an Activity entry for each save, and can delete any of them in the Library tab. What it saved is read back as untrusted reference like everything else in the library; it is the assistant's own writing, not a verified source. Documents it creates in Google Docs already sit in your Drive; point the Drive inbox at that folder if you want them in the library as well.

## Originals from your iCloud (off until you switch it on; not proven)
One file you chose on your own PC, copied into the library after you accepted that exact file. The code is in `integrations/web/icloud_assets/` and is tested with made-up files only; it has not run with a real PC or iCloud.
- **The way in:** the PC sends the file in pieces over its existing connection to a private waiting folder on your server. It does not pass through a chat, a model, a web address or another cloud. At most two files wait, for 15 minutes; an incomplete transfer, a refusal by the library or a restart removes them. With encryption on, waiting files are sealed too.
- **What you decide on:** the name, type, size, SHA-256, revision, collection and the one model that may read it. Anything that differs by a byte is refused. A name with a path in it, or a type that is not what the bytes are, is refused before you are asked. So is a file that does not fit your limits (25 MB, library and disk quotas).
- **What it is afterwards:** a library item with source iCloud. The assistant finds it with `library_search` and `library_read` in your own chat, and only while your chat's configured model is the one you accepted. A file that cannot be read is kept and found by its name.
- **What never happens by itself:** no use in packets (you can switch that on for one item in the dashboard; packets may run on other models), no pinning, no Drive copy, no description by a vision model, no memory search, no attaching from chat, no use by helper sessions and background tasks. Pictures are read with text recognition on the server only.
- **Asking about a picture** (`analysis.py`, `pictures.py`; same status: made-up files only; `icloud_image_analyze`). A picked photo, an iCloud Drive picture or a picture already in the library can be asked one question. Text recognition runs on your server, and the picture goes to the one model your chat is set to, at that provider, only if the server has its API key. No second model or provider is tried: without an answer you get the recognised text marked `ocr_only`, or `unreadable`, with the reason.
  - JPEG and PNG only, up to 25 MB and 50 megapixels. HEIC, WebP, GIF and others are refused by name, because the server has no tested converter; an iPhone photo has to be exported as JPEG first.
  - What is read is a new file with the same pixels and the way up. Location, camera, dates, comments, colour profile and embedded previews are left out; words visible in the picture are of course still in it. The compressed part of a JPEG is copied without being decoded. The original does not change.
  - The full-size copy goes to text recognition. When Pillow is installed, the vision model gets a page of over 2,200 pixels in two halves of at most 1,568 pixels each; without Pillow it gets the copy as it is, up to 3.7 MB.
  - The answer is not saved, and the model setting and your permission are checked again before it is given. Each question counts toward the same daily limit as full readings of pictures (40 a day, $3).
- **Copies:** the same file again is the same item. A changed file with the same name is a second item, and the first stays as it was. A file you sent another way is never merged with it.
- **Disconnecting iCloud keeps the copies.** Each one is a snapshot that stays until you delete it here. Deleting removes the original, its text and the record of the import.
- **Limits to know:** the server knows the model your chat is set to, not a fallback the gateway may switch to during an outage. What you and the assistant write about a file in the chat is kept like any other chat.

## Encryption at rest (0.34.0)
`/library encrypt on` encrypts every stored original (AES-256-GCM) with a key kept in a separate file (`/var/lib/procurator-web/library.key`, mode 600, or the path in `PROCURATOR_LIBRARY_KEY_FILE`). A copy of the library folder alone (a backup, a disk image of the data volume) is then unreadable. Existing files are converted when you turn it on; new files are sealed as they arrive; `/library encrypt off` converts them back; `/library encrypt rotate` makes a new key and re-seals everything.
- **Back the key up** (`sudo python3 /opt/procurator/integrations/web/libcrypt.py export`, then keep it somewhere safe, not in a chat). Lose the key and the encrypted originals are gone. If the key file is missing the library refuses to read or save rather than guessing, and never creates a new key over files it cannot open.
- **What it does not cover:** the extracted text and search index (SQLite needs the text in the clear to search it), anyone with root on the server while it runs, a snapshot that includes both the library and the key, copies you send out (Drive mirror, attachments, downloads), and the library's neighbours (health store, other state). Full-disk encryption covers what this leaves.
- Needs the `python3-cryptography` package (`sudo apt-get install -y python3-cryptography`, then restart procurator-web; new installs get it). Without it, encryption stays off and says why; nothing weaker is used.

## Email attachments
`/library save attachments on` (default off) also keeps attachments the assistant opens from your email (collection `email`).

## Commands
| Command | Does |
|---|---|
| `/library` | counts and collections |
| `/library recent [N]` | the newest files with source and date |
| `/library auto on\|off` | autosave from Telegram |
| `/library quiet on\|off` | hide the "saved" line (refusals still show) |
| `/library caption on\|off` | describe pictures so they can be found |
| `/library save attachments on\|off` | keep email attachments the assistant opens |
| `/library drive on [ACCOUNT]\|off\|status\|sync\|pause\|resume` | the optional Drive copy |
| `/library drive health on\|off` | allow health-labeled files in Drive |
| `/library drive inbox set FOLDER_LINK [new] [collection NAME]` | copy a Drive folder's files into the library |
| `/library drive inbox status\|pull\|pause\|resume\|off` | check or control the inbox |
| `/library outputs on\|off` | let the assistant save documents it writes |
| `/library encrypt on\|off\|status\|rotate` | encrypt the stored originals |
| `/library collection NAME` | where autosaved files go (default `uploads`) |
| `/library add ID COLLECTION` | add a Drive file |
| `/library forget lib_ID` | delete from the server |

## Dashboard
The files come first, each with **Download** and **Send to chat** under its name. Filter by source, download the original, see status (`kept without text`, locked, sent again), delete or move several at once, switch autosave and confirmations, the Drive inbox, saving the assistant's outputs, and encryption.

## Getting a file back (0.59.13)
- **In the chat:** ask for it ("send me my latest resume here", "put the budget Excel from my Drive in this chat"). The assistant uses `chat_send_file`: the file itself arrives, unchanged, any type, up to 50 MB. It can come from the library, Google Drive, or the files of the chat. A Google Doc or Slides file is sent as PDF, a Sheet as Excel, or as Word, PowerPoint, CSV or text when asked.
- **On the dashboard:** Library tab, **Download**, or **Send to chat**.
- A file sent from Google Drive or the chat is also kept in the library (up to 25 MB, while `/library auto` is on). It is not copied back to Drive.
- **On a website** (a résumé for a job application): the assistant can take the file from the library or Google Drive into the site's upload field. That goes to the website, so it keeps its own review.
- No approval is needed for the chat: the only place a file can go is your own Telegram chat. Sending anything to someone else is still an email or a post with its own approval.

## What the assistant can do
`library_search`, `library_read`, `library_list` (filters), `library_recent`, and `library_attach` (picture, MP4/MOV or PDF into a mail or post draft; you approve the exact file), and `chat_send_file` (above). It cannot edit or delete items, and it can save a document it wrote (`library_save_output`) only while you have `/library outputs on`.

Security: see `docs/security-model.md`, "Library autosave".
