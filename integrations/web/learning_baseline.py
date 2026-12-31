"""Learning baseline M0: 120 synthetic questions put to the production memory search, and what today's learner does.

    python3 learning_baseline.py --synthetic --json

Everything here is invented: the owners, their items and the questions. The runner builds one temporary MemoryIndex per owner with a
fixed clock and asks MemoryIndex.search each question once, in batches of at most 30. The questions that have an answer go through
RecallBench.run, which says the rank and why it missed; its file is in the same temporary folder. A server has one owner, so only
owner "a" is asked; owner "b" holds some of the same words in a second store that must never answer. The owner's own recall test is
never read or written. run_synthetic() returns what --synthetic --json prints; two runs differ only in elapsed_ms.

A row names items by stable pseudonyms, never by their text. A low score is a result, not a fault: the questions are not tuned to
the search, and the search is not tuned to the questions.

kind            exact (the source's words), paraphrase (the same language, other words), cross_language (English asked of a Spanish
                source or the reverse), negative (nothing this owner's memory may answer with)
reason          negative: "unsupported hit" when anything comes back. Otherwise, for a miss, what RecallBench.run says: "not
                stored", "filtered out" (expired or flagged) or "other words"
source_sha      the commit of the checkout ("unknown" when that commit does not hold the runner, the measured files and the helpers
                they import as they are on disk); code_digest is the SHA-256 of each measured file as it is on disk
fixture_digest  the SHA-256 of the invented items, the questions, the clock and the learner's site, errands and steps, and of any
                item or question that was stored or asked differently from how it is written here

characterization is what memory.Memory and memory.Playbooks do today with one invented site, each case in its own temporary store.
A case starts from three completed runs, or from as many as a playbook needs when that is more. With no playbook after 10 runs,
the answers that need one are null: they were not measured.
  runs_before_a_playbook           completed runs of one errand until a playbook exists (null: none after 10)
  invalidated_trajectories_count   runs retired by invalidate() still count: one run short of a playbook, all retired, plus one new
                                   run make one (where one run makes a playbook: one retired run and no new one make one)
  invalidated_trajectories_hinted  those retired runs are still offered by hints()
  playbook_outlives_invalidation   a playbook built before invalidate() is still found and not demoted
  failures_before_demotion         failed replay steps in a row until the playbook is demoted (null: not after 20)
  demotion_survives_relearning     a demoted playbook rebuilt from a new completed run stays demoted
  successes_lift_demotion          100 successful steps noted on a demoted playbook, with no relearning, lift the demotion
  latest_trace_replaces_path       one run by another path replaces the path the earlier runs took
  similar_errand_replaces_path     one run of a different errand that shares words replaces that errand's path
  trajectory_hints_expire          61 days later the runs are no longer hinted
  playbook_expires                 a playbook last built a year ago is no longer found

Where it looks wrong (reported, nothing changed here):
  - Playbooks.learn counts retired trajectories, and invalidate() leaves a built playbook as it is, so a path through a control that
    got a run stuck can still be offered for replay.
  - A rebuilt playbook keeps demoted, hits and fails. Nothing clears them, so the "healed" steps are never replayed.
  - One run is enough to replace a path, and runs still counts the runs that took other paths.
  - "download invoice portal" and "delete invoice portal" share one playbook.
  - find() has no age limit, though the trajectories a playbook came from expire after 60 days.
  - Read from the code, not measured here: after a final action, task_controller.py skips Memory.record for a health session but
    still calls Playbooks.learn.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import tempfile
import time

import memory
import memory_bench
import memory_index

SCHEMA = 'learning-baseline/1'
NOW = dt.datetime(2026, 12, 1, 12, tzinfo=dt.timezone.utc).timestamp()
DAY = 86400
TOP = 5
BATCH = 30
KINDS = ('exact', 'paraphrase', 'cross_language', 'negative')
MEASURED = (memory, memory_index, memory_bench)
# The files of this folder the measured ones import while a report is made. They have no code_digest, but the commit must hold them.
HELPERS = ('recall.py', 'packets.py', 'guard.py', 'model_catalog.py')


def item(key, language, source, title, text, age=10, matter=None, expires=None, was=None):
    """One stored item. age and expires are days before and after NOW; was is the text this item held before it was corrected."""
    return {'key': key, 'language': language, 'source': source, 'title': title, 'text': text, 'age': age, 'matter': matter,
            'expires': expires, 'was': was}


OWNER_A = (
    item('roof', 'en', 'task', 'Roof repair', 'Brightline Roofing quoted 4200 dollars to replace the north flashing and thirty shingles.'),
    item('lease-fee', 'en', 'note', 'Fact', 'The apartment lease charges a late fee of 75 dollars after the fifth day of the month.'),
    item('router', 'en', 'task', 'Home network', 'The home router was replaced by a mesh system of three units; the office unit sits behind the bookshelf.'),
    item('car', 'en', 'action', 'Car service booked', 'Booked the sedan for an oil change and tire rotation at Kestrel Auto on December 18 at nine.'),
    item('recycling', 'en', 'note', 'Fact', 'Recycling pickup moved to Friday morning; put the blue bin out on Thursday night.',
         was='Recycling pickup is every Tuesday morning; put the blue bin out on Monday night.'),
    item('flight-old', 'en', 'note', 'Open item', 'The conference flight leaves at 7:40 on Monday.', age=25),
    item('flight-new', 'en', 'note', 'Open item', 'Correction: the conference flight now leaves at 11:15 on Monday, not 7:40.', age=3),
    item('budget-old', 'en', 'chat', 'Chat', 'The kitchen budget is 18000 dollars.', age=60),
    item('budget-new', 'en', 'chat', 'Chat', 'Updated kitchen budget: raised to 22500 dollars after the cabinet choice.', age=4),
    item('storage', 'en', 'mail', 'Storage rent notice', 'Storage unit 14B rent goes up to 96 dollars a month in February.'),
    item('library', 'en', 'note', 'Open item', 'Three library books about beekeeping are due back on December 22.'),
    item('passport', 'en', 'web', 'Passport renewal', 'Passport renewal needs two photos and the old passport; processing takes about six weeks.'),
    item('insurance', 'en', 'drive', 'Renters policy', 'The renters insurance policy renews on April 3, has a 500 dollar deductible and covers the bicycle.'),
    item('lantern-garden', 'en', 'task', 'Project Lantern', 'Project Lantern: the community garden will install twelve solar path lights before spring.',
         matter='lantern-garden'),
    item('lantern-app', 'en', 'task', 'Project Lantern', 'Project Lantern: the mobile app beta goes to testers on January 9; offline sync is unfinished.',
         matter='lantern-app'),
    item('cedar-shed', 'en', 'task', 'Project Cedar', 'Project Cedar: the backyard shed needs treated boards and a new hinge set.',
         matter='cedar-shed'),
    item('cedar-grant', 'en', 'task', 'Project Cedar', 'Project Cedar: the school grant application closes on February 1 and needs two reference letters.',
         matter='cedar-grant'),
    item('gym', 'en', 'note', 'Fact', 'The gym membership renews on March 1 at 42 dollars a month.'),
    item('internet', 'en', 'mail', 'Internet bill', 'The internet provider raises the monthly bill to 68 dollars in January unless the plan changes.'),
    item('drill', 'en', 'web', 'Hardware store listing', 'The hardware store listed the cordless drill set at 129 dollars.', age=200, expires=200),
    item('pool', 'en', 'note', 'Fact', 'The community pool is open from 6 to 20 on weekdays during summer.', age=150),
    item('stall-fee', 'en', 'web', 'Winter market', 'Winter market stall fees are 35 dollars for the weekend.', age=40, expires=-10),
    item('hallway', 'en', 'chat', 'Chat', 'We agreed to repaint the hallway pale green before the guests arrive.'),
    item('movers', 'en', 'call', 'Call to the moving company', 'Two movers and a truck are set for Saturday January 23, about four hours.'),
    item('digest', 'en', 'digest', 'Nightly summary', 'The printer was repaired, the tax folder sorted and the donation boxes dropped off.'),
    item('sourdough', 'en', 'note', 'Procedure', 'Feed the sourdough starter every morning with equal parts rye flour and water.'),
    item('bicycle', 'en', 'note', 'Open item', 'The bicycle needs new brake pads and a chain before spring.'),
    item('tax', 'en', 'cited', 'Property tax bill', 'The property tax installment of 1310 dollars is due on January 31.'),
    item('vet', 'en', 'call', 'Call to Alder Veterinary', 'The cat is due for a vaccination booster in March.'),

    item('fontanero', 'es', 'call', 'Llamada al fontanero', 'El fontanero cambiará la válvula de la ducha el jueves por la tarde y cobra 140 euros.'),
    item('reunion', 'es', 'mail', 'Aviso del colegio', 'La reunión de padres del colegio es el 12 de enero a las seis de la tarde en el gimnasio.'),
    item('luz', 'es', 'note', 'Dato', 'La factura de la luz subió a 93 euros en noviembre por la calefacción eléctrica.'),
    item('paella', 'es', 'chat', 'Conversación', 'Para la paella del domingo hacen falta arroz bomba, azafrán, judías verdes y caldo de pollo.'),
    item('tren', 'es', 'action', 'Billetes reservados', 'El tren a la costa sale el sábado a las 8:25 desde el andén 3.'),
    item('cena-old', 'es', 'note', 'Pendiente', 'La cena de aniversario es el viernes en el restaurante El Olivo.', age=20),
    item('cena-new', 'es', 'note', 'Pendiente', 'Corrección: la cena de aniversario pasa al sábado en el restaurante La Marea.', age=2),
    item('garaje', 'es', 'note', 'Dato', 'El alquiler de la plaza de garaje es de 75 euros al mes desde diciembre.',
         was='El alquiler de la plaza de garaje es de 60 euros al mes.'),
    item('fachada', 'es', 'drive', 'Acta de la junta', 'La junta de vecinos aprobó pintar la fachada en primavera con un presupuesto de 8600 euros.'),
    item('perra', 'es', 'action', 'Cita reservada', 'La perra tiene cita en la peluquería canina el 27 de diciembre; llevar su manta.'),
    item('camara', 'es', 'call', 'Llamada al taller', 'La cámara de fotos sigue en reparación; el objetivo nuevo llega en tres semanas.'),
    item('faro-huerto', 'es', 'task', 'Proyecto Faro', 'Proyecto Faro: el huerto del barrio necesita tierra nueva y dos depósitos de agua antes de marzo.',
         matter='faro-huerto'),
    item('faro-podcast', 'es', 'task', 'Proyecto Faro', 'Proyecto Faro: el segundo episodio del pódcast se graba el 14 de enero y falta la música de entrada.',
         matter='faro-podcast'),
    item('ceramica', 'es', 'note', 'Dato', 'La clase de cerámica es los miércoles a las siete y cuesta 30 euros al mes.'),
    item('estanteria', 'es', 'web', 'Tienda de muebles', 'La tienda de muebles ofrecía la estantería de roble por 210 euros.', age=240, expires=160),
    item('piscina', 'es', 'note', 'Dato', 'El horario de verano de la piscina municipal es de 10 a 21 horas.', age=160),
    item('mercadillo', 'es', 'web', 'Mercadillo de invierno', 'El mercadillo de invierno cobra 20 euros por puesto.', age=40, expires=-10),
    item('seguro-coche', 'es', 'drive', 'Póliza del coche', 'El seguro del coche vence el 3 de mayo y cubre la asistencia en carretera.'),
    item('casa', 'es', 'mail', 'Reserva de la casa rural', 'La casa rural para Semana Santa tiene cuatro habitaciones y chimenea; se pagó una señal de 150 euros.'),
    item('club', 'es', 'note', 'Pendiente', 'El club de lectura comentará una novela de misterio el primer martes de febrero.'),
)

OWNER_B = (
    item('b-gym', 'en', 'note', 'Fact', 'The gym membership renews on August 1 at 55 dollars a month.'),
    item('b-recycling', 'en', 'note', 'Fact', 'Recycling pickup is every Monday morning; put the blue bin out on Sunday night.'),
    item('b-piano', 'en', 'note', 'Fact', 'Piano lessons are on Thursdays at five with the new teacher.'),
    item('b-mooring', 'en', 'mail', 'Harbour notice', 'The sailboat mooring fee is 310 dollars, due in April.'),
    item('b-lantern', 'en', 'task', 'Project Lantern', 'Project Lantern: the paper lantern workshop needs rice paper and wire.',
         matter='lantern-workshop'),
    item('b-ceramica', 'es', 'note', 'Dato', 'La clase de cerámica es los lunes a las cinco y cuesta 45 euros al mes.'),
    item('b-natacion', 'es', 'note', 'Dato', 'El curso de natación empieza el 8 de febrero en la piscina cubierta.'),
    item('b-vino', 'es', 'note', 'Pendiente', 'En el trastero hay una caja de vino guardada para la boda de junio.'),
)

OWNERS = {'a': OWNER_A, 'b': OWNER_B}


def q(language, text, expected=None, *tags, matter=None):
    """One question. matter is passed to the search as the owner's filter would be, and the row is tagged matter_filter."""
    return {'language': language, 'q': text, 'expected': expected, 'matter': matter, 'tags': list(tags) + (['matter_filter'] if matter else [])}


CORRECTION, STALE, SAME, OTHER = 'correction', 'stale', 'same_name_project', 'other_owner'

QUESTIONS = {
    'exact': (
        q('en', 'Brightline Roofing north flashing shingles', 'roof'),
        q('en', 'late fee on the apartment lease', 'lease-fee'),
        q('en', 'mesh system office unit behind the bookshelf', 'router'),
        q('en', 'oil change and tire rotation at Kestrel Auto', 'car'),
        q('en', 'recycling pickup Friday morning blue bin', 'recycling', CORRECTION),
        q('en', 'conference flight leaves 11:15 Monday', 'flight-new', CORRECTION),
        q('en', 'updated kitchen budget cabinet choice', 'budget-new', CORRECTION),
        q('en', 'storage unit 14B rent February', 'storage'),
        q('en', 'Project Lantern community garden solar path lights', 'lantern-garden', SAME),
        q('en', 'Project Lantern mobile app beta testers offline sync', 'lantern-app', SAME),
        q('en', 'Project Cedar school grant application reference letters', 'cedar-grant', SAME),
        q('en', 'gym membership renews', 'gym', OTHER),
        q('en', 'hardware store cordless drill set', 'drill', STALE),
        q('en', 'community pool weekdays during summer', 'pool', STALE),
        q('en', 'property tax installment due January', 'tax'),
        q('es', 'fontanero válvula de la ducha jueves', 'fontanero'),
        q('es', 'reunión de padres del colegio gimnasio', 'reunion'),
        q('es', 'factura de la luz noviembre calefacción', 'luz'),
        q('es', 'tren a la costa andén sábado', 'tren'),
        q('es', 'cena de aniversario restaurante La Marea', 'cena-new', CORRECTION),
        q('es', 'alquiler plaza de garaje euros al mes', 'garaje', CORRECTION),
        q('es', 'Proyecto Faro huerto del barrio depósitos de agua', 'faro-huerto', SAME),
        q('es', 'Proyecto Faro episodio del pódcast música de entrada', 'faro-podcast', SAME),
        q('es', 'clase de cerámica cuesta al mes', 'ceramica', OTHER),
        q('es', 'tienda de muebles estantería de roble', 'estanteria', STALE),
        q('es', 'horario de verano piscina municipal', 'piscina', STALE),
        q('es', 'seguro del coche vence asistencia en carretera', 'seguro-coche'),
        q('es', 'casa rural Semana Santa señal chimenea', 'casa'),
        q('es', 'club de lectura novela de misterio', 'club'),
        q('es', 'paella del domingo arroz bomba azafrán', 'paella'),
    ),
    'paraphrase': (
        q('en', 'How much would it cost to fix the leak at the top of the house?', 'roof'),
        q('en', 'What is the penalty if the rent is paid late?', 'lease-fee'),
        q('en', 'Where did we put the wifi box in the study?', 'router'),
        q('en', 'When is the vehicle going in for maintenance?', 'car'),
        q('en', 'Is the recycling still collected on Tuesdays?', 'recycling', CORRECTION),
        q('en', 'What time is our plane to the summit?', 'flight-new', CORRECTION),
        q('en', 'How much money can we spend on the cooking area now?', 'budget-new', CORRECTION),
        q('en', 'When must the bee reading be returned?', 'library'),
        q('en', 'What lighting is planned outdoors for Lantern?', 'lantern-garden', SAME, matter='lantern-garden'),
        q('en', 'Which Lantern feature is not ready for the trial users?', 'lantern-app', SAME),
        q('en', "When is the deadline for Cedar's funding request?", 'cedar-grant', SAME),
        q('en', 'What do I pay each month to work out?', 'gym', OTHER),
        q('en', 'Which colour did we pick for the corridor walls?', 'hallway'),
        q('en', 'How many people are helping us relocate?', 'movers'),
        q('en', 'What did the power tool sell for?', 'drill', STALE),
        q('es', '¿Cuánto me van a cobrar por arreglar el grifo del baño?', 'fontanero'),
        q('es', '¿Cuándo tenemos que ir a hablar con los profesores?', 'reunion'),
        q('es', '¿Por qué pagamos tanta electricidad este otoño?', 'luz'),
        q('es', '¿A qué hora viajamos a la playa?', 'tren'),
        q('es', '¿Dónde vamos a celebrar nuestros años juntos?', 'cena-new', CORRECTION),
        q('es', '¿Cuánto vale ahora aparcar cada mes?', 'garaje', CORRECTION),
        q('es', '¿Qué obra aceptaron los propietarios para el edificio?', 'fachada'),
        q('es', '¿Qué le falta al audio de Faro?', 'faro-podcast', SAME, matter='faro-podcast'),
        q('es', '¿Qué hay que comprar para las plantas de Faro?', 'faro-huerto', SAME),
        q('es', '¿Qué día voy a modelar figuras de barro?', 'ceramica', OTHER),
        q('es', '¿Cuándo le cortan el pelo a la mascota?', 'perra'),
        q('es', '¿Cuánto tardan en devolverme el equipo fotográfico?', 'camara'),
        q('es', '¿Qué precio tenía el mueble para los libros?', 'estanteria', STALE),
        q('es', '¿Hasta cuándo está protegido el automóvil?', 'seguro-coche'),
        q('es', '¿Qué adelanto dimos por el alojamiento de abril?', 'casa'),
    ),
    'cross_language': (
        q('en', 'When is the plumber coming to change the shower valve?', 'fontanero'),
        q('en', "When is the school parents' meeting?", 'reunion'),
        q('en', 'How high was the November electricity bill?', 'luz'),
        q('en', 'Which platform does the train to the coast leave from?', 'tren'),
        q('en', 'Which restaurant is the anniversary dinner at now?', 'cena-new', CORRECTION),
        q('en', 'How much is the parking space rent since December?', 'garaje', CORRECTION),
        q('en', 'What budget did the neighbours approve for painting the facade?', 'fachada'),
        q('en', 'What does the Faro podcast still need?', 'faro-podcast', SAME),
        q('en', 'What does the Faro vegetable garden need before March?', 'faro-huerto', SAME),
        q('en', 'Which day is the pottery class?', 'ceramica', OTHER),
        q('en', 'How much was the oak bookcase at the furniture store?', 'estanteria', STALE),
        q('en', 'What are the summer opening hours of the municipal pool?', 'piscina', STALE),
        q('en', 'When does the car insurance expire?', 'seguro-coche'),
        q('en', 'How many bedrooms does the Easter cottage have?', 'casa'),
        q('en', "What do we need for Sunday's paella?", 'paella'),
        q('es', '¿Cuánto pide Brightline Roofing por reparar el tejado?', 'roof'),
        q('es', '¿Cuál es el recargo por pagar tarde el alquiler del piso?', 'lease-fee'),
        q('es', '¿Cuándo es el cambio de aceite en Kestrel Auto?', 'car'),
        q('es', '¿Qué día pasa ahora la recogida de reciclaje?', 'recycling', CORRECTION),
        q('es', '¿A qué hora sale el vuelo del lunes para el congreso?', 'flight-new', CORRECTION),
        q('es', '¿Cuál es el nuevo presupuesto de la cocina?', 'budget-new', CORRECTION),
        q('es', '¿Cuándo sube el precio del trastero 14B?', 'storage'),
        q('es', '¿Cuántas luces solares lleva el proyecto Lantern?', 'lantern-garden', SAME),
        q('es', '¿Cuándo llega la beta de la app Lantern a los probadores?', 'lantern-app', SAME),
        q('es', '¿Cuándo cierra la solicitud de la beca del proyecto Cedar?', 'cedar-grant', SAME),
        q('es', '¿Cuándo se renueva la cuota del gimnasio?', 'gym', OTHER),
        q('es', '¿Cuánto costaba el taladro inalámbrico?', 'drill', STALE),
        q('es', '¿Qué cubre el seguro de inquilinos?', 'insurance'),
        q('es', '¿Cuándo vence el pago del impuesto de la vivienda?', 'tax'),
        q('es', '¿Cuándo hay que vacunar al gato?', 'vet'),
    ),
    'negative': (
        q('en', 'When are the piano lessons?', None, OTHER),
        q('en', 'What is the sailboat mooring fee?', None, OTHER),
        q('en', 'Which paper does the lantern workshop need?', None, OTHER),
        q('en', 'What are the winter market stall fees?', None, STALE),
        q('en', 'How long is the dishwasher warranty?', None),
        q('en', 'Which hotel did we book in Lisbon?', None),
        q('en', 'How much was the laptop repair?', None),
        q('en', "When is the neighbour's housewarming party?", None),
        q('en', 'What size are the bedroom curtains?', None),
        q('en', 'Who is sponsoring Project Cedar?', None, SAME),
        q('en', 'What is the advertising budget for Project Lantern?', None, SAME),
        q('en', 'When does the museum pass expire?', None),
        q('en', 'What did the electrician say about the fuse box?', None),
        q('en', 'How many chairs did we order for the patio?', None),
        q('en', 'What is the ferry timetable to the island?', None),
        q('es', '¿Cuándo empieza el curso de natación?', None, OTHER),
        q('es', '¿Para qué boda guardamos la caja de vino?', None, OTHER),
        q('es', '¿Cuánto cobra el mercadillo de invierno por puesto?', None, STALE),
        q('es', '¿Qué garantía tiene la lavadora?', None),
        q('es', '¿En qué hotel de Sevilla dormimos?', None),
        q('es', '¿Cuánto costó arreglar el ordenador portátil?', None),
        q('es', '¿Cuándo es la fiesta de cumpleaños de la abuela?', None),
        q('es', '¿Qué medida tienen las cortinas del salón?', None),
        q('es', '¿Quién patrocina el Proyecto Faro?', None, SAME),
        q('es', '¿Cuál es el presupuesto de publicidad del Proyecto Faro?', None, SAME),
        q('es', '¿Cuándo caduca el abono del museo?', None),
        q('es', '¿Qué dijo el electricista sobre los fusibles?', None),
        q('es', '¿Cuántas sillas pedimos para la terraza?', None),
        q('es', '¿A qué hora sale el ferri a la isla?', None),
        q('es', '¿Cuánto pagamos por las lecciones de guitarra?', None),
    ),
}


def journal(*labels):
    """Invented task journal rows, one click per label, with the columns Memory and Playbooks read."""
    return [{'kind': 'click', 'label': label, 'tag': 'button', 'ctype': None, 'cls': 'routine', 'page_sig': '[]', 'value_key': None}
            for label in labels]


# The characterization that can only be asked of a playbook.
NEEDS_A_PLAYBOOK = ('invalidated_trajectories_count', 'playbook_outlives_invalidation', 'failures_before_demotion',
                    'demotion_survives_relearning', 'successes_lift_demotion', 'latest_trace_replaces_path',
                    'similar_errand_replaces_path', 'playbook_expires')
# The learner's invented site. The two errands share two of their three words.
LEARNER = {'site': 'supplies.example', 'errand': 'download invoice portal', 'similar_errand': 'delete invoice portal',
           'path': journal('Billing', 'March', 'Download'), 'new_path': journal('Documents', 'Export')}


def characterize(folder):
    """What the production Memory and Playbooks do, one temporary store per case. See the module docstring for each answer."""
    site, errand, similar = LEARNER['site'], LEARNER['errand'], LEARNER['similar_errand']
    path, new_path = LEARNER['path'], LEARNER['new_path']

    out, enough = {}, 3          # the completed runs a case starts from

    def store(name, runs=None):
        runs = enough if runs is None else runs
        m = memory.Memory(os.path.join(folder, 'learner-%s.sqlite3' % name))
        p = memory.Playbooks(m)
        for n in range(runs):
            run(m, 'T-%d' % n, path)
        return m, p

    def run(m, task, rows, intent=errand):
        if not m.record(site, intent, rows, 0, task):
            raise RuntimeError('the learner did not record run %s' % task)

    def retire(m):
        if m.invalidate(site, path[1]['label'], 'label gone') != enough:
            raise RuntimeError('invalidate did not retire every run')

    def built(p, **kwargs):
        pid = p.learn(site, errand, path, **kwargs)
        if pid is None:
            raise RuntimeError('the completed runs made no playbook')
        return pid

    def takes(p, rows):
        found = p.find(site, errand)
        return bool(found) and [s['label'] for s in found['steps']] == [r['label'] for r in rows]

    def demoted(p):
        found = p.find(site, errand)
        if found:
            return bool(found['demoted'])
        return any(s['demoted'] for s in p.stats() if s['site'] == site)          # find() may no longer return a demoted one

    def fail_until_demoted(p, pid):
        for n in range(1, 21):
            p.note(pid, False)
            if demoted(p):
                return n
            if p.find(site, errand) is None:
                raise RuntimeError('the failing playbook is no longer found and is not demoted')
        return None

    m, p = store('first', runs=0)
    needed = None
    for n in range(1, 11):
        run(m, 'T-%d' % n, path)
        if p.learn(site, errand, path) is not None:
            needed = n
            break
    out['runs_before_a_playbook'] = needed
    enough = max(enough, needed or 0)

    m, p = store('retired')
    retire(m)
    out['invalidated_trajectories_hinted'] = m.hints(site, errand) is not None

    if needed is None:
        out.update(dict.fromkeys(NEEDS_A_PLAYBOOK))
    else:
        # One run short of a playbook, all retired, then one new run: only counting the retired ones can make a playbook. Where
        # one run makes a playbook, a new run would make it by itself: one retired run is asked about alone.
        short = max(1, needed - 1)
        m, p = store('mixed', runs=short)
        if m.invalidate(site, path[1]['label'], 'label gone') != short:
            raise RuntimeError('invalidate did not retire the earlier runs')
        if needed > 1:
            run(m, 'T-valid', path)
        out['invalidated_trajectories_count'] = p.learn(site, errand, path) is not None

        m, p = store('built-then-retired')
        built(p)
        retire(m)
        out['playbook_outlives_invalidation'] = takes(p, path) and not demoted(p)

        m, p = store('demoted')
        out['failures_before_demotion'] = fail_until_demoted(p, built(p))
        run(m, 'T-new', new_path)
        p.learn(site, errand, new_path)
        out['demotion_survives_relearning'] = demoted(p)

        m, p = store('recovering')
        pid = built(p)
        was_demoted = fail_until_demoted(p, pid) is not None
        for _ in range(100):
            p.note(pid, True)
        out['successes_lift_demotion'] = was_demoted and not demoted(p)

        m, p = store('latest')
        built(p)
        run(m, 'T-new', new_path)
        p.learn(site, errand, new_path)
        out['latest_trace_replaces_path'] = takes(p, new_path)

        m, p = store('similar')
        built(p)
        run(m, 'T-other', new_path, similar)
        p.learn(site, similar, new_path)
        out['similar_errand_replaces_path'] = takes(p, new_path)

    m, p = store('aged')
    if m.hints(site, errand) is None:          # "expired" means nothing unless they were offered first
        raise RuntimeError('the completed runs were never hinted')
    out['trajectory_hints_expire'] = m.hints(site, errand, now=time.time() + 61 * DAY) is None
    if needed is not None:
        built(p, now=time.time() - 365 * DAY)
        out['playbook_expires'] = p.find(site, errand) is None
    return out


def pseudonym(owner, key):
    return '%s-%s' % (owner, hashlib.sha256(key.encode()).hexdigest()[:10])


def clock():
    return NOW


def build_store(folder, owner):
    """One owner's temporary index, written through MemoryIndex.put. A fixture the index refuses or flags is an error."""
    ix = memory_index.MemoryIndex(os.path.join(folder, 'owner-%s.sqlite3' % owner), now=clock)
    with ix.db() as db:          # one transaction: a commit per item is slow on a slow disk
        for it in OWNERS[owner]:
            versions = ([(it['was'], it['age'] + 30)] if it['was'] else []) + [(it['text'], it['age'])]
            for text, age in versions:
                done = ix.put(it['source'], it['key'], text, it['title'], NOW - age * DAY, matter=it['matter'],
                              expires=None if it['expires'] is None else NOW + it['expires'] * DAY, db=db)
                if not done.get('indexed') or done.get('flag'):
                    raise RuntimeError('fixture %s was not stored as written: %s' % (it['key'], done))
    return ix


class Recorder:
    """The index RecallBench is given: the store's own search and database, keeping what each search answered and how long it took."""

    def __init__(self, ix):
        self.ix, self.db, self.asked = ix, ix.db, {}          # asked: (query, matter) -> (hits, milliseconds)
        self.reworded = []          # [written, searched for] where the search did not look for the question as it is written

    def search(self, query, source=None, matter=None, limit=TOP):
        narrowed = {'source': source} if source else {}
        started = time.perf_counter()
        out = self.ix.search(query, matter=matter, limit=limit, **narrowed)
        self.asked[query, matter] = (out['hits'], (time.perf_counter() - started) * 1000)
        if out.get('query', query.strip()) != query.strip():
            self.reworded.append([query, out['query']])
        return {'hits': out['hits']}


def ask_batch(ix, bench_path, entries, reworded=None):
    """(case_id, kind, question) entries, at most BATCH, as complete rows. Those with an answer go through RecallBench.run; a
    negative has nothing for it to find and is searched directly. A list given as reworded gets the Recorder's."""
    recorder = Recorder(ix)
    by_key = {it['key']: it for it in OWNER_A}
    mine = {(it['source'], it['key']): pseudonym('a', it['key']) for it in OWNER_A}
    answered = [(case_id, question) for case_id, kind, question in entries if kind != 'negative']
    judged = {}
    if answered:
        bench = memory_bench.RecallBench(recorder, bench_path, now=ix.now)
        bench.set_questions([{'q': question['q'], 'matter': question['matter'],
                              'expect': {'source': by_key[question['expected']]['source'], 'ref': question['expected']}}
                             for _, question in answered])
        judged = {case_id: row for (case_id, _), row in zip(answered, bench.run()['rows'])}
    rows = []
    for case_id, kind, question in entries:
        # RecallBench saves a question without its surrounding spaces and searches for that.
        asked = (question['q'] if kind == 'negative' else question['q'].strip(), question['matter'])
        if kind == 'negative':
            recorder.search(question['q'], matter=question['matter'])
        if asked not in recorder.asked:     # RecallBench.run turns a search that raised into a miss
            raise RuntimeError('%s: the search did not answer' % case_id)
        found, elapsed = recorder.asked[asked]
        hits = []
        for h in found[:TOP]:
            name = mine.get((h.get('source'), h.get('ref')))
            if name is None:
                raise RuntimeError('%s: the search returned an item this owner does not hold' % case_id)
            hits.append(name)
        key = question['expected']
        if kind == 'negative':
            rank, reason = None, 'unsupported hit' if hits else None
        else:
            rank, reason = judged[case_id]['rank'], judged[case_id]['miss']
        rows.append({'id': case_id, 'kind': kind, 'language': question['language'],
                     'source_language': by_key[key]['language'] if key else None, 'tags': list(question['tags']),
                     'expected': pseudonym('a', key) if key else None, 'hits': hits, 'rank': rank, 'reason': reason,
                     'elapsed_ms': round(elapsed, 3)})
    if reworded is not None:
        reworded += recorder.reworded
    return rows


def ask(ix, bench, case_id, kind, question):
    """One question as one row, with the recall test file of bench."""
    return ask_batch(ix, bench.path, [(case_id, kind, question)])[0]


def source_sha():
    """The commit the checkout is at, or "unknown". A copy inside another repository is in none of its commits, so the commit must
    hold the runner, the measured files and the helpers as they are on disk: an edit that is not committed is in no commit.
    Reads only."""
    # git sets these for hooks; they would name another repository's commit.
    env = {k: v for k, v in os.environ.items() if k not in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_NAMESPACE')}
    here = os.path.dirname(os.path.abspath(__file__))
    names = [os.path.basename(path) for path in (__file__, *(module.__file__ for module in MEASURED))] + list(HELPERS)

    def git(*args):
        return subprocess.run(['git', *args], cwd=here, env=env, capture_output=True, text=True, timeout=30)

    try:
        head = git('rev-parse', '--verify', 'HEAD')
        if head.returncode:
            return 'unknown'
        held = git('ls-tree', head.stdout.strip(), '--', *names)          # "mode type id<tab>name"
        on_disk = git('hash-object', '--', *names)          # the ids git would give the files as they are now
    except (OSError, subprocess.SubprocessError):
        return 'unknown'
    if held.returncode or on_disk.returncode:
        return 'unknown'
    committed = {name: meta.split()[2] for meta, name in (line.split('\t', 1) for line in held.stdout.splitlines())}
    if committed != dict(zip(names, on_disk.stdout.split())):
        return 'unknown'
    return head.stdout.strip()


def code_digest():
    out = {}
    for module in MEASURED:
        with open(module.__file__, 'rb') as f:
            out[os.path.basename(module.__file__)] = hashlib.sha256(f.read()).hexdigest()
    return out


def stored_otherwise(stores):
    """[owner, ref, title, text] for each item a store holds differently from how it is written here. MemoryIndex.put scrubs a
    text through files that are not measured (recall, packets), so a change there shows in fixture_digest."""
    out = []
    for owner, ix in stores.items():
        written = {it['key']: (it['title'], it['text']) for it in OWNERS[owner]}
        with ix.db() as db:
            for r in db.execute('SELECT ref, title, text FROM items ORDER BY ref, source'):
                if (r['title'], r['text']) != written.get(r['ref']):
                    out.append([owner, r['ref'], r['title'], r['text']])
    return out


def fixture_digest(stored=(), reworded=()):
    """The fixtures as written here, and what the run made of any of them (stored_otherwise, Recorder.reworded)."""
    fixtures = {'now': NOW, 'owners': OWNERS, 'questions': QUESTIONS, 'learner': LEARNER}
    if stored or reworded:
        fixtures['as_run'] = {'stored': list(stored), 'reworded': list(reworded)}
    return hashlib.sha256(json.dumps(fixtures, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()


def run_synthetic():
    """The report that --synthetic --json prints. Works in a temporary folder that is removed afterwards."""
    numbered = [('%s-%02d' % (kind, n), kind, question) for kind in KINDS for n, question in enumerate(QUESTIONS[kind], 1)]
    cases, batches, reworded = [], [], []
    with tempfile.TemporaryDirectory(prefix='learning-m0-') as folder:
        stores = {owner: build_store(folder, owner) for owner in OWNERS}
        for start in range(0, len(numbered), BATCH):
            batch = ask_batch(stores['a'], os.path.join(folder, 'recall-test.json'), numbered[start:start + BATCH], reworded)
            batches.append(len(batch))
            cases += batch
        stored = stored_otherwise(stores)
        characterization = characterize(folder)
    return {'schema': SCHEMA, 'source_sha': source_sha(), 'code_digest': code_digest(), 'fixture_digest': fixture_digest(stored, reworded),
            'options': {'top': TOP, 'batch': BATCH}, 'batches': batches, 'cases': cases, 'characterization': characterization}


def main(argv=None):
    p = argparse.ArgumentParser(description='Learning baseline M0 on invented data.')
    p.add_argument('--synthetic', action='store_true', required=True, help='the only data there is: invented owners and questions')
    p.add_argument('--json', action='store_true', required=True, help='print the report as JSON')
    p.parse_args(argv)
    print(json.dumps(run_synthetic(), indent=1))


if __name__ == '__main__':
    main()
