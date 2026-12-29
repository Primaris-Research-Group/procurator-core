---
title: PROCURATOR in Spanish (Español)
product: core
release: 0.59.16
status: tested
audience: owner
---
# PROCURATOR in Spanish (Español)

PROCURATOR writes to its owner in English or Spanish. You choose once, on the first screen of the server installer, and everything after it follows: the setup page, Telegram, the approval cards, the dashboard and the installers for your computers.

**¿Prefiere leer en español?** La guía rápida está más abajo, en [español](#espanol).

## What is in Spanish

| Where | How the language is chosen |
|---|---|
| **The server installer** | It asks *1) English 2) Español* before anything else. `--lang es` skips the question |
| **The setup page and the passkey page** | They open in the language you chose in the installer. If nobody chose one (an unattended install), they follow your browser. **English / Español** at the top of the setup page switches it |
| **Telegram** | Replies, approval cards, notices and their buttons follow your language. `/language es` or `/idioma es` changes it at any time |
| **The dashboard** | The same setting: **Settings**, or `/language es` |
| **The Mac and Windows installers** | They follow the computer's own language. In the first six seconds, press **E** for Spanish or **N** for English |
| **PROCURATOR-X** (0.3.2 and later) | It reads the language your server already has. Nobody is asked again |

There is one setting. Changing it in one place changes it everywhere.

Your language is the one PROCURATOR writes to **you** in. Emails, messages and calls to other people stay in the language of the person who receives them.

## Choose it, or change it later

**On a new server.** Run the installer as usual and type `2`. To skip the question, add `--lang es` to the second line:

```bash
curl -fsSL https://raw.githubusercontent.com/Primaris-Research-Group/procurator-core/main/bin/install.sh -o install.sh
sudo bash install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git --lang es
```

Run both lines in the **server's console**, not in the Terminal of your own Mac or PC. They install a server.

**On a server that is already running.** Any one of these does it:

- In Telegram: `/language es` (`/language en` to go back).
- On the dashboard: **Settings**.
- In the server's console: `sudo procurator language es`.

Spanish needs PROCURATOR 0.58.7 for Telegram and 0.58.8 for the installers and the dashboard. On an older server, run the two lines above again: they [upgrade it](upgrade-and-backup.md) and switch it to Spanish. Use the downloaded `install.sh`, as above; the copy already on an older server does not know `--lang`.

**On a computer, from a terminal.** The shell installers take the same option: `bash install-procurator-browser-mac.sh --lang es`.

## Approvals work the same way

- **The card is translated; what it approves is not.** An approval is bound to a fingerprint of the exact content, never to the words around it. Commands, codes, addresses, amounts and the text of your emails are shown exactly as they are.
- **Websites in Spanish get the same cards.** "Comprar ahora", "Pagar", "Enviar", "Eliminar cuenta" and "Acepto los términos" stop for you as their English twins do, and "1.284,20" is read as 1,284.20.
- **A website in another language asks more often.** On a page that is neither English nor Spanish, no button counts as routine: each one comes to you.
- **The vault signs in on Spanish sign-in pages** by the same rules as on English ones: it finds "Iniciar sesión" and "Siguiente", asks you where to send the code in the site's own words, and never presses "Crear cuenta", "Pagar" or "No soy un robot". This needs browser worker 1.9.2 on your computer. It is tested on copies of sign-in pages, not yet proven on many real sites. If one stops, finish it with `/webtakeover` and [tell us](https://github.com/Primaris-Research-Group/procurator-core/issues) what the page said.
- **The emergency notice is in Spanish.** A message such as "Tengo dolor en el pecho" gets the fixed 911 and 988 notice in Spanish.

How this is built: [Languages](../engineering/21-languages.md).

## Still in English

- `sudo procurator setup` and `sudo procurator doctor`.
- This manual, except the guide below, and `/manual` in Telegram.
- Some approval cards (calendar and health), and dashboard parts that are rarely used.
- Two commands you type on the computer itself: `vault-passkey` and `owner-chrome`.

## Status

**Partly proven.** The installer runs in Spanish on a new machine with every change to the code, and the pages, cards and approval rules have automated tests. On December 22, 2026 a new owner installed it in Spanish, with help, on a new server with an iPhone and a Mac. No Windows PC has been set up in Spanish yet, and a fluent reviewer has not signed off the wording. If a sentence reads badly, [tell us](https://github.com/Primaris-Research-Group/procurator-core/issues).

## Español

Una guía corta para instalar PROCURATOR en español. Necesita una tarjeta para pagar el servidor, un teléfono con Telegram y unos 20 minutos.

**Antes de pegar o abrir algo, mire en qué pantalla está:**

| Qué | En qué pantalla | Cómo se reconoce | Nunca |
|---|---|---|---|
| Las dos líneas de instalación y toda línea `sudo procurator …` | **La consola del servidor**: la web de su proveedor › su servidor › **Console** | La línea empieza con `root@` | En la Terminal de su Mac o PC |
| El enlace de configuración (cuatro pasos) | **Su teléfono**, o el navegador de una computadora. En el teléfono es más fácil: allí están Telegram y la llave de acceso | La página dice PROCURATOR | En un chat, un correo o una captura de pantalla. Quien lo abre se convierte en el propietario |
| El instalador para Mac o Windows | **La computadora que va a añadir** | Un archivo que se descarga y se abre con doble clic. Su ventana pide la **línea para añadir** | En el servidor |
| La línea para añadir (dirección, espacio, código) | **La ventana del instalador**. Se crea en el panel: **Computadoras › Añadir una computadora** | Empieza con `https://` y termina con un código | En la consola del servidor |
| Los comandos que empiezan con `/` | **Telegram**, uno por mensaje | Su bot contesta | En una consola |

**1. Cree un servidor. En DigitalOcean: **Create › Droplets › Ubuntu 24.04 › Basic › Regular, 4 GB**. Elija 8 GB si también va a usar PROCURATOR-X. Ponga una contraseña de root.

**2. Abra la consola del servidor.** Pulse el servidor nuevo y luego **Console**. La línea debe empezar con `root@`. No use la Terminal de su propia Mac o PC.

**3. Pegue estas dos líneas:**

```bash
curl -fsSL https://raw.githubusercontent.com/Primaris-Research-Group/procurator-core/main/bin/install.sh -o install.sh
sudo bash install.sh --repo https://github.com/Primaris-Research-Group/procurator-core.git --lang es
```

Tarda unos diez minutos y termina con un enlace de configuración.

**4. Abra el enlace en su teléfono.** La página tiene cuatro pasos: su clave del modelo de IA, su bot de Telegram, su teléfono y su llave de acceso. Después de pulsar **Iniciar** en Telegram, la página pregunta **¿Es usted?** con el nombre y la foto de la cuenta: responda **Sí** solo si es la suya. El enlace sirve una vez, y quien lo use será el propietario: no lo comparta ni lo muestre en una captura de pantalla.

**5. Salude a su bot en Telegram.** Le hará unas preguntas cortas. Envíe `/panel` cuando quiera abrir su panel.

**6. Añada su computadora.** En el panel: **Computadoras › Añadir una computadora › Crear un código**. Descargue el instalador, ábralo y pegue la línea completa (dirección, espacio, código). Si la ventana termina con **FALTA UN PASO**, la computadora todavía no está añadida: abra el instalador de nuevo y pegue una línea nueva:

- Mac: [PROCURATOR-for-Mac.pkg](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Mac.pkg)
- Windows: [PROCURATOR-for-Windows.cmd](https://github.com/Primaris-Research-Group/procurator-core/releases/latest/download/PROCURATOR-for-Windows.cmd)

Si el instalador se abre en inglés, pulse la tecla **E** en los primeros seis segundos. La computadora y el panel muestran el mismo código; si coinciden, apruebe en su teléfono con **Mismo código: añadir**.

**Sus contactos de Apple.** Con su cuenta de Apple conectada en el panel (**Cuentas**), pida por ejemplo «busque el teléfono de Ana en mis contactos». Se busca por nombre, por correo o por al menos cuatro cifras del número; los acentos no importan. Si coinciden varias personas, le pregunta cuál es. Solo lee: no añade, cambia ni borra contactos, y encontrar uno no envía nada. Una llamada o un correo a esa persona sigue necesitando su aprobación. Si revoca la contraseña de aplicación en Apple, pulse también **Comprobar de nuevo** o desconecte la cuenta en el panel: hasta entonces, una copia de la agenda puede responder durante diez minutos como máximo.

**Para cambiar de idioma:** envíe `/language es` o `/language en` a su bot.

**Si algo falla:** en la consola del servidor, escriba `sudo procurator doctor`. Comprueba cada parte y dice cómo arreglarla (en inglés, por ahora).
