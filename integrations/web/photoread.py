"""Reading a document photo in full for a task (0.56.1 r10c, F4; Dec 5, the maintainer's box, a pet-insurance claims task).

What went wrong: the owner sent three vet invoices as photos and asked for the claims to be filed. The task (Browser workflow agent)
could see each picture only through its library search caption: an 80-word description written by the automatic model. It found the
totals but "couldn't reliably read" the invoice numbers and service dates, so it could not check for duplicates and filed nothing.

Now library_read of a picture returns a full reading made the first time it is asked for, then kept:
  - text recognition (tesseract, the same OCR the server runs on scanned PDFs; Telegram photos are at most 1280 px, so a small
    picture is enlarged first when Pillow is present);
  - a careful vision read of the document (Sonnet 5.5, look.DOC_PROMPT) that writes [unreadable] instead of guessing a digit; a tall
    or very large picture goes in two overlapping halves, so small print keeps its detail (needs Pillow);
  - a line telling the assistant to ask for the picture again as a File or a PDF when what it needs is unreadable.
Daily limits: library.TRANSCRIBE_DAILY_IMAGES and TRANSCRIBE_DAILY_USD. Over them, or with no vision key, the caption and the OCR
text are what the task gets, and it is told so. A private import (iCloud) is read with text recognition on this server only: it goes to no
vision provider from here, and the reading is not kept. Nothing is sent anywhere but the vision provider; card-like numbers are removed.
"""
import base64
import io
import os
import shutil
import tempfile

ASK_AGAIN = ('If a number, date or name you need shows [unreadable], is missing, or the OCR text and the vision read disagree, do not '
             'guess: ask the owner to send the picture again as a File (paperclip, then File, not Photo: Telegram shrinks photos) or as a '
             'PDF, or to type it.')
SEND_MIMES = ('image/jpeg', 'image/png', 'image/gif', 'image/webp')
SEND_MAX = 3_700_000      # bytes of one picture sent as is (the provider takes at most 5 MB of base64)
SPLIT_AT = 2200           # a long side above this goes in two overlapping halves
SIDE = 1568               # each piece is sent at most this long on its long side
OCR_MAX = 6000
VISION_MAX = 9000


def _pillow():
    try:
        from PIL import Image, ImageOps
        return Image, ImageOps
    except Exception:
        return None, None


def pieces(raw, mime):
    """([(base64, mime)], note) for the vision read."""
    Image, ImageOps = _pillow()
    if Image is None:
        if mime in SEND_MIMES and len(raw) <= SEND_MAX:
            return [(base64.b64encode(raw).decode(), mime)], None
        return [], 'the picture is too large or of a type this server cannot send for a vision read'
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('RGB')
    except Exception:
        return [], 'this picture format cannot be opened on the server (send it as JPEG, PNG or PDF)'
    w, h = img.size
    parts = [img]
    if max(w, h) > SPLIT_AT:
        parts = ([img.crop((0, 0, w, int(h * 0.55))), img.crop((0, int(h * 0.45), w, h))] if h >= w else
                 [img.crop((0, 0, int(w * 0.55), h)), img.crop((int(w * 0.45), 0, w, h))])
    out = []
    for p in parts:
        p = p.copy()
        p.thumbnail((SIDE, SIDE))
        buf = io.BytesIO()
        p.save(buf, 'JPEG', quality=90)
        out.append((base64.b64encode(buf.getvalue()).decode(), 'image/jpeg'))
    return out, None


def ocr(raw, mime, run=None, which=shutil.which):
    """(text, note). OCR of the picture with tesseract, run sandboxed like the PDF OCR."""
    if not which('tesseract'):
        return '', 'no text recognition (tesseract) on this server'
    if run is None:
        from extract import sandboxed as run
    Image, ImageOps = _pillow()
    work = tempfile.mkdtemp(prefix='procurator-photo-')
    try:
        os.chmod(work, 0o777)
        path = os.path.join(work, 'in.png')
        if Image is not None:
            try:
                img = ImageOps.exif_transpose(Image.open(io.BytesIO(raw))).convert('L')
                if max(img.size) < 1800:                       # a Telegram photo: enlarged, so small print is not lost
                    img = img.resize((img.size[0] * 2, img.size[1] * 2))
                img.save(path)
            except Exception:
                return '', 'this picture format cannot be opened for text recognition'
        else:
            if mime not in ('image/jpeg', 'image/png', 'image/gif', 'image/webp', 'image/tiff', 'image/bmp'):
                return '', 'this picture format cannot be read by text recognition'
            path = os.path.join(work, 'in' + {'image/jpeg': '.jpg', 'image/png': '.png'}.get(mime, '.img'))
            with open(path, 'wb') as f:
                f.write(raw)
        os.chmod(path, 0o644)
        r = run(['tesseract', path, '-', '-l', 'eng'], 90)
        text = r.stdout.decode('utf-8', 'replace').strip() if getattr(r, 'returncode', 0) == 0 else ''
        return text, (None if text else 'text recognition found no text')
    except Exception as e:
        return '', 'text recognition failed (%s)' % type(e).__name__
    finally:
        shutil.rmtree(work, ignore_errors=True)


def compose(title, vision, ocr_text, notes, cached_at=None):
    head = 'Picture "%s", read in full for you%s: a vision read of the document and a text recognition (OCR) pass. Check names, dates and ' \
           'numbers between the two before relying on them. %s' % (title, ' (saved reading)' if cached_at else '', ASK_AGAIN)
    body = []
    if vision:
        body.append('VISION READ:\n' + vision[:VISION_MAX])
    if ocr_text:
        body.append('OCR TEXT (raw; recognition errors are possible):\n' + ocr_text[:OCR_MAX])
    if notes:
        body.append('Not available: ' + '; '.join(notes) + '.')
    return head + '\n\n' + '\n\n'.join(body)


def read_picture(lib, look, iid, run=None, which=shutil.which):
    """{'text', 'model', 'cost', 'cached', 'note'} for one library picture. Raises only when the item is unknown."""
    saved = lib.transcript_get(iid)
    it = lib.item(iid)
    if saved and saved.get('text'):
        return {'text': saved['text'], 'model': saved.get('model', ''), 'cost': 0.0, 'cached': True}
    if lib.private(it):
        data, it = lib.original_bytes(iid)
        text, n = ocr(data, it.get('mime') or '', run=run, which=which)
        head = 'Picture "%s", imported from iCloud. Text recognition on this server only; it was not sent to a vision model.' % it['title']
        return {'text': head + ('\n\nOCR TEXT (raw; recognition errors are possible):\n' + lib.scrub(text)[:OCR_MAX] if text else ' No text: %s.' % n),
                'model': '', 'cost': 0.0, 'cached': False, 'note': n}
    data, it = lib.original_bytes(iid)
    mime = it.get('mime') or ''
    notes = []
    ocr_text, n = ocr(data, mime, run=run, which=which)
    if n:
        notes.append(n)
    vision, model, cost = '', '', 0.0
    if not lib.transcribe_room():
        notes.append("today's limit for full readings of pictures is reached (it resets at midnight UTC)")
    elif not look.available():
        notes.append('no vision key is set up on this server')
    else:
        imgs, n = pieces(data, mime)
        if n:
            notes.append(n)
        if imgs:
            try:
                out = look.read_document(imgs)
                vision, model, cost = lib.scrub(out['text']), out['model'], out.get('cost') or 0.0
            except RuntimeError as e:
                notes.append(str(e))
    if not vision and not ocr_text:
        try:
            cap = lib.read(iid, 0, 0, 1500, 'owner')['text'] if it.get('parts') else ''
        except Exception:
            cap = ''
        return {'text': 'Picture "%s": no full reading could be made (%s).%s %s' % (it['title'], '; '.join(notes) or 'unknown reason',
                (' Its search description: ' + cap[:1500]) if cap else '', ASK_AGAIN), 'model': '', 'cost': 0.0, 'cached': False, 'note': '; '.join(notes)}
    text = compose(it['title'], vision, lib.scrub(ocr_text), notes)
    if vision:                                  # kept only when the vision read worked; an OCR-only reading is tried again next time
        lib.transcript_save(iid, compose(it['title'], vision, lib.scrub(ocr_text), notes, cached_at=True), cost, model)
    return {'text': text, 'model': model, 'cost': cost, 'cached': False, 'note': '; '.join(notes) or None}
