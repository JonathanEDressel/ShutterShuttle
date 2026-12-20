"""Translations. English is the source text: `_("Send to phone")` returns the Spanish string when Spanish is on.

The desktop app follows Settings > Language (Auto = the Windows display language). The phone page follows the
phone's own language (its Accept-Language header), so each phone gets the page in its own language.
To add a language: add its name to LANGUAGES and a dictionary like ES, then list it in _TABLES / _PHONE.
"""

from __future__ import annotations

import datetime as _dt
import json

from . import winextras

LANGUAGES = {"en": "English", "es": "Español"}
_lang = "en"


def set_language(choice: str | None) -> str:
    """'auto' (follow the OS), 'en' or 'es'. Returns the language now in use."""
    global _lang
    code = winextras.system_language() if choice in (None, "", "auto") else choice
    _lang = code if code in LANGUAGES else "en"
    return _lang


def current() -> str:
    return _lang


def _(text: str, **values) -> str:
    table = _TABLES.get(_lang)
    out = table.get(text, text) if table else text
    return out.format(**values) if values else out


def plural(n: int, one: str, many: str, **values) -> str:
    """plural(3, "1 photo", "{n} photos") -> "3 photos" (or "3 fotos")."""
    return _(one if n == 1 else many, n=f"{n:,}", **values)


_WEEKDAYS = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
             "es": ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]}
_MONTHS = {"en": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
           "es": ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]}


def day_label(day: _dt.date, today: _dt.date | None = None) -> str:
    today = today or _dt.date.today()
    if day == today:
        return _("Today")
    if day == today - _dt.timedelta(days=1):
        return _("Yesterday")
    wd, mon = _WEEKDAYS[_lang][day.weekday()], _MONTHS[_lang][day.month - 1]
    year = f" {day.year}" if day.year != today.year else ""
    return f"{wd} {day.day} {mon}{year}" if _lang == "es" else f"{wd}, {mon} {day.day}{year}"


def clock(t: _dt.datetime) -> str:
    if _lang == "en":
        return t.strftime("%I:%M %p").lstrip("0")
    return t.strftime("%H:%M")


# ---- the phone page --------------------------------------------------------------------------------
def phone_language(accept_language: str) -> str:
    """Pick the phone page language from the browser's Accept-Language header."""
    for part in (accept_language or "").split(","):
        code = part.split(";")[0].strip()[:2].lower()
        if code in LANGUAGES:
            return code
    return "en"


def phone_page(template: str, lang: str) -> str:
    """Translate the phone page: static HTML by exact replacement, and the script's strings via a table."""
    head, sep, script = template.partition("<script>")
    pairs = _PHONE_HTML.get(lang, [])
    for en, other in pairs:
        head = head.replace(en, other)
    strings = json.dumps(_PHONE_JS.get(lang, {}), ensure_ascii=False).replace("</", "<\\/")
    script = script.replace("{{STRINGS}}", strings)
    return (head + sep + script).replace("{{LANG}}", lang)


# =====================================================================================================
# Spanish
# =====================================================================================================
ES = {
    # main window
    "Phone photos, straight to this PC.": "Fotos del teléfono, directo a este PC.",
    "★ Update": "★ Actualizar",
    "Send to phone": "Enviar al teléfono",
    "Support": "Apoyar",
    "Scan with your iPhone camera": "Escanea con la cámara del iPhone",
    "Same Wi-Fi as this PC": "Misma red Wi-Fi que este PC",
    "file landed": "archivo recibido",
    "files landed": "archivos recibidos",
    "Change": "Cambiar",
    "Open": "Abrir",
    "RECENT ARRIVALS": "RECIBIDO HACE POCO",
    "History →": "Historial →",
    "Photos you receive will show up here  ·  drop files on this window to send them to your phone":
        "Aquí verás las fotos que recibas  ·  arrastra archivos a esta ventana para enviarlos a tu teléfono",
    "Waiting for your phone": "Esperando a tu teléfono",
    "Link copied": "Enlace copiado",
    "Using {ip}": "Usando {ip}",
    "Couldn't start the receiver:\n{error}": "No se pudo iniciar el receptor:\n{error}",
    # support
    "Support ShutterShuttle": "Apoya ShutterShuttle",
    "ShutterShuttle is free and open source. If it saved you a few emails to yourself, chipping in keeps it "
    "going. Thank you!": "ShutterShuttle es gratis y de código abierto. Si te ahorró unos cuantos correos a ti "
                         "mismo, tu aporte lo mantiene vivo. ¡Gracias!",
    "♥  Sponsor on GitHub": "♥  Patrocinar en GitHub",
    "Or send crypto": "O envía criptomonedas",
    "Copy": "Copiar",
    "Copied ✓": "Copiado ✓",
    # send menu
    "Photos & files…": "Fotos y archivos…",
    "Pick files to send": "Elige archivos para enviar",
    "Clipboard text": "Texto copiado",
    "Send what you copied (Ctrl+V)": "Envía lo que copiaste (Ctrl+V)",
    "or drag files onto this window": "o arrastra archivos a esta ventana",
    "Pick photos or videos to send to your phone": "Elige fotos o videos para enviar a tu teléfono",
    "Photos & videos": "Fotos y videos",
    "All files": "Todos los archivos",
    "Nothing to send there": "No hay nada que enviar ahí",
    "Already on its way": "Ya va en camino",
    "1 file ready on your phone": "1 archivo listo en tu teléfono",
    "{n} ready on your phone": "{n} listos en tu teléfono",
    "Copy some text first": "Primero copia algún texto",
    "Text sent to your phone": "Texto enviado a tu teléfono",
    "Stop offering 1 item to your phone?\n\nNothing is deleted. It just disappears from the phone page.":
        "¿Dejar de ofrecer 1 elemento a tu teléfono?\n\nNo se borra nada. Solo desaparece de la página del teléfono.",
    "Stop offering {n} items to your phone?\n\nNothing is deleted. They just disappear from the phone page.":
        "¿Dejar de ofrecer {n} elementos a tu teléfono?\n\nNo se borra nada. Solo desaparecen de la página del "
        "teléfono.",
    # right-click menu
    "📤  Send photos & files to phone…": "📤  Enviar fotos y archivos al teléfono…",
    "📋  Send clipboard text to phone": "📋  Enviar el texto copiado al teléfono",
    "📂  Open photos folder": "📂  Abrir la carpeta de fotos",
    "🗂  Change photos folder…": "🗂  Cambiar la carpeta de fotos…",
    "🔗  Copy phone link": "🔗  Copiar el enlace del teléfono",
    "🕘  History": "🕘  Historial",
    "⚙  Settings": "⚙  Ajustes",
    "✨  Check for updates": "✨  Buscar actualizaciones",
    "♥  Support ShutterShuttle": "♥  Apoyar ShutterShuttle",
    "⤓  Hide to tray": "⤓  Ocultar en la bandeja",
    "✕  Quit": "✕  Salir",
    "Checking for updates…": "Buscando actualizaciones…",
    "Couldn't change that:\n{error}": "No se pudo cambiar:\n{error}",
    "New link made. Scan again on your phone": "Enlace nuevo. Vuelve a escanear con tu teléfono",
    "Where should photos land?": "¿Dónde quieres guardar las fotos?",
    "Can't save photos there:\n{error}": "No se pueden guardar fotos ahí:\n{error}",
    # updates
    "ShutterShuttle update": "Actualización de ShutterShuttle",
    "Version {version} is ready. Open ShutterShuttle to update.":
        "La versión {version} está lista. Abre ShutterShuttle para actualizar.",
    "Couldn't reach GitHub": "No se pudo conectar con GitHub",
    "{version} is out!": "¡Salió la {version}!",
    "You're up to date ✓": "Tienes la última versión ✓",
    # events, feed, notifications
    "{name} connected": "{name} se conectó",
    "↗  {name} sent to phone": "↗  {name} enviado al teléfono",
    "↺  {n} already here, skipped": "↺  {n} ya estaban aquí, omitidos",
    "↺  {name} is already here": "↺  {name} ya está aquí",
    "failed": "falló",
    "Clipboard text sent to your phone": "Texto copiado enviado a tu teléfono",
    "your phone": "tu teléfono",
    "Text from phone copied": "Texto del teléfono copiado",
    "Text from {phone}": "Texto de {phone}",
    "Copied to your clipboard:\n{text}": "Copiado a tu portapapeles:\n{text}",
    "Copied again": "Copiado de nuevo",
    "1 photo landed": "Llegó 1 foto",
    "{n} photos landed": "Llegaron {n} fotos",
    " from {phones}": " de {phones}",
    "ShutterShuttle is still running": "ShutterShuttle sigue funcionando",
    "It's in the tray, ready for your phone. Right-click the icon to quit.":
        "Está en la bandeja, listo para tu teléfono. Haz clic derecho en el icono para salir.",
    "Receiving {name}{who} ({size}) · {pct}%": "Recibiendo {name}{who} ({size}) · {pct}%",
    " from {phone}": " de {phone}",
    "Receiving {n} files · {got} of {total}": "Recibiendo {n} archivos · {got} de {total}",
    "{size} landed": "{size} recibidos",
    "{n} sent to phone": "{n} enviados al teléfono",
    "Dark mode on": "Modo oscuro activado",
    "Light mode on": "Modo claro activado",
    # tray
    "Open ShutterShuttle": "Abrir ShutterShuttle",
    "Send files to phone…": "Enviar archivos al teléfono…",
    "Send clipboard text to phone": "Enviar el texto copiado al teléfono",
    "Open photos folder": "Abrir la carpeta de fotos",
    "History": "Historial",
    "Settings": "Ajustes",
    "Check for updates": "Buscar actualizaciones",
    "Quit": "Salir",
    # settings
    "ShutterShuttle settings": "Ajustes de ShutterShuttle",
    " Settings": " Ajustes",
    "Sort into date folders": "Ordenar en carpetas por fecha",
    "Photos land in Year → Month folders, by the date they were taken.":
        "Las fotos van a carpetas Año → Mes, según la fecha en que se tomaron.",
    "Convert HEIC to JPG": "Convertir HEIC a JPG",
    "iPhone photos open in any app. The date and location are kept.":
        "Las fotos del iPhone se abren en cualquier app. Se conservan la fecha y la ubicación.",
    "A folder for each phone": "Una carpeta para cada teléfono",
    "Each phone gets its own subfolder, named after the phone.":
        "Cada teléfono tiene su propia subcarpeta, con el nombre del teléfono.",
    "Start with Windows": "Iniciar con Windows",
    "Starts quietly in the tray when you sign in, ready for your phone.":
        "Se inicia en la bandeja al entrar en Windows, listo para tu teléfono.",
    "Available in the installed ShutterShuttle.exe.": "Disponible en el ShutterShuttle.exe instalado.",
    "Keep running in the tray": "Seguir funcionando en la bandeja",
    "Closing the window keeps ShutterShuttle ready in the tray.":
        "Al cerrar la ventana, ShutterShuttle sigue listo en la bandeja.",
    "Theme": "Tema",
    "Language": "Idioma",
    "Auto": "Auto",
    "Light": "Claro",
    "Dark": "Oscuro",
    "Phone link": "Enlace del teléfono",
    "Phones keep working without rescanning. Make a new link to disconnect them all.":
        "Los teléfonos siguen funcionando sin volver a escanear. Crea un enlace nuevo para desconectarlos a todos.",
    "New link": "Enlace nuevo",
    "Make a new phone link?\n\nPhones that saved the old link (or added it to their Home Screen) will need to "
    "scan the new QR code.": "¿Crear un enlace nuevo?\n\nLos teléfonos que guardaron el enlace anterior (o lo "
                             "añadieron a la pantalla de inicio) tendrán que escanear el código QR nuevo.",
    "Checking…": "Buscando…",
    # update dialog
    "A fresh version is here!": "¡Hay una versión nueva!",
    "Fixes and improvements": "Correcciones y mejoras",
    "It only takes a few seconds, then ShutterShuttle restarts.":
        "Solo tarda unos segundos y luego ShutterShuttle se reinicia.",
    "Update now": "Actualizar ahora",
    "Later": "Más tarde",
    "Downloading…": "Descargando…",
    "Downloading…  {pct}%": "Descargando…  {pct}%",
    "{got} of {total} MB": "{got} de {total} MB",
    "All set! Restarting on the new version…": "¡Listo! Reiniciando con la nueva versión…",
    "The update didn't work": "La actualización no funcionó",
    "Try again": "Reintentar",
    "Get it on GitHub": "Descargar de GitHub",
    # history
    "ShutterShuttle history": "Historial de ShutterShuttle",
    " History": " Historial",
    "Everything that came and went": "Todo lo que llegó y se fue",
    "Search names, notes and phones…": "Buscar nombres, notas y teléfonos…",
    "All": "Todo",
    "Received": "Recibido",
    "Sent": "Enviado",
    "Notes": "Notas",
    "All phones": "Todos los teléfonos",
    "Today": "Hoy",
    "Yesterday": "Ayer",
    "1 item": "1 elemento",
    "{n} items": "{n} elementos",
    "Time": "Hora",
    "What": "Qué",
    "Size": "Tamaño",
    "Phone": "Teléfono",
    "Nothing here yet. Photos, videos and notes you send or receive will show up here.":
        "Todavía no hay nada. Aquí aparecerán las fotos, videos y notas que envíes o recibas.",
    "Nothing matches that search.": "Nada coincide con esa búsqueda.",
    "Received: {received} ({size})  ·  Sent: {sent}  ·  Notes: {notes}":
        "Recibidos: {received} ({size})  ·  Enviados: {sent}  ·  Notas: {notes}",
    "Showing the newest {n}. Search to find older ones.": "Mostrando los {n} más recientes. Busca para ver más.",
    "Clear history": "Borrar historial",
    "Clear the whole history?\n\nYour photos aren't touched. Only this list is emptied.":
        "¿Borrar todo el historial?\n\nTus fotos no se tocan. Solo se vacía esta lista.",
    "That file isn't there any more": "Ese archivo ya no está ahí",
    "Note copied": "Nota copiada",
    "Double-click a file to find it, or a note to copy it.":
        "Haz doble clic en un archivo para encontrarlo, o en una nota para copiarla.",
    "this PC": "este PC",
}

_TABLES = {"es": ES}


# ---- phone page: static HTML (exact text in the page) ------------------------------------------------
_PHONE_HTML = {"es": [
    ("Connected to <b>{{PC_NAME}}</b> as", "Conectado a <b>{{PC_NAME}}</b> como"),
    ("📥 From your PC", "📥 Desde tu PC"),
    (">Save all<", ">Guardar todo<"),
    ("Tap a photo, then <b>tap and hold</b> it to <b>Save to Photos</b>.<br>Downloads go to the Files app.",
     "Toca una foto y luego <b>mantenla presionada</b> para <b>Guardar en Fotos</b>.<br>Las descargas van a la app "
     "Archivos."),
    ("<b>✨ One-tap Save to Photos</b>Switch to the secure page. It's a one-time setup.",
     "<b>✨ Guardar en Fotos con un toque</b>Cambia a la página segura. Solo se configura una vez."),
    (">Turn on<", ">Activar<"),
    ("Choose photos &amp; videos", "Elegir fotos y videos"),
    ("💬 Send text or a link to your PC", "💬 Envía texto o un enlace a tu PC"),
    ('placeholder="Paste a link, an address, a note…"', 'placeholder="Pega un enlace, una dirección, una nota…"'),
    (">Send to PC<", ">Enviar al PC<"),
    ("Add this page to your <b>Home Screen</b> so it's one tap away next time: tap <b>Share</b> → "
     "<b>Add to Home Screen</b>.",
     "Añade esta página a tu <b>pantalla de inicio</b> para tenerla a un toque: toca <b>Compartir</b> → "
     "<b>Agregar a inicio</b>."),
    ('aria-label="Dismiss"', 'aria-label="Cerrar"'),
    ("<b>Not near the PC?</b>Text this link to yourself or someone else. It opens without scanning, on the same "
     "Wi-Fi as the PC.",
     "<b>¿No estás cerca del PC?</b>Envía este enlace por mensaje a ti o a otra persona. Se abre sin escanear, en la "
     "misma red Wi-Fi que el PC."),
    ("⚡ <b>Big batch?</b> In the photo picker, tap <b>Options</b> and pick <b>Current</b>. Your iPhone skips "
     "converting each photo, so sending starts sooner.",
     "⚡ <b>¿Muchas fotos?</b> En el selector de fotos, toca <b>Opciones</b> y elige <b>Actual</b>. Tu iPhone no "
     "tendrá que convertir cada foto, así que el envío empieza antes."),
    (">💬 Text it<", ">💬 Enviar<"),
    (">📋 Copy link<", ">📋 Copiar enlace<"),
    ("Full quality, no email", "Calidad completa, sin correos"),
    ("Already sent? Skipped", "¿Ya enviada? Se omite"),
    ("Your PC can send to you too", "Tu PC también te puede enviar"),
    ("<span>0</span> sent", "<span>0</span> enviados"),
    ("<span>0</span> already there", "<span>0</span> ya estaban"),
    ("<span>0</span> failed", "<span>0</span> fallidos"),
    (">Retry failed<", ">Reintentar fallidos<"),
    ("Keep this page open and your screen on until it says <b>Done</b>.",
     "Mantén esta página abierta y la pantalla encendida hasta que diga <b>¡Listo!</b>."),
    ("It's safe to re-send everything; photos already on your PC are skipped.",
     "Puedes volver a enviar todo: las fotos que ya están en tu PC se omiten."),
    ("<h2>Switch to the secure page</h2>", "<h2>Cambiar a la página segura</h2>"),
    ("Next, your iPhone will say <b>“This Connection Is Not Private”</b>. That's expected: the lock was made by your "
     "own PC, not a", "Ahora tu iPhone dirá <b>“Esta conexión no es privada”</b>. Es normal: el candado lo creó tu "
                     "propio PC, no una"),
    ("big company, so Safari doesn't recognise it. Everything stays encrypted and on your Wi-Fi.",
     "gran empresa, así que Safari no lo reconoce. Todo sigue cifrado y dentro de tu Wi-Fi."),
    ("Tap <b>Show Details</b>", "Toca <b>Mostrar detalles</b>"),
    ("Tap <b>visit this website</b>", "Toca <b>visitar este sitio web</b>"),
    ("Tap <b>Visit Website</b> to confirm", "Toca <b>Visitar sitio web</b> para confirmar"),
    ("You only do this once. After that, this page opens securely by itself.",
     "Solo lo haces una vez. Después, esta página se abre en modo seguro por sí sola."),
    (">Continue<", ">Continuar<"),
    (">Not now<", ">Ahora no<"),
    (">⬇ Download<", ">⬇ Descargar<"),
    (">Close<", ">Cerrar<"),
]}

# ---- phone page: strings the script shows (T("...") in the page) -------------------------------------
_PHONE_JS = {"es": {
    "Android phone": "Teléfono Android",
    "Phone": "Teléfono",
    "Opening your photos…": "Abriendo tus fotos…",
    "Big selections can take iOS a moment to prepare.": "Con muchas fotos, iOS puede tardar un poco en prepararlas.",
    "Checking {n} files…": "Revisando {n} archivos…",
    "Seeing which ones your PC already has.": "Viendo cuáles ya tiene tu PC.",
    "Add more photos": "Añadir más fotos",
    "Send more photos": "Enviar más fotos",
    "Sending {done} / {count}": "Enviando {done} / {count}",
    "{sent} of {total}": "{sent} de {total}",
    " · under a minute left": " · falta menos de un minuto",
    " · about {n} min left": " · faltan unos {n} min",
    "Almost there!": "¡Casi!",
    "Done! Already all there 👌": "¡Listo! Ya estaba todo 👌",
    "Done! 🎉": "¡Listo! 🎉",
    "Some didn't make it. Tap Retry failed.": "Algunos no llegaron. Toca Reintentar fallidos.",
    "Your PC already had every one of these.": "Tu PC ya tenía todos estos.",
    "{size} landed safely on your PC": "{size} llegaron bien a tu PC",
    " · {n} were already there": " · {n} ya estaban",
    "waiting": "en espera",
    "retrying ({n})…": "reintentando ({n})…",
    "already on PC": "ya está en el PC",
    "failed ({status})": "falló ({status})",
    "connection lost": "se perdió la conexión",
    "timed out": "tiempo agotado",
    "{n} file": "{n} archivo",
    "{n} files": "{n} archivos",
    "{n} note": "{n} nota",
    "{n} notes": "{n} notas",
    "Show {n} more": "Mostrar {n} más",
    "📋 Copy": "📋 Copiar",
    "Copied ✓": "Copiado ✓",
    "🔗 Open": "🔗 Abrir",
    "This phone can't share these files": "Este teléfono no puede compartir estos archivos",
    "Save Video": "Guardar video",
    "Save Image": "Guardar imagen",
    "Save to Files": "Guardar en Archivos",
    "Tap Save, then choose “{what}”": "Toca Guardar y elige “{what}”",
    "Getting…": "Obteniendo…",
    "Getting… {pct}%": "Obteniendo… {pct}%",
    "Save": "Guardar",
    "Save to Photos": "Guardar en Fotos",
    "⬇ Download": "⬇ Descargar",
    "Tap and hold the photo → Save to Photos": "Mantén presionada la foto → Guardar en Fotos",
    "Download it, then in Files tap Share → Save Video": "Descárgalo y, en Archivos, toca Compartir → Guardar video",
    "Saved ✓": "Guardado ✓",
    "Save all": "Guardar todo",
    "Get next {n}": "Obtener los {n} siguientes",
    "All saved ✓": "Todo guardado ✓",
    "Try again": "Reintentar",
    "Getting {i}/{n}…": "Obteniendo {i}/{n}…",
    "Save {n} to Photos": "Guardar {n} en Fotos",
    "Saving {i}/{n}": "Guardando {i}/{n}",
    "Tap a photo → <b>Save to Photos</b>, or tap <b>Save all</b>.":
        "Toca una foto → <b>Guardar en Fotos</b>, o toca <b>Guardar todo</b>.",
    "🔒 Switch to the secure page": "🔒 Cambia a la página segura",
    " to save straight to Photos": " para guardar directo en Fotos",
    "🔒 Secure page · ": "🔒 Página segura · ",
    "use the basic page": "usar la página básica",
    "Sending…": "Enviando…",
    "Sent ✓ It's on your PC's clipboard": "Enviado ✓ Está en el portapapeles de tu PC",
    "Didn't send: {error}": "No se envió: {error}",
    "Send to PC": "Enviar al PC",
    "failed": "falló",
    "Name this phone (your PC shows it next to what you send):":
        "Ponle nombre a este teléfono (tu PC lo muestra junto a lo que envías):",
    "Open this on the same Wi-Fi as my PC to send photos with ShutterShuttle:":
        "Ábrelo en la misma red Wi-Fi que mi PC para enviar fotos con ShutterShuttle:",
    "💬 Text it": "💬 Enviar",
    "📋 Copy link": "📋 Copiar enlace",
}}
