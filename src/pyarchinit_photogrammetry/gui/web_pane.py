"""*Pubblica sul web* as a pane that stays open: the survey as a static web site (:mod:`..io.site`) in four steps,
each with its state - the contents (chunks, products, title, languages, the frame of the coordinates, the folder),
the build in the worker, the preview on a local server of this computer, the publication on Cloudflare Pages (and R2
for large data) through the user's own wrangler (:mod:`..io.site_publish`: the plan shown first, an explicit consent,
a second one for true coordinates). The site built last is kept with the project (``meta["web_site"]``, its address
once published in ``["published"]``), shown in the Area di lavoro and marked *da rifare* when a product it holds is
built again."""
from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QRadioButton, QSpinBox, QToolButton, QVBoxLayout, QWidget)

from ..io import site
from ..io import site_page
from ..io import site_publish
from ..io import site_rasters
from ..io import site_records
from .dialogs import message
from .flow_layout import FlowLayout
from .i18n import current, number, tr
from .icons import PALETTE, icon

log = logging.getLogger("pyarchinit_photogrammetry.gui")

STEPS = ("contents", "build", "preview", "publish")
STATE_ICONS = {"todo": "step_todo", "done": "step_done", "stale": "warning", "running": "step_running",
               "failed": "error", "unavailable": "step_todo"}
TEXTURES = (0, 512, 1024, 2048)  # the largest side of the texture of a tile of the model (0: vertex colours)
# the choices added in 2.1.0 as a site recorded before them was built: without records, names or masonry heights;
# the paradata and the attachments (with the records) later
OPTION_DEFAULTS = {"records": False, "people": False, "usm_heights": "none", "rasters": [], "paradata": False}


def same_choice(key: str, built, now) -> bool:
    """Whether a choice of step 1 is the one the site was built with: the rasters whatever their order (the boxes
    follow the chunks ticked)."""
    if key == "rasters":
        return set(built or []) == set(now or [])
    return built == now


def usm_height_names() -> dict[str, str]:
    """The heights of the masonry units a site may publish (:data:`..io.site_records.USM_HEIGHTS`)."""
    return {"none": tr("non pubblicare"), "relative": tr("relative"), "absolute": tr("assolute")}


def match_reasons() -> dict[str, str]:
    """Why a unit has no record (:func:`..io.site_records.match_unit`) in the words of the pane."""
    return {site_records.NO_NUMBER: tr("senza numero"), site_records.NO_SITE: tr("senza sito"),
            site_records.NO_ROW: tr("nessuna scheda con questo numero"),
            site_records.SEVERAL: tr("più schede possibili")}


def ignored_names() -> dict[str, str]:
    """What a looser step of the matching ignored (:attr:`..io.site_records.Found.ignored`)."""
    return {"type": tr("il tipo"), "area": tr("l'area")}


def data_modes() -> dict[str, str]:
    """Where the data of a published site go (:data:`..io.site_publish.DATA_MODES`)."""
    return {"auto": tr("Automatico: Pages, R2 se serve"), "pages": tr("Tutto su Pages"),
            "r2": tr("Dati su R2 (bucket)")}


def issue_texts() -> dict[str, str]:
    """The problems and warnings of a publication plan (:data:`..io.site_publish.ISSUES`) in the words of the pane."""
    return {
        "data_mode": tr("Dove vanno i dati: una tra {0}"),
        "not_site": tr("{0} non è un sito costruito dal programma: costruiscilo prima"),
        "project_name": tr("Il nome del progetto Pages: lettere minuscole, cifre e trattini, non agli estremi "
                           "(diventa <nome>.pages.dev)"),
        "pages_file_bytes": tr("{0} file superano i {1} MiB per file di Pages ({2}): manda i dati su R2 (un bucket) "
                               "o costruisci un sito più leggero"),
        "page_file_bytes": tr("{0} file fuori da data/ superano i {1} MiB per file di Pages ({2})"),
        "pages_files": tr("{0} file su Pages, più dei {1} del piano gratuito: manda i dati su R2 (un bucket)"),
        "page_files": tr("{0} file su Pages, più dei {1} del piano gratuito"),
        "no_bucket": tr("I dati devono andare su R2 (file oltre i limiti di Pages): scrivi il nome di un bucket"),
        "bucket_name": tr("Il nome del bucket: 3-63 lettere minuscole, cifre e trattini, non agli estremi"),
        "data_url": tr("L'indirizzo dei dati deve iniziare con https:// (il dominio collegato al bucket)"),
        "r2_put_bytes": tr("File più grandi dei {0} MB che wrangler manda su R2 in una volta ({1}): costruisci di "
                           "nuovo il sito con un'ortofoto più grossolana (risoluzione dell'ortofoto) o meno raster, "
                           "o mandali con rclone"),
        "r2_billed": tr("I dati superano i 10 GB-mese gratuiti di R2: il resto si paga"),
        "r2_dev": tr("I dati sono serviti dall'indirizzo r2.dev del bucket: limitato e pensato per le prove; per un "
                     "sito che dura collega un dominio al bucket e scrivi qui il suo indirizzo"),
        "r2_subscription": tr("R2 va attivato una volta sull'account (abbonamento R2 nella dashboard di Cloudflare)"),
        "cors_replaced": tr("La regola CORS del bucket {0} viene sostituita con quella di questo sito: usa un bucket "
                            "solo per questo sito"),
        "pages_video": tr("I video ({0}) restano su Cloudflare Pages, che manda un file solo intero: Safari (iPhone, "
                          "iPad, Mac) può non riprodurli nella pagina; con un bucket vanno su R2"),
        "bucket_left": tr("File di una pubblicazione precedente ancora pubblici nel bucket {0}: {1}. Questa "
                          "pubblicazione non li toglie: pubblicare con quel bucket, o prima rimuovere il sito dal web"),
        "true_coordinates": tr("Il sito contiene le coordinate VERE del rilievo: pubblicandolo chiunque saprà dove "
                               "si trova"),
        "build_problem": tr("Problema della costruzione: {0}"),
        "page_left": tr("{0}: file di una pagina iniziale costruita prima, che site.json non conosce; costruisci di "
                        "nuovo il sito"),
    }


def limit_texts(lim) -> str:
    """A limit of the free plans met or exceeded (:class:`..io.site_publish.Limit`) in the words of the pane."""
    v, n = lim.value, lim.limit
    text = {"pages_files": lambda: tr("file su Pages {0} di {1} (piano gratuito)", number(v), number(n)),
            "pages_file_bytes": lambda: tr("file più grande su Pages {0} MiB di {1}", number(v / 2**20, 1),
                                           number(n / 2**20)),
            "r2_put_bytes": lambda: tr("file più grande verso R2 {0} MB di {1}", number(v / 1e6, 1), number(n / 1e6)),
            "r2_storage": lambda: tr("spazio su R2 {0} GB di {1} GB-mese gratuiti", number(v / 1e9, 2),
                                     number(n / 1e9)),
            "r2_class_a": lambda: tr("scritture R2 di questa pubblicazione {0} di {1} gratuite al mese", number(v),
                                     number(n)),
            "r2_class_b": lambda: tr("letture R2 di una visita che apre tutto circa {0} di {1} gratuite al mese",
                                     number(v), number(n))}.get(lim.key)
    return text() if text else f"{lim.key} {v} / {n}"


def attachment_reasons() -> dict[str, str]:
    """Why an attachment was left out (:mod:`..io.site_media`) in the words of the pane."""
    return {"active content": tr("contenuto attivo"), "image not readable": tr("immagine non leggibile"),
            "missing": tr("file non trovato"), "remote": tr("file remoto, non scaricato"),
            "over 315 MB": tr("oltre 315 MB"), "file not readable": tr("file non leggibile")}


def date_text(value: str) -> str:
    """A date of the report (``YYYY-MM-DD``) as the window writes it: dd/mm/yyyy in Italian."""
    try:
        day = datetime.strptime(str(value), "%Y-%m-%d")
    except ValueError:
        return str(value)
    return day.strftime("%d/%m/%Y") if current() == "it" else day.strftime("%Y-%m-%d")


def _amount(n: int, one: str, many: str) -> str:
    return one if n == 1 else many.format(number(n))


def paradata_texts(plan) -> list[str]:
    """What the plan says of the paradata, the attachments and the sites held back (:attr:`..io.site_publish.Plan
    .paradata` and the fields after it), one plain sentence each: for the plan of the pane and the consent. Every
    entry of the report has its line; one without caption is named by its number and chunk."""
    out = []
    att = getattr(plan, "attachments", None) or {}
    n = getattr(plan, "paradata", 0)
    if n or any(att.get(k) for k in site_publish.ATTACHMENT_TYPES):
        total = sum(att.get(k, 0) for k in site_publish.ATTACHMENT_TYPES)
        pdfs = _amount(att.get("pdf", 0), tr("1 PDF"), tr("{0} PDF"))
        if att.get("video"):
            pdfs += ", " + _amount(att["video"], tr("1 video"), tr("{0} video"))
        line = tr("{0} e {1} ({2}, {3}, {4}) diventano pubblici.",
                  _amount(n, tr("1 scheda di paradati"), tr("{0} schede di paradati")),
                  _amount(total, tr("1 allegato"), tr("{0} allegati")),
                  _amount(att.get("image", 0), tr("1 immagine"), tr("{0} immagini")), pdfs,
                  _amount(att.get("file", 0), tr("1 altro file"), tr("{0} altri file")))
        if getattr(plan, "per_chunk", False):
            line += " " + tr("Contati in ogni chunk che li pubblica.")
        out.append(line)
    reasons = attachment_reasons()
    kinds = {"image": tr("immagine"), "pdf": "PDF", "video": tr("video"), "file": tr("file"), "active": tr("contenuto attivo")}
    per_chunk = getattr(plan, "per_chunk", False)

    def uncleaned(u: dict) -> str:
        if not u.get("caption"):
            return tr("{0} senza didascalia (allegato {1} del chunk {2}): metadati non rimossi", u["type"],
                      u.get("n") or "?", u.get("chunk") or "?")
        line = tr("{0} «{1}»: metadati non rimossi", u["type"], u["caption"])
        return line + (" " + tr("(chunk {0})", u.get("chunk") or "?") if per_chunk else "")

    def left_out(u: dict, kind: str) -> str:
        reason = reasons.get(u["reason"], u["reason"])
        if not u.get("caption"):
            return tr("{0} senza didascalia (allegato {1} del chunk {2}): escluso ({3})", kind, u.get("n") or "?",
                      u.get("chunk") or "?", reason)
        line = tr("{0} «{1}»: escluso ({2})", kind, u["caption"], reason)
        return line + (" " + tr("(chunk {0})", u.get("chunk") or "?") if per_chunk else "")

    out += [uncleaned(u) for u in getattr(plan, "uncleaned", [])]
    out += [left_out(u, u["type"]) for u in getattr(plan, "refused", [])]
    out += [left_out(u, kinds.get(u["type"], u["type"])) for u in getattr(plan, "excluded", [])]
    left = {"not connected to a published unit": tr("non collegate a un'unità pubblicata"),
            "held back by an embargo": tr("trattenute da un embargo")}
    for item in getattr(plan, "paradata_left_out", []):
        out.append(tr("{0} schede di paradati escluse ({1}).", number(item["count"]),
                      left.get(item["reason"], item["reason"])))
    why = {"store not found": tr("archivio dei paradati non trovato"),
           "store not readable": tr("archivio dei paradati non leggibile"),
           "embargo date not readable": tr("data dell'embargo non leggibile")}
    for h in getattr(plan, "held_sites", []):
        if h["reason"] == "embargo" and h.get("until"):
            out.append(tr("Sito «{0}»: paradati trattenuti da un embargo fino al {1}.", h["site"],
                          tr(" o ").join(date_text(d) for d in h["until"])))
        else:
            out.append(tr("Sito «{0}»: paradati trattenuti ({1}).", h["site"],
                          why.get(h["reason"], tr("embargo") if h["reason"] == "embargo" else h["reason"])))
    if getattr(plan, "held", []):
        out.append(tr("I codici dei paradati restano nei rapporti delle schede US."))
    if getattr(plan, "from_copies", 0):
        out.append(_amount(plan.from_copies, tr("1 immagine pubblicata dalla copia ridotta di PyArchInit."),
                           tr("{0} immagini pubblicate dalla copia ridotta di PyArchInit.")))
    licence = getattr(plan, "licence", None)
    if licence:
        out.append(tr("Licenza scritta sulla pagina: {0}.", licence["spdx"] +
                      (f" ({licence['url']})" if licence.get("url") else "")))
    problem = getattr(plan, "licence_problem", "")
    if problem:
        out.append(tr("Nessuna licenza scritta sulla pagina: i siti hanno licenze diverse.")
                   if problem == "several licences" else tr("Nessuna licenza scritta sulla pagina: {0}.", problem))
    return out


def page_texts(plan) -> list[str]:
    """What the plan says of the page that presents the site (:attr:`..io.site_publish.Plan.page` and the fields after
    it), one plain sentence each: for the plan of the pane and the consent. Empty without one."""
    if not getattr(plan, "page", False):
        return []
    out = [tr("I testi della pagina iniziale vanno online così come sono scritti, compresi i nomi e i luoghi scritti "
              "dentro.")]
    if plan.page_people:
        out.append(tr("Persone sulla pagina iniziale: {0}.", ", ".join(plan.page_people)))
    if plan.page_photos:
        out.append(_amount(plan.page_photos, tr("1 fotografia di persone sulla pagina iniziale."),
                           tr("{0} fotografie di persone sulla pagina iniziale.")))
    if plan.page_contacts:
        out.append(tr("Diventano pubblici i contatti scritti sulla pagina iniziale."))
    if plan.page_dates:
        out.append(_amount(plan.page_dates, tr("Diventa pubblica la data di 1 rilievo, sulla pagina iniziale."),
                           tr("Diventano pubbliche le date di {0} rilievi, sulla pagina iniziale.")))
    return out


def build_problem_texts(plan) -> list[str]:
    """The problems of the sources met by the build (warnings: local, never published), in the words of the pane."""
    return [tr("Problema della costruzione: {0}", x) for x in getattr(plan, "build_problems", [])]


def built_report(folder) -> dict:
    """The hidden report of the build of the site in ``folder`` (:data:`..io.site.REPORT`, never published); ``{}``
    without one or when it cannot be read."""
    import json

    try:
        data = json.loads((Path(folder) / site.REPORT).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def built_paradata_texts(report: dict) -> tuple[int, list[str]]:
    """The bytes of the attachments and what was held back or left out, from the hidden report of a build
    (:data:`..io.site.REPORT`), in the words of the pane: for the line of the build after its size."""
    att = report.get("attachments") if isinstance(report.get("attachments"), dict) else {}
    size = att.get("bytes") if isinstance(att.get("bytes"), int) and not isinstance(att.get("bytes"), bool) else 0
    held = report.get("held") if isinstance(report.get("held"), dict) else {}

    def texts(key):
        value = held.get(key)
        return [str(x) for x in value if isinstance(x, str) and x] if isinstance(value, list) else []

    out = []
    until = texts("until")
    if until:
        out.append(tr("Paradati trattenuti da un embargo fino al {0}", tr(" o ").join(date_text(d) for d in until)))
    out += [tr("Paradati trattenuti: archivio dei paradati del sito non trovato ({0})", s)
            for s in texts("not_placed")]
    out += [tr("Paradati trattenuti: archivio dei paradati del sito non leggibile ({0})", s)
            for s in texts("unreadable")]
    out += [tr("Paradati trattenuti: data dell'embargo non leggibile ({0})", s) for s in texts("date_not_readable")]
    refused = att.get("refused") if isinstance(att.get("refused"), list) else []
    if refused:
        out.append(tr("{0} allegati esclusi (immagini non leggibili o contenuto attivo)", number(len(refused))))
    return max(size, 0), out


def plan_text(plan) -> str:
    """The plan of a publication (:func:`..io.site_publish.plan`) as the pane shows it before the consent (rich
    text): where the files go, the limits, what becomes public, the warnings and the problems."""
    import html

    esc = html.escape
    rows = [tr("Pagina su Cloudflare Pages, progetto <b>{0}</b>: {1} file, {2}.", esc(plan.project),
               number(len(plan.pages_files)), size_text(plan.pages_bytes))]
    if plan.data == "r2":
        rows.append(tr("Dati nel bucket R2 <b>{0}</b>: {1} file, {2}; da inviare {3} ({4}), invariati {5}, da "
                       "cancellare {6}.", esc(plan.bucket or "?"), number(len(plan.r2_files)),
                       size_text(plan.r2_bytes), number(len(plan.upload)), size_text(plan.upload_bytes),
                       number(len(plan.unchanged)), number(len(plan.remove))))
        rows.append(tr("Indirizzo dei dati: {0}", esc(plan.data_url) if plan.data_url else
                       tr("l'indirizzo r2.dev del bucket, attivato alla pubblicazione")))
    limits = []
    for lim in plan.limits:
        word = tr("entro") if lim.ok else f"<span style='color:{PALETTE['red']}'>{tr('oltre')}</span>"
        limits.append(f"{word}: {esc(limit_texts(lim))}")
    rows.append(tr("Limiti gratuiti (letti il {0}):", site_publish.CHECKED) + "<br>&nbsp;&nbsp;" +
                "<br>&nbsp;&nbsp;".join(limits))
    public = tr("Diventa pubblico: tutti i file del sito, per chiunque abbia l'indirizzo.")
    if plan.frame == "crs":
        public += f" <span style='color:{PALETTE['red']}'><b>{tr('Con le coordinate VERE del rilievo.')}</b></span>"
    else:
        public += " " + tr("Coordinate nel sistema locale: il luogo del rilievo non è scritto.")
    if getattr(plan, "records", 0):
        public += " " + tr("Anche le schede di {0} unità stratigrafiche.", number(plan.records))
    if getattr(plan, "people", False):
        public += " " + tr("Anche i nomi delle persone (chi ha schedato, diretto, disegnato).")
    rows.append(public)
    rows += [esc(line, quote=False) for line in page_texts(plan) + paradata_texts(plan)]  # text, not attributes
    texts = issue_texts()
    for kind, code, values in plan.codes:
        line = esc(texts[code].format(*values)) if code in texts else esc(code)
        if kind == "problem":
            rows.append(f"<span style='color:{PALETTE['red']}'>{tr('Non si può pubblicare:')} {line}</span>")
        elif code != "true_coordinates":
            rows.append(f"<span style='color:{PALETTE['amber']}'>{line}</span>")
    return "<br>".join(rows)


def state_names() -> dict[str, str]:
    """The states of a step as the pane writes them beside its title."""
    return {"todo": tr("da fare"), "done": tr("fatto"), "stale": tr("da rifare"), "running": tr("in corso"),
            "failed": tr("non riuscito"), "unavailable": tr("non ancora disponibile")}


def product_names() -> dict[str, str]:
    """The products of a site (:data:`..io.site.PRODUCTS`) as the pane names them."""
    return {"orthomosaic": tr("Ortofoto"), "dem": tr("DEM e rilievo ombreggiato"), "units": tr("Unità stratigrafiche"),
            "drawings": tr("Disegni"), "model": tr("Modello 3D"), "cloud": tr("Nuvola di punti"),
            "sections": tr("Sezioni e prospetti"), "proxies": tr("Volumi delle US"),
            "looks": tr("Ricostruzione")}


def size_text(size: int) -> str:
    return f"{number(size / 1e6, 1)} MB"


def when_text(when: str | None) -> str:
    try:
        return datetime.fromisoformat(str(when)).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return str(when or "?")


def default_folder(document) -> Path | None:
    """Where a new site goes: ``<project>_sito_web`` beside the project file; None for a project never saved."""
    if document is None or document.path is None:
        return None
    path = Path(document.path)
    return path.parent / f"{path.stem}_sito_web"


def page_text(document) -> str:
    """What the page that presents the site has, for the line beside its button."""
    page = site_page.normalise((document.meta or {}).get(site_page.KEY) if document is not None else None)
    if not page["enabled"]:
        return tr("Spenta: il sito si apre sulla mappa.")
    n = len(site_page.names_public(page)["people"])
    people = tr("nessuna persona") if not n else _amount(n, tr("1 persona"), tr("{0} persone"))
    return tr("Accesa: il sito si apre su questa pagina; {0}, {1}.", people,
              tr("con un'immagine grande") if page["hero"] else tr("senza immagine grande"))


def folder_problem(folder, page_languages=None) -> str:
    """Why ``folder`` cannot take a site, in the words of the pane; empty when it can. ``page_languages``: the
    languages of the page that presents it, None without one."""
    if not str(folder or "").strip():
        return tr("Scegli la cartella del sito.")
    kind = site.folder_kind(folder)
    if kind == "file":
        return tr("È un file, non una cartella: scegli una cartella.")
    left = site.build_leftovers(folder) if kind == "other" else []
    if left:
        names, more = ", ".join(left[:site.LEFTOVERS]), len(left) - site.LEFTOVERS
        if more > 0:
            names += " " + _amount(more, tr("e un altro"), tr("e altri {0}"))
        return tr("In questa cartella una costruzione del sito è stata interrotta, e ci sono file che il programma non "
                  "ha scritto: {0}. Spostali in un'altra cartella e costruisci di nuovo il sito.", names)
    if kind == "other":
        return tr("La cartella contiene altri file e non è un sito costruito dal programma: non viene toccata, "
                  "scegline un'altra (nuova, vuota o un sito costruito prima).")
    clash = site.page_clash(folder, page_languages) if kind == "site" and page_languages is not None else []
    if clash:
        return tr("La cartella contiene {0}, non scritti dal programma, dove va la pagina iniziale del sito: spostali "
                  "o scegli un'altra cartella.", ", ".join(clash))
    return ""


def folder_note(folder) -> str:
    """What a build does to ``folder``."""
    kind = site.folder_kind(folder)
    return {"new": tr("Cartella nuova: sarà creata."), "empty": tr("Cartella vuota."),
            "site": tr("Contiene un sito costruito prima: sarà riscritto (i file aggiunti per l'hosting, come CNAME, "
                       "restano).")}.get(kind, folder_problem(folder))


def removal_items(removal) -> list[str]:
    """What removing the site from Cloudflare does (:func:`site_publish.removal_plan`), in plain words, one item
    each (HTML escaped)."""
    from html import escape as esc

    out = []
    if removal.project and not removal.project_done:
        out.append(tr("il progetto Cloudflare Pages <b>{0}</b> viene cancellato, con tutte le sue versioni "
                      "pubblicate: l'indirizzo del sito smette di funzionare", esc(removal.project)))
    elif removal.project:
        out.append(tr("il progetto Pages {0} è già stato cancellato", esc(removal.project)))
    if removal.bucket and removal.bucket_missing:
        out.append(tr("il bucket R2 {0} non è stato trovato nell'account Cloudflare da una rimozione precedente: di "
                      "suo non resta nulla da cancellare", esc(removal.bucket)))
    elif removal.bucket:
        out.append(tr("dal bucket R2 <b>{0}</b> si cancellano i {1} file che il programma ha inviato; gli altri "
                      "file del bucket non si toccano", esc(removal.bucket), number(len(removal.objects))))
        out.append({
            "disable": tr("l'indirizzo pubblico r2.dev del bucket, acceso dal programma, viene spento"),
            "unknown": tr("l'indirizzo pubblico r2.dev del bucket resta com'è: la pubblicazione è stata fatta da una "
                          "versione precedente alla 1.10.2, che non annotava se l'aveva acceso il programma; "
                          "spegnilo dalla dashboard (R2 > bucket > Settings) se vuoi"),
            "not_ours": tr("l'indirizzo pubblico r2.dev del bucket resta com'è (non l'ha acceso il programma)"),
            "custom": tr("l'indirizzo dei dati {0} (il tuo dominio) resta com'è", esc(removal.data_address or "")),
            "done": tr("l'indirizzo pubblico r2.dev del bucket è già spento"),
            "none": tr("il bucket non ha un indirizzo pubblico da spegnere"),
        }[removal.dev_url])
        if removal.bucket_rule == "done":
            out.append(tr("il bucket {0} è già stato cancellato", esc(removal.bucket)))
    out.append(tr("la cartella del sito su questo computer resta: {0}", esc(str(removal.folder))))
    return out


def bucket_reason(removal) -> str:
    """Why the bucket can or cannot be deleted, in plain words."""
    if removal.bucket_missing:  # said among what is removed
        return ""
    return {"allowed": tr("Il bucket l'ha creato il programma: si cancella dopo i suoi file (non riesce se contiene "
                          "file che il programma non ha inviato)."),
            "not_created": tr("Il bucket non l'ha creato il programma: resta."),
            "unknown": tr("La pubblicazione è stata fatta da una versione precedente alla 1.10.2, che non annotava "
                          "se il bucket l'aveva creato il programma: resta."),
            "done": tr("Il bucket è già stato cancellato."),
            "none": ""}.get(removal.bucket_rule, "")


class UnpublishDialog(QDialog):
    """The confirmation of the removal from Cloudflare: what is removed, that it cannot be undone, the tick *Elimina
    anche il bucket* (only when the program created it) and the name of the project to type before the button
    is enabled. Not native (as every message of the program)."""

    def __init__(self, removal, parent=None):
        super().__init__(parent)
        self.removal = removal
        self.setWindowTitle(tr("Rimuovi dal web"))
        lay = QVBoxLayout(self)
        head = QLabel("<p>" + tr("Si cancella da Cloudflare:") + "</p><ul>" +
                      "".join(f"<li>{x}</li>" for x in removal_items(removal)) + "</ul>" +
                      f"<p style='color:{PALETTE['red']}'><b>" + tr("Non si può annullare.") + "</b></p>")
        head.setWordWrap(True)
        head.setTextFormat(Qt.TextFormat.RichText)
        head.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.text = head
        lay.addWidget(head)
        self.c_bucket = QCheckBox(tr("Elimina anche il bucket"))
        self.c_bucket.setEnabled(removal.bucket_allowed)
        self.c_bucket.setVisible(bool(removal.bucket) and removal.bucket_rule != "done")
        reason = bucket_reason(removal)
        self.c_bucket.setToolTip(reason)
        lay.addWidget(self.c_bucket)
        if removal.bucket and reason:
            note = QLabel(reason)
            note.setWordWrap(True)
            lay.addWidget(note)
        self.name = QLineEdit()
        self.name.setPlaceholderText(removal.confirm_name)
        ask = QLabel(tr("Per confermare scrivi il nome del progetto: <b>{0}</b>", removal.confirm_name))
        ask.setTextFormat(Qt.TextFormat.RichText)
        lay.addWidget(ask)
        lay.addWidget(self.name)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.b_remove = self.buttons.addButton(tr("Rimuovi dal web"), QDialogButtonBox.ButtonRole.AcceptRole)
        self.b_remove.setIcon(icon("remove"))
        self.b_remove.setEnabled(False)
        self.b_remove.setAutoDefault(False)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.name.textChanged.connect(self._typed)
        lay.addWidget(self.buttons)
        self.resize(560, self.sizeHint().height())

    def _typed(self, text: str) -> None:
        self.b_remove.setEnabled(bool(self.removal.confirm_name) and text.strip() == self.removal.confirm_name)

    def accept(self) -> None:
        if self.b_remove.isEnabled():
            super().accept()

    def delete_bucket(self) -> bool:
        return self.c_bucket.isEnabled() and self.c_bucket.isChecked()


def not_found_text(result) -> str:
    """What to tell the user when wrangler did not find the Pages project or the bucket in the Cloudflare account it
    is logged in to (:attr:`site_publish.Removed.not_found`): they count as removed, but wrangler looks in one
    account only, and a site that still answers is in another one. Empty when everything was found."""
    parts = []
    if "project" in result.not_found:
        parts.append(tr("Il progetto Pages {0} non è stato trovato nell'account Cloudflare a cui wrangler è "
                        "collegato: è contato come rimosso. Se il sito risponde ancora a {1}, è in un altro account: "
                        "cancellalo dalla dashboard di quell'account (Workers & Pages).", result.project,
                        result.address or tr("il suo indirizzo pages.dev")))
    if "bucket" in result.not_found:
        parts.append(tr("Il bucket R2 {0} non è stato trovato nell'account Cloudflare a cui wrangler è collegato: è "
                        "contato come rimosso, con i suoi file. Se i dati rispondono ancora a {1}, il bucket è in un "
                        "altro account: svuotalo o cancellalo dalla dashboard di quell'account (R2).", result.bucket,
                        result.data_address or tr("il loro indirizzo")))
    return "\n\n".join(parts)


def ask_removal(parent, removal) -> bool | None:
    """The confirmation of :class:`UnpublishDialog`: None when declined, else whether the bucket goes too."""
    dialog = UnpublishDialog(removal, parent)
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.delete_bucket()
    finally:
        dialog.deleteLater()


class WebPane(QWidget):
    """The four steps of a web site of the project, each with its title, its state (*da fare*, *fatto*, *da rifare*,
    *in corso*, *non riuscito*), its commands and a line that says what it has. The work is done by
    :class:`WebPublishing`, which listens to the signals."""

    build_requested = Signal()
    preview_requested = Signal()
    stop_requested = Signal()
    open_requested = Signal()  # the preview in the browser
    folder_requested = Signal()  # the folder of the site in the file manager
    check_requested = Signal()  # wrangler, the login and the plan of the publication
    publish_requested = Signal()
    cancel_requested = Signal()  # the publication (or the login) running
    login_requested = Signal()  # wrangler login run by the program (since 1.10.1)
    unpublish_requested = Signal()  # the site published removed from Cloudflare (since 1.10.2)
    page_requested = Signal()  # the window of the page that presents the site
    address_typed = Signal(str)  # the address of the site typed by the user (wrangler did not say it)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.document = None
        self._busy = False
        self.step_states: dict[str, str] = {k: "todo" for k in STEPS}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(4)
        intro = QLabel(tr("Il rilievo come sito web statico: ortofoto, DEM, unità, disegni e modello 3D in una cartella "
                          "che qualsiasi hosting pubblica. I passi in ordine; ognuno dice cosa gli manca."))
        intro.setWordWrap(True)
        lay.addWidget(intro)
        self.titles: dict[str, tuple[QLabel, QLabel, str]] = {}  # key: (icon label, title label, title)
        self.states: dict[str, QLabel] = {}

        def step(row: int, key: str, title: str, body: QWidget) -> None:
            head = QHBoxLayout()
            mark = QLabel()
            mark.setFixedWidth(18)
            t = QLabel()
            t.setWordWrap(True)
            head.addWidget(mark)
            head.addWidget(t, 1)
            lay.addLayout(head)
            lay.addWidget(body)
            s = QLabel("")
            s.setWordWrap(True)
            s.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            s.setContentsMargins(0, 0, 0, 8)
            lay.addWidget(s)
            self.titles[key] = (mark, t, f"{row + 1}. {title}")
            self.states[key] = s

        # 1. the contents
        body = QWidget()
        form = QVBoxLayout(body)
        form.setContentsMargins(0, 0, 0, 0)
        form.addWidget(QLabel(tr("Chunk:")))
        self.chunks = QListWidget()
        self.chunks.setMaximumHeight(110)
        self.chunks.itemChanged.connect(lambda _item: self._chunks_changed())
        form.addWidget(self.chunks)
        form.addWidget(QLabel(tr("Prodotti:")))
        products = QWidget()
        bar = FlowLayout(products)
        self.products: dict[str, QCheckBox] = {}
        for key, name in product_names().items():
            c = QCheckBox(name)
            c.setChecked(True)
            c.toggled.connect(lambda _on: self._records_changed())  # the units a site matches follow the products
            self.products[key] = c
            bar.addWidget(c)
        form.addWidget(products)
        self.rasters_label = QLabel(tr("Altri raster:"))
        self.rasters_label.setToolTip(tr("Prodotti del rilievo, versioni del DEM e raster dei plugin (analisi del "
                                         "terreno, indici, griglie geofisiche...) come livelli della pianta, con "
                                         "i loro colori e la legenda; spenti all'apertura della pagina."))
        form.addWidget(self.rasters_label)
        self.rasters_box = QWidget()
        self.rasters_bar = FlowLayout(self.rasters_box)
        self.raster_checks: dict[str, QCheckBox] = {}
        form.addWidget(self.rasters_box)
        self.rasters_label.setVisible(False)
        self.rasters_box.setVisible(False)
        self.pa = None  # the PyArchInit bridge of the window (set_pa)
        self._report_cache: tuple = (None, {})  # the hidden report of the site built last, by file and time
        self.records = QCheckBox(tr("Schede US da PyArchInit"))
        self.records_tip = tr("Le schede US del database di PyArchInit collegato, accanto alle unità, ai "
                              "contorni e ai volumi che hanno lo stesso sito, area e numero. Sono quelle del "
                              "momento in cui si costruisce il sito: cambiate in PyArchInit, costruisci di "
                              "nuovo.")
        self.records.setToolTip(self.records_tip)
        self.records.setEnabled(False)  # until the window says the bridge is connected (set_pa)
        self.records.toggled.connect(self._records_toggled)
        form.addWidget(self.records)
        self.records_note = QLabel("")
        self.records_note.setWordWrap(True)
        self.records_note.setContentsMargins(20, 0, 0, 0)
        self.records_note.setVisible(False)
        form.addWidget(self.records_note)
        self.paradata = QCheckBox(tr("Paradati e allegati"))
        self.paradata_tip = tr("Con le schede US: i paradati collegati alle unità pubblicate (documenti, proprietà, "
                               "estrattori, combinatori), tutti gli allegati delle schede e dei paradati (immagini, "
                               "PDF, altri file) e la licenza del sito. Un embargo in vigore trattiene i paradati e "
                               "i loro allegati. Dalle immagini e dai PDF vengono tolti i metadati; gli altri file "
                               "restano come sono e la pubblicazione li elenca.")
        self.paradata.setToolTip(self.paradata_tip)
        self.paradata.setEnabled(False)  # with the records only (_paradata_follows)
        self.paradata.toggled.connect(lambda _on: self.update_states())
        indent = QWidget()
        prow = QHBoxLayout(indent)
        prow.setContentsMargins(20, 0, 0, 0)
        prow.addWidget(self.paradata)
        prow.addStretch(1)
        form.addWidget(indent)
        self.w_usm = QWidget()
        urow = QHBoxLayout(self.w_usm)
        urow.setContentsMargins(20, 0, 0, 0)
        urow.addWidget(QLabel(tr("Quote delle USM:")))
        self.usm_heights = QComboBox()
        for key, name in usm_height_names().items():
            self.usm_heights.addItem(name, key)
        self.usm_heights.setToolTip(tr("Le quote minima e massima delle unità murarie (quota_min_usm, "
                                       "quota_max_usm) nelle schede: non pubblicate, oppure relative o assolute "
                                       "come le hai scritte. Con le coordinate vere sono scritte come sono."))
        self.usm_heights.currentIndexChanged.connect(lambda _i: self.update_states())
        urow.addWidget(self.usm_heights)
        urow.addStretch(1)
        form.addWidget(self.w_usm)
        self.people = QCheckBox(tr("Nomi delle persone"))
        self.people.setToolTip(tr("I nomi di chi ha schedato, diretto e di chi è responsabile (schedatore, "
                                  "direttore_us, responsabile_us) e di chi ha disegnato (disegnatore). Spenta, il "
                                  "sito non scrive questi campi dei nomi delle persone; i nomi scritti nei testi "
                                  "liberi non vengono cercati."))
        self.people.toggled.connect(lambda _on: self.update_states())
        form.addWidget(self.people)
        fields = QFormLayout()
        self.title = QLineEdit()
        self.title.setToolTip(tr("Il titolo della pagina (vuoto: il sito del progetto, o il nome del file)"))
        fields.addRow(tr("Titolo"), self.title)
        self.description = QLineEdit()
        self.description.setToolTip(tr("Una riga sotto il titolo"))
        fields.addRow(tr("Descrizione"), self.description)
        langs = QWidget()
        lbar = QHBoxLayout(langs)
        lbar.setContentsMargins(0, 0, 0, 0)
        self.languages = {"it": QCheckBox(tr("Italiano")), "en": QCheckBox(tr("Inglese"))}
        for c in self.languages.values():
            c.setChecked(True)
            c.toggled.connect(lambda _on: self.update_states())
            lbar.addWidget(c)
        lbar.addStretch(1)
        langs.setToolTip(tr("Le lingue della pagina: l'italiano, quando c'è, si vede per primo"))
        fields.addRow(tr("Lingue"), langs)
        form.addLayout(fields)
        prow = QHBoxLayout()
        self.b_page = QPushButton(icon("web"), tr("Pagina iniziale..."))
        self.b_page.setToolTip(tr("Una pagina che presenta il progetto prima della mappa: testi, immagini, persone, "
                                  "loghi e contatti"))
        self.b_page.clicked.connect(self.page_requested)
        prow.addWidget(self.b_page)
        self.page_line = QLabel("")
        self.page_line.setWordWrap(True)
        prow.addWidget(self.page_line, 1)
        form.addLayout(prow)
        form.addWidget(QLabel(tr("Coordinate:")))
        self.frame_local = QRadioButton(tr("Sistema locale (consigliato)"))
        self.frame_local.setToolTip(tr("Le coordinate spostate al centro del rilievo, senza sistema di riferimento: "
                                       "nulla nella cartella dice dove si trova il sito"))
        self.frame_crs = QRadioButton(tr("Coordinate vere"))
        self.frame_crs.setToolTip(tr("Le coordinate e il sistema di riferimento dei chunk"))
        self.frames = QButtonGroup(self)
        self.frames.addButton(self.frame_local)
        self.frames.addButton(self.frame_crs)
        self.frame_local.setChecked(True)
        self.frame_crs.toggled.connect(lambda _on: self.update_states())
        form.addWidget(self.frame_local)
        form.addWidget(self.frame_crs)
        self.crs_warning = QLabel(tr("Con le coordinate vere le pagine del sito scrivono la posizione reale del "
                                     "sito: chi apre il sito sa dove si trova. Sceglile solo se vuoi pubblicarla."))
        self.crs_warning.setWordWrap(True)
        self.crs_warning.setStyleSheet(f"color: {PALETTE['red']};")
        self.crs_warning.setVisible(False)
        form.addWidget(self.crs_warning)
        self.b_advanced = QToolButton()
        self.b_advanced.setText(tr("Avanzate"))
        self.b_advanced.setCheckable(True)
        self.b_advanced.setArrowType(Qt.ArrowType.RightArrow)
        self.b_advanced.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        form.addWidget(self.b_advanced)
        self.w_advanced = QWidget()
        adv = QFormLayout(self.w_advanced)
        adv.setContentsMargins(0, 0, 0, 0)
        self.quality = QSpinBox()
        self.quality.setRange(1, 100)
        self.quality.setValue(85)
        self.quality.setToolTip(tr("Qualità del WebP dell'ortofoto: più alta, più fedele e più pesante"))
        adv.addRow(tr("Qualità dell'ortofoto"), self.quality)
        self.ortho_resolution = QDoubleSpinBox()
        self.ortho_resolution.setRange(0.0, 100.0)
        self.ortho_resolution.setDecimals(1)
        self.ortho_resolution.setSuffix(" cm")
        self.ortho_resolution.setSpecialValueText(tr("come è"))
        self.ortho_resolution.setToolTip(tr("Un'ortofoto più grossolana per il sito (pixel della sua media): un "
                                            "rilievo grande sta nei 315 MB che wrangler manda su R2 in una volta"))
        adv.addRow(tr("Risoluzione dell'ortofoto"), self.ortho_resolution)
        self.texture = QComboBox()
        for side in TEXTURES:
            self.texture.addItem(tr("Solo i colori dei vertici") if side == 0 else f"{side} px", side)
        self.texture.setCurrentIndex(TEXTURES.index(site.MODEL_TEXTURE))
        self.texture.setToolTip(tr("Il lato più lungo della texture di un riquadro del modello 3D"))
        adv.addRow(tr("Texture del modello"), self.texture)
        self.budget = QSpinBox()
        self.budget.setRange(0, 100_000)
        self.budget.setSingleStep(50)
        self.budget.setSuffix(" MB")
        self.budget.setSpecialValueText(tr("Nessun limite"))
        self.budget.setValue(int(site.BUDGET_MB))
        self.budget.setToolTip(tr("La dimensione del sito intero: il modello e la nuvola vengono sfoltiti per "
                                  "restarci, e il sito dice che cosa ha ridotto"))
        adv.addRow(tr("Dimensione massima"), self.budget)
        self.cloud_points = QSpinBox()
        self.cloud_points.setRange(10_000, 20_000_000)
        self.cloud_points.setSingleStep(500_000)
        self.cloud_points.setValue(site.CLOUD_POINTS)
        self.cloud_points.setToolTip(tr("I punti della nuvola al massimo"))
        adv.addRow(tr("Punti della nuvola"), self.cloud_points)
        self.timeline = QCheckBox(tr("Una data alla volta"))
        self.timeline.setToolTip(tr("I chunk come rilievi di date diverse (la data del chunk o delle sue foto): la "
                                    "pagina ne mostra una alla volta, con un selettore delle date"))
        adv.addRow(tr("Date"), self.timeline)
        self.w_advanced.setVisible(False)
        self.b_advanced.toggled.connect(self._advanced)
        form.addWidget(self.w_advanced)
        form.addWidget(QLabel(tr("Cartella del sito:")))
        frow = QHBoxLayout()
        self.folder = QLineEdit()
        self.folder.setToolTip(tr("Nuova, vuota o un sito costruito prima: una cartella con altri file non viene "
                                  "mai toccata"))
        self.folder.textChanged.connect(lambda _t: self.update_states())
        self.b_folder = QPushButton(icon("folder"), tr("Scegli..."))
        self.b_folder.clicked.connect(self._choose_folder)
        frow.addWidget(self.folder, 1)
        frow.addWidget(self.b_folder)
        form.addLayout(frow)
        step(0, "contents", tr("Scegli i contenuti"), body)

        # 2. the build
        body = QWidget()
        bar = FlowLayout(body)
        self.b_build = QPushButton(icon("run"), tr("Costruisci il sito"))
        self.b_build.setToolTip(tr("Scrive la cartella del sito: la pagina, site.json e i dati (in un'elaborazione "
                                   "che si può annullare)"))
        self.b_build.clicked.connect(self.build_requested)
        bar.addWidget(self.b_build)
        step(1, "build", tr("Costruisci"), body)

        # 3. the preview
        body = QWidget()
        pl = QVBoxLayout(body)
        pl.setContentsMargins(0, 0, 0, 0)
        holder = QWidget()
        bar = FlowLayout(holder)
        self.b_preview = QPushButton(icon("view"), tr("Avvia l'anteprima"))
        self.b_preview.setToolTip(tr("Un server su questo computer (127.0.0.1) che solo tu vedi; la pagina si apre "
                                     "nel browser"))
        self.b_preview.clicked.connect(self.preview_requested)
        self.b_open = QPushButton(icon("browser"), tr("Apri nel browser"))
        self.b_open.clicked.connect(self.open_requested)
        self.b_copy = QPushButton(icon("copy"), tr("Copia indirizzo"))
        self.b_copy.clicked.connect(self._copy_address)
        self.b_stop = QPushButton(icon("stop"), tr("Ferma"))
        self.b_stop.clicked.connect(self.stop_requested)
        for b in (self.b_preview, self.b_open, self.b_copy, self.b_stop):
            bar.addWidget(b)
        pl.addWidget(holder)
        self.address = QLineEdit()
        self.address.setReadOnly(True)
        self.address.setPlaceholderText(tr("L'indirizzo dell'anteprima"))
        pl.addWidget(self.address)
        step(2, "preview", tr("Anteprima"), body)

        # 4. the publication on Cloudflare (the user's wrangler)
        body = QWidget()
        cl = QVBoxLayout(body)
        cl.setContentsMargins(0, 0, 0, 0)
        cf = QFormLayout()
        self.cf_project = QLineEdit()
        self.cf_project.setToolTip(tr("Il nome del progetto Cloudflare Pages: il sito sarà su <nome>.pages.dev"))
        cf.addRow(tr("Progetto Pages"), self.cf_project)
        self.cf_data = QComboBox()
        for key, name in data_modes().items():
            self.cf_data.addItem(name, key)
        self.cf_data.setToolTip(tr("Pages tiene file fino a 25 MiB e 20.000 file; oltre, i dati vanno in un bucket "
                                   "R2"))
        cf.addRow(tr("Dati"), self.cf_data)
        self.cf_bucket = QLineEdit()
        self.cf_bucket.setPlaceholderText(tr("solo se i dati vanno su R2"))
        cf.addRow(tr("Bucket R2"), self.cf_bucket)
        self.cf_data_url = QLineEdit()
        self.cf_data_url.setPlaceholderText(tr("facoltativo: https://dominio collegato al bucket"))
        cf.addRow(tr("Indirizzo dei dati"), self.cf_data_url)
        for widget in (self.cf_project, self.cf_bucket, self.cf_data_url):
            widget.textEdited.connect(lambda _t: self._cf_changed())
        self.cf_data.currentIndexChanged.connect(lambda _i: self._cf_changed())
        cl.addLayout(cf)
        self.cf_warning = QLabel(tr("Questo sito contiene le coordinate VERE del rilievo: pubblicandolo chiunque "
                                    "saprà dove si trova. Per pubblicarlo senza, costruiscilo di nuovo nel sistema "
                                    "locale."))
        self.cf_warning.setWordWrap(True)
        self.cf_warning.setStyleSheet(f"color: {PALETTE['red']}; font-weight: bold;")
        self.cf_warning.setVisible(False)
        cl.addWidget(self.cf_warning)
        self.cf_plan = QLabel("")
        self.cf_plan.setWordWrap(True)
        self.cf_plan.setTextFormat(Qt.TextFormat.RichText)
        self.cf_plan.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        cl.addWidget(self.cf_plan)
        holder = QWidget()
        bar = FlowLayout(holder)
        self.b_cf_check = QPushButton(icon("search"), tr("Controlla"))
        self.b_cf_check.setToolTip(tr("Cerca wrangler, guarda se hai fatto l'accesso a Cloudflare e prepara il "
                                      "piano: cosa va dove, i limiti gratuiti, cosa diventa pubblico. Non invia "
                                      "nulla."))
        self.b_cf_check.clicked.connect(self.check_requested)
        self.b_cf_login = QPushButton(icon("login"), tr("Accedi a Cloudflare"))
        self.b_cf_login.setToolTip(tr("Avvia il tuo wrangler login: si apre il browser, accedi lì a Cloudflare e il "
                                      "programma controlla di nuovo da solo. Il programma non vede le credenziali."))
        self.b_cf_login.clicked.connect(self.login_requested)
        self.b_cf_login.setVisible(False)
        self.b_publish = QPushButton(icon("publish"), tr("Pubblica..."))
        self.b_publish.clicked.connect(self.publish_requested)
        self.b_cf_cancel = QPushButton(icon("cancel"), tr("Annulla"))
        self.b_cf_cancel.clicked.connect(self.cancel_requested)
        self.b_site_open = QPushButton(icon("browser"), tr("Apri nel browser"))
        self.b_site_open.clicked.connect(self._open_published)
        self.b_site_copy = QPushButton(icon("copy"), tr("Copia l'indirizzo"))
        self.b_site_copy.clicked.connect(self._copy_published)
        self.b_open_folder = QPushButton(icon("folder"), tr("Apri la cartella"))
        self.b_open_folder.clicked.connect(self.folder_requested)
        self.b_unpublish = QPushButton(icon("remove"), tr("Rimuovi dal web..."))
        self.b_unpublish.setToolTip(tr("Cancella da Cloudflare quello che il programma ha pubblicato da questa "
                                       "cartella: il progetto Pages e i file inviati al bucket R2. Prima mostra "
                                       "cosa cancella e chiede conferma; la cartella sul computer resta."))
        self.b_unpublish.clicked.connect(self.unpublish_requested)
        self.b_unpublish.setVisible(False)
        for b in (self.b_cf_check, self.b_cf_login, self.b_publish, self.b_cf_cancel, self.b_site_open, self.b_site_copy,
                  self.b_open_folder, self.b_unpublish):
            bar.addWidget(b)
        cl.addWidget(holder)
        self.published_address = QLineEdit()
        self.published_address.setReadOnly(True)
        self.published_address.setPlaceholderText(tr("L'indirizzo del sito pubblicato"))
        self.published_address.editingFinished.connect(self._address_edited)
        cl.addWidget(self.published_address)
        step(3, "publish", tr("Pubblica"), body)
        lay.addStretch(1)
        self.preview_url = ""
        self.cf_status: site_publish.Status | None = None  # wrangler and the login, from the last check
        self.cf_plan_obj: site_publish.Plan | None = None
        self.cf_running = False
        self.cf_login_running = False  # wrangler login started from the pane, waiting for the browser
        self.cf_removing = False  # the site being removed from Cloudflare
        self.cf_failure = ""
        self.record: dict | None = None
        self.stale: list[str] = []
        self.failure = ""
        self.set_document(None)

    # --------------------------------------------------------------- choices
    def _advanced(self, on: bool) -> None:
        self.b_advanced.setArrowType(Qt.ArrowType.DownArrow if on else Qt.ArrowType.RightArrow)
        self.w_advanced.setVisible(on)

    def _choose_folder(self) -> None:
        start = self.folder.text().strip() or str(default_folder(self.document) or Path.home())
        folder = QFileDialog.getExistingDirectory(self, tr("Cartella del sito"), str(Path(start).parent))
        if folder:
            self.folder.setText(folder)

    def _copy_address(self) -> None:
        if self.preview_url:
            QGuiApplication.clipboard().setText(self.preview_url)

    def published(self) -> dict | None:
        """Where the site was published (``meta["web_site"]["published"]``), None before."""
        return site_publish.published_record(self.document) if self.document is not None else None

    def _open_published(self) -> None:
        pub = self.published()
        if pub and pub.get("address"):
            QDesktopServices.openUrl(QUrl(pub["address"]))

    def _copy_published(self) -> None:
        pub = self.published()
        if pub and pub.get("address"):
            QGuiApplication.clipboard().setText(pub["address"])

    def _address_edited(self) -> None:
        """The address typed where wrangler did not say it."""
        pub = self.published()
        text = self.published_address.text().strip()
        if pub and not self.published_address.isReadOnly() and text and text != (pub.get("address") or ""):
            self.address_typed.emit(text)

    def cf_options(self) -> dict:
        """The choices of the publication: project, where the data go, bucket, address of the data."""
        return {"project": self.cf_project.text().strip(), "data": self.cf_data.currentData() or "auto",
                "bucket": self.cf_bucket.text().strip() or None, "data_url": self.cf_data_url.text().strip() or None}

    def _cf_changed(self) -> None:
        """A choice of the publication changed: the plan shown no longer holds, check again."""
        self.cf_plan_obj = None
        self.update_states()

    def set_cloudflare(self, status, plan) -> None:
        """The result of a check: the state of wrangler and the plan."""
        self.cf_status, self.cf_plan_obj = status, plan
        self.cf_failure = ""
        self.update_states()

    def set_logging_in(self, running: bool, failure: str = "") -> None:
        """wrangler login started from the pane, or ended (``failure``: why it did not complete)."""
        self.cf_login_running = running
        self.cf_failure = failure
        self.update_states()

    def set_publishing(self, running: bool, failure: str = "") -> None:
        self.cf_running = running
        self.cf_failure = failure
        if not running:
            self.cf_plan_obj = None  # the next publication is planned again (what was sent changed)
        self.update_states()

    def set_removing(self, running: bool, failure: str = "") -> None:
        """The removal from Cloudflare started, or ended (``failure``: what was not removed)."""
        self.cf_removing = running
        self.cf_failure = failure
        if not running:
            self.cf_plan_obj = None
        self.update_states()

    def removable_folder(self) -> Path | None:
        """The site folder whose publication is recorded (``.ppg-publish.json``), None without one."""
        if self.document is None or self.record is None:
            return None
        folder = site.site_folder(self.document, self.record)
        return folder if site_publish.publication_recorded(folder) else None

    def _chunks_changed(self) -> None:
        self.fill_rasters()
        self.count_records()
        self.update_states()

    # --------------------------------------------------------------- other rasters
    def fill_rasters(self, ticked=None, fresh: bool = False) -> None:
        """The other rasters the ticked chunks have (:func:`..io.site_rasters.available`), a box each, off unless
        ``ticked`` (names) - by default those ticked now - or, new in the list, their record asks to be published.
        ``fresh``: another project, the boxes listed before are not its own."""
        if ticked is not None:
            before = set(ticked)
        else:
            before = set() if fresh else {n for n, c in self.raster_checks.items() if c.isChecked()}
        known = set() if fresh else set(self.raster_checks)
        for c in self.raster_checks.values():
            self.rasters_bar.removeWidget(c)
            c.setParent(None)
            c.deleteLater()
        self.raster_checks = {}
        lang = "en" if tr("Altri raster:") != "Altri raster:" else "it"
        for ch in self.chosen_chunks():
            try:
                found = site_rasters.available(ch)
            except Exception as exc:  # noqa: BLE001 - the pane stays usable
                log.warning("Raster del chunk %s non letti: %s", ch.label, exc)
                continue
            for r in found:
                if r["name"] in self.raster_checks:
                    continue
                c = QCheckBox(r["title"][lang])
                c.setToolTip(f"{r['name']} ({r['owner']})")
                on = r["name"] in before or (ticked is None and r["name"] not in known and r["ticked"])
                c.setChecked(on)
                c.toggled.connect(lambda _on: self.update_states())
                self.raster_checks[r["name"]] = c
                self.rasters_bar.addWidget(c)
        self.rasters_label.setVisible(bool(self.raster_checks))
        self.rasters_box.setVisible(bool(self.raster_checks))

    # --------------------------------------------------------------- records of PyArchInit
    def set_pa(self, pa) -> None:
        """The PyArchInit bridge of the window, connected (``pa``) or not (None): the box of the records follows."""
        self.pa = pa
        self.records.setEnabled(pa is not None)
        self.records.setToolTip(self.records_tip if pa is not None else
                                tr("Collega PyArchInit (menu PyArchInit) per pubblicare le schede US."))
        self._paradata_follows()
        self.count_records()
        self.update_states()

    def _records_toggled(self, on: bool) -> None:
        """The box of the records ticked or unticked by the user: the paradata come and go with it (ticked again,
        the paradata are ticked too; the user may untick them)."""
        self.paradata.blockSignals(True)
        self.paradata.setChecked(on)
        self.paradata.blockSignals(False)
        self._paradata_follows()
        self._records_changed()

    def _paradata_follows(self) -> None:
        """The box of the paradata usable only with the records ticked and PyArchInit connected; else it says why."""
        on = self.records.isChecked() and self.pa is not None
        self.paradata.setEnabled(on)
        self.paradata.setToolTip(self.paradata_tip if on else
                                 tr("Vengono con le schede US: spunta prima «Schede US da PyArchInit».") + "\n\n" +
                                 self.paradata_tip)

    def _records_changed(self) -> None:
        self.count_records()
        self.update_states()

    def count_records(self) -> None:
        """The units of the chunks ticked that have their record, counted at once with the matching of the build
        (:func:`..io.site_records.match_report`, the meshes of the volumes not read); the units without one in the
        tooltip, with the reason. A database that cannot be read is said beside the box, which stays ticked."""
        note = self.records_note
        if self.pa is None or self.document is None or not self.records.isChecked():
            note.setText("")
            note.setToolTip("")
            note.setVisible(False)
            return
        note.setVisible(True)
        chunks = self.chosen_chunks()
        try:
            rows = self.pa.us_rows(site_records.unit_sites(self.document, chunks))
            report = site_records.match_report(self.document, chunks, rows, read=False,
                                               products=self.options()["products"])
        except Exception as exc:  # noqa: BLE001 - any error of the database: said, the box stays ticked
            log.warning("Schede US non lette: %s", exc)
            note.setText(tr("PyArchInit non leggibile"))
            note.setToolTip(str(exc))
            note.setStyleSheet(f"color: {PALETTE['red']};")
            return
        matched, total = site_records.summary(report)
        note.setText(tr("{0} unità su {1} con la scheda", matched, total))
        note.setStyleSheet("")
        reasons = match_reasons()
        missing = [f"{r['chunk']}: {r['label']} ({reasons.get(r['reason'], r['reason'])})"
                   for r in report if not r.get("step")]
        words = ignored_names()
        loose = [f"{r['chunk']}: {r['label']} "
                 f"({tr('ignorando {0}', tr(' e ').join(words.get(i, i) for i in r['ignored']))})"
                 for r in report if r.get("step") and r.get("ignored")]
        parts = []
        for title, lines in ((tr("Senza scheda:"), missing), (tr("Con la scheda trovata ignorando qualcosa:"), loose)):
            if lines:
                parts.append(title + "\n" + "\n".join(lines[:30] + (["..."] if len(lines) > 30 else [])))
        note.setToolTip("\n\n".join(parts))

    def chosen_chunks(self) -> list:
        """The chunks ticked, in the order of the project."""
        out = []
        for i in range(self.chunks.count()):
            item = self.chunks.item(i)
            if item.checkState() == Qt.CheckState.Checked and item.flags() & Qt.ItemFlag.ItemIsEnabled:
                out.append(item.data(Qt.ItemDataRole.UserRole))
        return out

    def _available(self) -> set[str]:
        """The products some ticked chunk has."""
        have: set[str] = set()
        for ch in self.chosen_chunks():
            have.update(site.chunk_products(ch))
        return have

    def options(self) -> dict:
        """The choices of the first step, as :func:`..io.site.export_site` takes them (``chunks`` as keys)."""
        have = self._available()
        languages = [k for k, c in self.languages.items() if c.isChecked()]
        return {"chunks": [str(ch.key) for ch in self.chosen_chunks()],
                "products": [k for k, c in self.products.items() if k in have and c.isChecked()],
                "rasters": [k for k, c in self.raster_checks.items() if c.isChecked()],
                "frame": "crs" if self.frame_crs.isChecked() else "local",
                "title": self.title.text().strip(), "description": self.description.text().strip(),
                "languages": languages, "quality": int(self.quality.value()),
                "ortho_resolution": float(self.ortho_resolution.value()) / 100.0,
                "model_texture": int(self.texture.currentData() or 0), "budget_mb": int(self.budget.value()),
                "cloud_points": int(self.cloud_points.value()), "timeline": bool(self.timeline.isChecked()),
                "records": bool(self.records.isChecked()),
                "people": bool(self.people.isChecked()),
                "usm_heights": str(self.usm_heights.currentData() or "none"),
                "paradata": bool(self.records.isChecked() and self.paradata.isChecked())}

    def folder_path(self) -> Path | None:
        text = self.folder.text().strip()
        return Path(text).expanduser() if text else None

    def folder_problem(self, folder) -> str:
        """:func:`folder_problem` with the page that presents the site, when the project has one."""
        page = site_page.normalise(self.document.meta.get(site_page.KEY)) if self.document is not None else {}
        return folder_problem(folder, self.options()["languages"] if page.get("enabled") else None)

    def problems(self) -> list[str]:
        """What keeps the site from being built with these choices."""
        o = self.options()
        out = []
        if not o["chunks"]:
            out.append(tr("Spunta almeno un chunk con qualcosa da pubblicare."))
        elif not o["products"]:
            out.append(tr("Spunta almeno un prodotto."))
        if not o["languages"]:
            out.append(tr("Spunta almeno una lingua."))
        problem = self.folder_problem(self.folder.text())
        if problem:
            out.append(problem)
        return out

    # --------------------------------------------------------------- the project
    def set_document(self, document) -> None:
        """The chunks, the products and the choices of ``document``: those of its last site when it has one, else
        every chunk with something to publish (the active one alone when they are in different systems)."""
        self.document = document
        record = site.site_record(document) if document is not None else None
        options = (record or {}).get("options") or {}
        self.chunks.blockSignals(True)
        self.chunks.clear()
        chunks = list(document.chunks) if document is not None else []
        publishable = [ch for ch in chunks if site.chunk_products(ch)]
        systems = {str(ch.crs) for ch in publishable}
        wanted = set(options.get("chunks") or [])
        for ch in chunks:
            have = site.chunk_products(ch)
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, ch)
            if wanted:
                on = str(ch.key) in wanted
            else:
                on = bool(have) and (len(systems) <= 1 or ch is document.chunk)
            self._chunk_item(item, on)
            self.chunks.addItem(item)
        self.chunks.blockSignals(False)
        for key, c in self.products.items():  # the choices of the last site, else those of ppg web build
            c.setChecked(key in options["products"] if options else key in site.DEFAULT_PRODUCTS)
        # the rasters of the last site, else those whose record asks to be published
        self.fill_rasters(ticked=options.get("rasters", []) if options else None, fresh=True)
        (self.frame_crs if options.get("frame") == "crs" else self.frame_local).setChecked(True)
        self.title.setText(str(options.get("title") or ""))
        self.description.setText(str(options.get("description") or ""))
        for key, c in self.languages.items():
            c.setChecked(key in (options.get("languages") or site.LANGUAGES))
        self.quality.setValue(int(options.get("quality") or 85))
        self.ortho_resolution.setValue(float(options.get("ortho_resolution") or 0.0) * 100.0)
        pixels = int(options.get("model_texture", site.MODEL_TEXTURE) or 0)
        k = self.texture.findData(pixels)
        if k < 0:  # of another version: the nearest one under it (over the largest: the largest)
            k = max([i for i, side in enumerate(TEXTURES) if 0 < side <= pixels], default=1)
        self.texture.setCurrentIndex(k)
        self.budget.setValue(int(options.get("budget_mb", site.BUDGET_MB) or 0))
        self.cloud_points.setValue(int(options.get("cloud_points") or site.CLOUD_POINTS))
        self.timeline.setChecked(bool(options.get("timeline")))
        for w in (self.records, self.people, self.usm_heights, self.paradata):
            w.blockSignals(True)
        self.records.setChecked(bool(options.get("records", OPTION_DEFAULTS["records"])))
        self.people.setChecked(bool(options.get("people", OPTION_DEFAULTS["people"])))
        k = self.usm_heights.findData(options.get("usm_heights", OPTION_DEFAULTS["usm_heights"]))
        self.usm_heights.setCurrentIndex(max(k, 0))
        self.paradata.setChecked(bool(options.get("paradata", OPTION_DEFAULTS["paradata"])))
        for w in (self.records, self.people, self.usm_heights, self.paradata):
            w.blockSignals(False)
        self._paradata_follows()
        self.count_records()
        if record is not None:
            self.folder.setText(str(site.site_folder(document, record)))
        else:
            folder = default_folder(document)
            self.folder.setText(str(folder) if folder is not None else "")
        name = (document.meta or {}).get("sito") if document is not None else None
        self.title.setPlaceholderText(str(name or (Path(document.path).stem if document is not None and document.path
                                                   else tr("Rilievo"))))
        pub = site_publish.published_record(document) if document is not None else None
        if pub:
            self.cf_project.setText(str(pub.get("project") or ""))
            self.cf_bucket.setText(str(pub.get("bucket") or ""))
            k = self.cf_data.findData("r2" if pub.get("data") == "r2" else "auto")
            self.cf_data.setCurrentIndex(max(k, 0))
            address = pub.get("data_address") or ""
            self.cf_data_url.setText("" if ".r2.dev" in address else address)
        else:
            stem = Path(document.path).stem if document is not None and document.path else ""
            self.cf_project.setText(site_publish.default_project(stem) if stem else "")
            self.cf_bucket.setText("")
            self.cf_data.setCurrentIndex(0)
            self.cf_data_url.setText("")
        self.cf_status, self.cf_plan_obj, self.cf_failure = None, None, ""
        self.read_record()

    def _chunk_item(self, item: QListWidgetItem, on: bool) -> None:
        """The line of a chunk: its name and the products it has; ticked when ``on`` and it has some."""
        ch = item.data(Qt.ItemDataRole.UserRole)
        have = site.chunk_products(ch)
        names = product_names()
        item.setText(f"{ch.label}  ({', '.join(names[p] for p in have)})" if have else
                     tr("{0}  (niente da pubblicare)", ch.label))
        item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | (Qt.ItemFlag.ItemIsEnabled if have else
                                                        Qt.ItemFlag.NoItemFlags))
        item.setCheckState(Qt.CheckState.Checked if on and have else Qt.CheckState.Unchecked)

    def refresh_chunks(self) -> None:
        """The products of the chunks listed read again (a product built or removed), the ticks kept."""
        ticked = {str(ch.key) for ch in self.chosen_chunks()}
        self.chunks.blockSignals(True)
        for i in range(self.chunks.count()):
            item = self.chunks.item(i)
            self._chunk_item(item, str(item.data(Qt.ItemDataRole.UserRole).key) in ticked)
        self.chunks.blockSignals(False)
        self.fill_rasters()  # a raster made or removed meanwhile

    def read_record(self) -> None:
        """The last site of the project and what changed since, read again (a product built, the project saved)."""
        doc = self.document
        self.record = site.site_record(doc) if doc is not None else None
        try:
            self.stale = site.site_stale(doc, self.record) if self.record is not None else []
        except Exception as exc:  # noqa: BLE001 - a broken record: said as one to build again
            log.warning("Stato del sito web non letto: %s", exc)
            self.stale = ["?"]
        if self.step_states["build"] != "running":
            self.step_states["build"] = self._built_state()
        self.update_states()

    def _built_state(self) -> str:
        if self.failure:
            return "failed"
        if self.record is None:
            return "todo"
        if not (site.site_folder(self.document, self.record) / site.MANIFEST).exists():
            return "todo"
        return "stale" if self.stale else "done"

    # --------------------------------------------------------------- state
    def set_busy(self, busy: bool) -> None:
        """Another step of the program runs: no build meanwhile."""
        self._busy = busy
        self.update_states()

    def set_running(self, running: bool) -> None:
        """A build started, or ended (the record of the site read again)."""
        if running:
            self.step_states["build"] = "running"
            self.cf_plan_obj = None  # a site built again is checked again before it is published
            self.update_states()
        else:
            self.step_states["build"] = "todo"
            self.read_record()

    def set_failed(self, text: str) -> None:
        self.failure = text
        self.step_states["build"] = "failed"
        self.update_states()

    def set_preview(self, url: str) -> None:
        self.preview_url = url
        self.address.setText(url)
        self.update_states()

    def _title(self, key: str, state: str) -> None:
        mark, label, title = self.titles[key]
        mark.setPixmap(icon(STATE_ICONS[state]).pixmap(16, 16))
        colour = {"stale": PALETTE["amber"], "failed": PALETTE["red"]}.get(state)
        name = state_names()[state]
        name = f"<span style='color:{colour}'>{name}</span>" if colour else name
        label.setText(f"<b>{title}</b>  -  {name}")

    def stale_text(self) -> str:
        """What changed since the site was built, the page that presents it in the words of the pane."""
        return ", ".join(tr("pagina iniziale") if x == "page" else x for x in self.stale)

    def update_states(self) -> None:
        """Every step's state, commands and line from the choices, the last site and the preview."""
        self.b_page.setEnabled(self.document is not None)
        self.page_line.setText(page_text(self.document))
        have = self._available()
        names = product_names()
        for key, c in self.products.items():
            c.setEnabled(key in have)
            owners = [ch.label for ch in self.chosen_chunks() if key in site.chunk_products(ch)]
            c.setToolTip(tr("Ce l'hanno: {0}", ", ".join(owners)) if owners else
                         tr("Nessun chunk spuntato ha {0}", names[key]))
        self.crs_warning.setVisible(self.frame_crs.isChecked())
        self.w_usm.setVisible(not self.frame_crs.isChecked())  # in true coordinates every height as written
        self.w_usm.setEnabled(self.records.isChecked())
        problems = self.problems()
        folder = self.folder.text().strip()
        contents = "failed" if folder and self.folder_problem(folder) else ("todo" if problems else "done")
        self.step_states["contents"] = contents
        self._title("contents", contents)
        o = self.options()
        if problems:
            text = " ".join(problems)
        else:
            frame = tr("coordinate vere") if o["frame"] == "crs" else tr("sistema locale")
            extras = [frame] + ([tr("schede US di PyArchInit")] if o["records"] and self.pa is not None else []) + \
                ([tr("paradati e allegati")] if o["paradata"] and self.pa is not None else []) + \
                ([tr("nomi delle persone")] if o["people"] else []) + \
                ([tr("{0} altri raster", len(o["rasters"]))] if o["rasters"] else [])
            text = tr("{0} chunk, {1}; {2}.", len(o["chunks"]), ", ".join(names[p] for p in o["products"]),
                      ", ".join(extras))
            text += " " + folder_note(folder)
        self.states["contents"].setText(text)
        self.states["contents"].setStyleSheet(f"color: {PALETTE['red']};" if contents == "failed" else "")

        build = self.step_states["build"]
        self._title("build", build)
        self.b_build.setEnabled(not problems and not self._busy and build != "running")
        record = self.record
        if build == "running":
            text = tr("Costruzione in corso: i passi nel log.")
        elif build == "failed":
            text = tr("Non riuscito: {0}", self.failure)
        elif record is None or build == "todo":
            text = tr("Da fare: scegli i contenuti e costruisci il sito.")
        else:
            frame = tr("coordinate vere") if record.get("frame") == "crs" else tr("sistema locale")
            attached, held = built_paradata_texts(self._built_report(site.site_folder(self.document, record)))
            size = size_text(int(record.get("size") or 0))
            if attached:
                size += " (" + tr("di cui allegati {0}", size_text(attached)) + ")"
            text = tr("Costruito il {0}: {1}, {2}, in {3}", when_text(record.get("when")), size, frame,
                      site.site_folder(self.document, record))
            if held:
                text += ". " + ". ".join(held) + "."
            if build == "stale":
                text = tr("Da rifare: cambiati dopo il sito {0}.", self.stale_text()) + " " + text
            built_with = record.get("options") or {}
            if any(not same_choice(k, built_with.get(k, OPTION_DEFAULTS.get(k)), v) for k, v in o.items()):
                text += " " + tr("Le scelte del passo 1 sono cambiate da allora: costruisci di nuovo per applicarle.")
        self.states["build"].setText(text)
        self.states["build"].setStyleSheet(f"color: {PALETTE['red']};" if build == "failed" else "")

        built = record is not None and build not in ("todo", "running") and \
            (site.site_folder(self.document, record) / site.MANIFEST).exists()
        serving = bool(self.preview_url)
        preview = "running" if serving else "todo"
        self.step_states["preview"] = preview
        self._title("preview", preview)
        self.b_preview.setEnabled(built and not serving and build != "running")
        for b in (self.b_open, self.b_copy, self.b_stop):
            b.setEnabled(serving)
        self.states["preview"].setText(
            tr("Anteprima su {0}: solo questo computer la vede. Ferma il server quando hai finito.", self.preview_url)
            if serving else tr("Costruisci prima il sito.") if not built else
            tr("Un server su questo computer mostra il sito nel browser, come lo vedrà chi lo apre."))

        self._update_publish(built, build)

    def _built_report(self, folder: Path) -> dict:
        """The hidden report of the site in ``folder`` (:data:`..io.site.REPORT`), read again only when the file
        changed; ``{}`` without one."""
        path = Path(folder) / site.REPORT
        try:
            stamp = (str(path), path.stat().st_mtime_ns)
        except OSError:
            return {}
        if self._report_cache[0] != stamp:
            self._report_cache = (stamp, built_report(folder))
        return self._report_cache[1]

    def _update_publish(self, built: bool, build: str) -> None:
        """Step 4: not built / wrangler missing / not logged in / ready / publishing / published / failed."""
        pub = self.published()
        folder = site.site_folder(self.document, self.record) if built else None
        crs = built and site_publish.site_frame(folder) != "local"
        self.cf_warning.setVisible(bool(crs))
        status = self.cf_status.state if self.cf_status is not None else None
        typed = site_publish.typed_command(self.cf_status.command if self.cf_status is not None else None)
        plan = self.cf_plan_obj
        if self.cf_login_running:
            state, text = "running", tr("Accesso a Cloudflare: completa nel browser che wrangler ha aperto. Annulla "
                                        "per fermarlo.")
        elif self.cf_running:
            state, text = "running", tr("Pubblicazione in corso: i passi nel log. Annulla per fermarla (i file "
                                        "già inviati restano e non si inviano di nuovo).")
        elif self.cf_removing:
            state, text = "running", tr("Rimozione da Cloudflare in corso: i passi nel log. Annulla per fermarla "
                                        "(Rimuovi dal web riprende da quello che resta).")
        elif self.cf_failure:
            state, text = "failed", tr("Non riuscito: {0}", self.cf_failure)
        elif not built:
            state, text = "todo", tr("Costruisci prima il sito.")
        elif status == "missing":
            state, text = "unavailable", tr("wrangler, il programma di Cloudflare, non è installato. Installa Node.js "
                                            "(nodejs.org), poi in un terminale: npm install -g wrangler e wrangler "
                                            "login. Il programma non lo installa da solo.")
        elif status == "logged_out":
            state, text = "unavailable", tr("wrangler non ha l'accesso a Cloudflare. Premi Accedi a Cloudflare, oppure "
                                            "in un terminale: {0} login (si apre il browser; il programma non vede "
                                            "le credenziali), poi Controlla di nuovo.", typed)
            if self.cf_status.legacy_folder:  # ~/.wrangler made by wrangler run in the home hides the login
                text += " " + tr("Se hai già fatto l'accesso: la cartella {0} (solo cache e log, creata avviando "
                                 "wrangler nella cartella home) nasconde l'accesso a wrangler; cancellala e premi "
                                 "Controlla (l'accesso resta altrove).", self.cf_status.legacy_folder)
        elif pub:
            stale = site_publish.stale_publication(self.document)
            state = "stale" if stale else "done"
            if pub.get("address"):
                text = tr("Pubblicato il {0} su {1}", when_text(pub.get("when")), pub.get("address"))
            else:
                text = tr("Pubblicato il {0}; l'indirizzo non si è letto nella risposta di wrangler: lo trovi nella "
                          "dashboard di Cloudflare (Workers & Pages) o con {1} pages project list. Scrivilo qui "
                          "sotto.", when_text(pub.get("when")), typed)
            if pub.get("data_address"):
                text += " " + tr("(dati su {0})", pub["data_address"])
            if stale:
                text = tr("Il sito è stato costruito di nuovo dopo la pubblicazione: pubblicalo di nuovo.") + " " + text
        elif status == "ready":
            state, text = "todo", tr("Pronto: {0}. Controlla il piano qui sopra, poi Pubblica.", self.cf_status.text)
        else:
            state, text = "todo", tr("Su Cloudflare Pages (gratuito; R2 per i dati grandi) con il tuo wrangler. Premi "
                                     "Controlla: non invia nulla; se manca l'accesso a Cloudflare, poi Accedi a "
                                     "Cloudflare.")
        self.step_states["publish"] = state
        self._title("publish", state)
        self.states["publish"].setText(text)
        self.states["publish"].setStyleSheet(f"color: {PALETTE['red']};" if state == "failed" else "")
        self.cf_plan.setText(plan_text(plan) if plan is not None and not self.cf_running else "")
        self.cf_plan.setVisible(plan is not None and not self.cf_running)
        working = self.cf_running or self.cf_login_running or self.cf_removing
        idle = not self._busy and not working and build != "running"
        for w in (self.cf_project, self.cf_data, self.cf_bucket, self.cf_data_url):
            w.setEnabled(not working)
        self.b_cf_check.setEnabled(built and idle)
        self.b_cf_login.setVisible(status == "logged_out" or self.cf_login_running)
        self.b_cf_login.setEnabled(built and idle and status == "logged_out")
        self.b_publish.setEnabled(built and idle and status == "ready" and plan is not None and plan.ok)
        self.b_cf_cancel.setEnabled(working)
        address = (pub or {}).get("address") or ""
        self.b_site_open.setEnabled(bool(address))
        self.b_site_copy.setEnabled(bool(address))
        typing = bool(pub) and not address and not working  # the user writes the address wrangler did not say
        self.published_address.setReadOnly(not typing)
        self.published_address.setPlaceholderText(tr("https://... l'indirizzo del sito, dalla dashboard di Cloudflare")
                                                  if typing else tr("L'indirizzo del sito pubblicato"))
        if not self.published_address.hasFocus() or not typing:
            self.published_address.setText(address)
        self.b_open_folder.setEnabled(built)
        removable = self.removable_folder() is not None
        self.b_unpublish.setVisible(removable)
        self.b_unpublish.setEnabled(removable and idle)


class WebPublishing(QObject):
    """What the pane *Pubblica sul web* does in the window: the build in the worker, the record of the site with the
    project, the preview server (one at a time, stopped when the project or the window closes)."""

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.pane = WebPane()
        self.pane.set_pa(getattr(window, "pa", None))
        self.preview: site.Preview | None = None
        self._building = False
        self.pane.build_requested.connect(self.build)
        self.pane.preview_requested.connect(self.start_preview)
        self.pane.stop_requested.connect(self.stop_preview)
        self.pane.open_requested.connect(self.open_browser)
        self.pane.folder_requested.connect(self.open_folder)
        self.pane.check_requested.connect(self.check_cloudflare)
        self.pane.publish_requested.connect(self.publish)
        self.pane.cancel_requested.connect(self.cancel_publish)
        self.pane.login_requested.connect(self.login_cloudflare)
        self.pane.unpublish_requested.connect(self.unpublish)
        self.pane.address_typed.connect(self.set_address)
        self.pane.page_requested.connect(self.edit_page)
        self._publishing = False
        self._logging_in = False
        self._removing = False

    # --------------------------------------------------------------- the page that presents the site
    def view_3d(self) -> tuple:
        """What gives the frame of the 3D view, the survey alone, and "", or None and why there is none."""
        w = self.window
        view = w.model_view
        if w.stack.currentWidget() is not w.tabs or w.tabs.currentWidget() is not view:
            return None, tr("Apri la scheda Modello, poi riapri questa finestra.")
        if view.chunk is None or view.kind is None or (view.kind == "cameras" and not view.chunk.cameras):
            return None, tr("La vista 3D è vuota: il chunk non ha ancora un modello o una nuvola.")
        return view.canvas.grab_clean, ""

    def edit_page(self) -> None:
        """*Pagina iniziale...*: its window; with OK the project is saved, as at the end of a step, so that the file and
        the images beside it agree, and the images the page no longer uses go. They stay when it cannot be saved, which a
        message says, and while a step works on the project: it is left to save."""
        from .site_page_dialog import SitePageDialog

        w, pane, doc = self.window, self.pane, self.window.doc
        before = doc.meta.get(site_page.KEY)
        grab, why = self.view_3d()
        built = site.site_folder(doc, pane.record) if pane.record is not None else None
        dialog = SitePageDialog(doc, pane.options(), grab=grab, grab_why=why, save=w.save_document, built=built,
                                parent=w)
        try:
            accepted = dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            dialog.deleteLater()
        if accepted and doc.meta.get(site_page.KEY) is not before:
            if doc.path is None or w.runner.busy:
                w.setWindowModified(True)
            elif (problem := w._save_problem()) is None:
                site_page.remove_unused(doc, doc.meta[site_page.KEY])
            else:
                message(w, "critical", tr("Pagina iniziale"),
                        tr("La pagina è nel progetto ma non ancora sul disco: il salvataggio non è riuscito ({0}). "
                           "Salva di nuovo il progetto prima di chiuderlo.", problem))
        pane.read_record()

    # --------------------------------------------------------------- build
    def build(self) -> bool:
        w = self.window
        pane = self.pane
        problems = pane.problems()
        if problems:
            w._warn(" ".join(problems))
            return False
        folder = pane.folder_path()
        problem = pane.folder_problem(folder)
        if problem:  # the folder changed on the disk since it was chosen
            w._warn(problem)
            pane.update_states()
            return False
        try:
            w._store_drawings()  # the units and the heights drawn on the active chunk: in its meta, as on saving
        except Exception as exc:  # noqa: BLE001 - the site is built from what is stored
            log.warning("Disegni non salvati nel chunk: %s", exc)
        if self.preview is not None and self.preview.folder.resolve() == folder.resolve():
            self.stop_preview()  # the folder is about to be rewritten
        o = pane.options()
        doc = w.doc
        try:
            sources = site.site_sources(doc, o["chunks"], o["products"], rasters=o.get("rasters"))
        except ValueError as exc:
            w._warn(str(exc))
            return False
        # the page that presents the site, as it is now: it may be changed in the window while the site is built
        page, page_state = site_page.normalise(doc.meta.get(site_page.KEY)), site.page_state(doc, sources)
        rows = None  # the records read here, in the thread of the window
        if o.get("records"):
            if pane.pa is None:
                log.warning(tr("Sito senza le schede US: PyArchInit non è collegato"))
            else:
                try:
                    rows = pane.pa.us_rows(site_records.unit_sites(doc, o["chunks"]))
                except Exception as exc:  # noqa: BLE001 - the site is built without the records, said in the log
                    log.warning(tr("Sito senza le schede US: PyArchInit non leggibile ({0})", exc))
        # the paradata and the attachments, with the records only: read in the worker (queries, a stat of every
        # attachment and the graph of each site would freeze the window); what went wrong said by done, in the window
        pa = pane.pa if o.get("paradata") and rows is not None else None
        unit_sites = site_records.unit_sites(doc, o["chunks"]) if pa is not None else None

        def job(progress):
            source, problem = None, None
            if pa is not None:
                try:
                    source = pa.paradata_source(rows, unit_sites)
                except Exception as exc:  # noqa: BLE001 - the site is built without the paradata, said in the log
                    problem = str(exc)
            path = site.export_site(doc, folder, chunks=o["chunks"], products=o["products"], frame=o["frame"],
                                    title=o["title"] or None, description=o["description"] or None,
                                    language=o["languages"], quality=o["quality"],
                                    ortho_resolution=o.get("ortho_resolution") or None,
                                    model_texture=o["model_texture"] or None, progress=progress,
                                    budget_mb=o.get("budget_mb") or None,
                                    cloud_points=o.get("cloud_points") or site.CLOUD_POINTS,
                                    timeline=bool(o.get("timeline")), unit_records=rows,
                                    people=bool(o.get("people")), usm_heights=o.get("usm_heights") or "none",
                                    rasters=o.get("rasters") or None, paradata=source, page=page)
            return path, site.site_size(path.parent), source is not None, problem

        def done(result):
            self._building = False
            path, size, sourced, problem = result
            if problem is not None:
                log.warning(tr("Sito senza paradati: PyArchInit non leggibile ({0})", problem))
            # the records asked but not read (no bridge, a database not readable): recorded as not there, so the pane
            # says the choices changed once PyArchInit is back
            site.record_site(doc, path, dict(o, records=rows is not None, paradata=sourced), sources,
                             page=page_state)
            pane.failure = ""
            attached, held = built_paradata_texts(built_report(path.parent))
            log.info(tr("Sito web: {0}, {1}", path.parent, size_text(size)) +
                     (" (" + tr("di cui allegati {0}", size_text(attached)) + ")" if attached else ""))
            for note in site.survey_names(doc, site.build_notes(path)):  # what the build reduced or left out
                log.warning(note)
            for note in held:
                log.warning(note)
            if o["frame"] == "crs":
                log.warning(tr("Il sito contiene le coordinate vere del rilievo"))
            if doc.path:
                try:
                    doc.save()
                except Exception as exc:  # noqa: BLE001 - said in the log, the site is there anyway
                    log.error("Salvataggio non riuscito: %s", exc)
            else:
                w._dirty(True)
            pane.set_running(False)
            w.workspace.populate(doc)

        def failed(summary, details=""):
            self._building = False
            pane.set_failed(summary.split(": ", 1)[-1] if summary else tr("errore"))
            w._error(summary, details)

        self._building = True
        pane.failure = ""
        pane.set_running(True)
        if not w.runner.run(tr("Sito web"), job, done, failed):
            self._building = False
            pane.set_running(False)
            return False
        return True

    def runner_idle(self) -> None:
        """The worker stopped: a build or a publication cancelled ends here (neither done nor failed)."""
        if self._building:
            self._building = False
            self.pane.set_running(False)
        if self._publishing:  # the worker says it stopped before it calls done or failed: look after them
            QTimer.singleShot(0, self._publish_ended)
        if self._logging_in:
            QTimer.singleShot(0, self._login_ended)
        if self._removing:
            QTimer.singleShot(0, self._removal_ended)

    def _removal_ended(self) -> None:
        if self._removing:  # neither done nor failed: cancelled; what went is recorded, the next run goes on
            self._removing = False
            log.warning(tr("Rimozione da Cloudflare annullata: Rimuovi dal web riprende da quello che resta"))
            self.pane.set_removing(False)

    def _login_ended(self) -> None:
        if self._logging_in:  # neither done nor failed: cancelled (wrangler stopped)
            self._logging_in = False
            log.warning(tr("Accesso a Cloudflare annullato"))
            self.pane.set_logging_in(False)

    def _publish_ended(self) -> None:
        if self._publishing:  # neither done nor failed: cancelled
            self._publishing = False
            log.warning(tr("Pubblicazione annullata"))
            self.pane.set_publishing(False)

    # --------------------------------------------------------------- publication (Cloudflare)
    def _site_folder(self) -> Path | None:
        record = self.pane.record
        if record is None:
            return None
        folder = site.site_folder(self.window.doc, record)
        return folder if (folder / site.MANIFEST).exists() else None

    def check_cloudflare(self) -> bool:
        """wrangler, the login and the plan, in the worker (wrangler takes seconds; the plan reads the data files
        to tell what changed). Nothing is sent."""
        folder = self._site_folder()
        if folder is None:
            self.window._warn(tr("Costruisci prima il sito."))
            return False
        o = self.pane.cf_options()

        def job(progress):
            plan = site_publish.plan(folder, o["project"], bucket=o["bucket"], data=o["data"], data_url=o["data_url"])
            status = site_publish.Wrangler().status(progress)
            return status, plan

        def done(result):
            status, plan = result
            for line in plan.lines():
                log.info("Cloudflare: %s", line)
            self.pane.set_cloudflare(status, plan)

        def failed(summary, details=""):
            self.pane.set_cloudflare(None, None)
            self.window._error(summary, details)

        return bool(self.window.runner.run(tr("Controllo di Cloudflare"), job, done, failed, quiet=True))

    def login_cloudflare(self) -> bool:
        """The user's ``wrangler login`` run by the program, in the worker (since 1.10.1): wrangler opens the browser,
        the user signs in there; then the check again (the login and the plan). Cancelled from the pane; stopped
        after :data:`site_publish.LOGIN_TIMEOUT`. Nothing of what wrangler prints (the sign-in address, the account)
        is kept, logged or shown: only whether it worked."""
        status = self.pane.cf_status
        if status is None or status.state != "logged_out":
            self.window._warn(tr("Premi prima Controlla."))
            return False
        folder = self._site_folder()
        o = self.pane.cf_options()
        wrangler = site_publish.Wrangler(status.command or None)

        def job(progress):
            st = wrangler.login(progress)
            plan = (site_publish.plan(folder, o["project"], bucket=o["bucket"], data=o["data"],
                                      data_url=o["data_url"]) if folder is not None else None)
            return st, plan

        def done(result):
            self._logging_in = False
            st, plan = result
            if st.state == "ready":
                log.info(tr("Accesso a Cloudflare riuscito"))
            for line in (plan.lines() if plan is not None else []):
                log.info("Cloudflare: %s", line)
            self.pane.set_logging_in(False)
            self.pane.set_cloudflare(st, plan)

        def failed(summary, details=""):
            self._logging_in = False
            text = site_publish.scrub(summary.split(": ", 1)[-1] if summary else tr("errore"))
            log.warning(tr("Accesso a Cloudflare non completato: {0}", text))
            self.pane.set_logging_in(False, tr("accesso a Cloudflare non completato ({0})", text))

        self._logging_in = True
        self.pane.set_logging_in(True)
        log.info(tr("Accesso a Cloudflare: completa nel browser"))
        if not self.window.runner.run(tr("Accesso a Cloudflare"), job, done, failed, quiet=True):
            self._logging_in = False
            self.pane.set_logging_in(False)
            return False
        return True

    def _consent(self, plan) -> tuple[bool, bool]:
        """The explicit consent: the site becomes public; a second, red, one for true coordinates."""
        from PySide6.QtWidgets import QMessageBox

        yes, no = QMessageBox.StandardButton.Yes, QMessageBox.StandardButton.No
        where = tr("su Cloudflare Pages, progetto {0}", plan.project)
        if plan.data == "r2":
            where += " " + tr("e nel bucket R2 {0} (indirizzo pubblico)", plan.bucket)
        text = tr("Il sito diventa PUBBLICO: chiunque abbia l'indirizzo può aprirlo e scaricarne i file ({0}). Per "
                  "limitare l'accesso dopo, usa Cloudflare Access dalla dashboard (vedi la guida).", where)
        if plan.records:
            text += "\n\n" + tr("Diventano pubbliche anche le schede di {0} unità stratigrafiche, testi compresi: i "
                                 "nomi scritti dentro un testo non vengono cercati.", plan.records)
        if plan.people:
            text += "\n\n" + tr("Diventano pubblici i nomi delle persone delle schede e dei disegni (chi ha "
                                 "schedato, diretto, disegnato).")
        lines = page_texts(plan)
        if lines:
            text += "\n\n" + "\n".join(lines)
        lines = paradata_texts(plan) + build_problem_texts(plan)
        if lines:
            text += "\n\n" + "\n".join(lines)
        text += "\n\n" + tr("Pubblicare?")
        if message(self.window, "question", tr("Pubblica sul web"), text, buttons=yes | no, default=no) != yes:
            return False, False
        if plan.frame == "local":
            return True, False
        text = (f"<p style='color:{PALETTE['red']}'><b>" + tr("Questo sito contiene le coordinate VERE del rilievo.") +
                "</b></p><p>" + tr("Chiunque lo apra saprà dove si trova il sito archeologico. Confermi di volerle "
                                   "pubblicare?") + "</p>")
        ok = message(self.window, "warning", tr("Coordinate vere"), text, buttons=yes | no, default=no) == yes
        return True, ok

    def publish(self) -> bool:
        pane = self.pane
        plan = pane.cf_plan_obj
        status = pane.cf_status
        folder = self._site_folder()
        if folder is None or plan is None or status is None or status.state != "ready" or not plan.ok:
            self.window._warn(tr("Premi prima Controlla: il piano va visto prima di pubblicare."))
            return False
        public, coordinates = self._consent(plan)
        if not public or (plan.frame != "local" and not coordinates):
            log.info(tr("Pubblicazione non confermata: nulla è stato inviato"))
            return False
        o = pane.cf_options()
        doc = self.window.doc
        wrangler = site_publish.Wrangler(status.command or None)

        def job(progress):
            fresh = site_publish.plan(folder, o["project"], bucket=o["bucket"], data=o["data"],
                                      data_url=o["data_url"])  # what is on the disk now
            if fresh.frame != plan.frame or fresh.records > plan.records or (fresh.people and not plan.people) \
                    or fresh.paradata_digest != plan.paradata_digest \
                    or fresh.page_digest != plan.page_digest:  # any change of what the consent named
                raise site_publish.ConsentError(tr("Il sito è cambiato da quando è stato controllato: "
                                                  "controllalo di nuovo"))
            return site_publish.publish(fresh, public=public, coordinates=coordinates, wrangler=wrangler,
                                        progress=progress)

        def done(result):
            self._publishing = False
            for line in result.transcript:
                log.info("wrangler: %s", line)
            site_publish.record_published(doc, result)
            for note in result.unread:
                log.warning(tr("Non letto nella risposta di wrangler: {0}", note))
            for text in result.unread_output:  # whole, scrubbed: for the user to send to the developers
                log.warning("wrangler:\n%s", text)
            if result.address:
                log.info(tr("Sito pubblicato su {0}", result.address))
            else:
                log.warning(tr("Sito pubblicato; l'indirizzo è nella dashboard di Cloudflare o in {0} pages "
                               "project list: scrivilo nel passo 4", site_publish.typed_command(wrangler.command)))
            if doc.path:
                try:
                    doc.save()
                except Exception as exc:  # noqa: BLE001 - said in the log, the site is published anyway
                    log.error("Salvataggio non riuscito: %s", exc)
            else:
                self.window._dirty(True)
            pane.set_publishing(False)
            self.window.workspace.populate(doc)

        def failed(summary, details=""):
            self._publishing = False
            for line in wrangler.transcript:
                log.info("wrangler: %s", line)
            text = site_publish.scrub(summary.split(": ", 1)[-1] if summary else tr("errore"))
            pane.set_publishing(False, text)
            self.window._error(site_publish.scrub(summary), site_publish.scrub(details))

        self._publishing = True
        pane.set_publishing(True)
        if not self.window.runner.run(tr("Pubblicazione su Cloudflare"), job, done, failed):
            self._publishing = False
            pane.set_publishing(False)
            return False
        return True

    def set_address(self, text: str) -> bool:
        """The address typed in step 4 kept with the project."""
        doc = self.window.doc
        try:
            site_publish.set_address(doc, text)
        except ValueError:
            self.window._warn(tr("L'indirizzo del sito deve iniziare con https:// (per esempio "
                                 "https://nome.pages.dev)"))
            return False
        if doc.path:
            try:
                doc.save()
            except Exception as exc:  # noqa: BLE001 - said in the log
                log.error("Salvataggio non riuscito: %s", exc)
        else:
            self.window._dirty(True)
        self.pane.update_states()
        self.window.workspace.populate(doc)
        return True

    def cancel_publish(self) -> None:
        """Annulla in step 4: the publication, the login or the removal running."""
        if self._publishing or self._logging_in or self._removing:
            self.window.runner.cancel()

    def unpublish(self) -> bool:
        """The site removed from Cloudflare (since 1.10.2): what the program published from the site folder, as
        :func:`site_publish.removal_plan` says, confirmed in :class:`UnpublishDialog` (the name of the project
        typed), then :func:`site_publish.unpublish` in the worker. The publication kept with the project is
        forgotten once everything went."""
        pane = self.pane
        folder = pane.removable_folder()
        if folder is None:
            self.window._warn(tr("Nessuna pubblicazione registrata in questa cartella: il programma cancella solo "
                                 "quello che ha pubblicato lui."))
            return False
        removal = site_publish.removal_plan(folder)
        if not removal.ok:
            self.window._warn("; ".join(removal.problems))
            return False
        choice = ask_removal(self.window, removal)
        if choice is None:
            log.info(tr("Rimozione dal web non confermata: nulla è stato cancellato"))
            return False
        for line in site_publish.removal_plan(folder, choice).lines():
            log.info("Cloudflare: %s", line)
        status = pane.cf_status
        wrangler = site_publish.Wrangler(status.command if status is not None and status.command else None)
        doc = self.window.doc

        def job(progress):
            return site_publish.unpublish(folder, delete_bucket=choice, wrangler=wrangler, progress=progress)

        def done(result):
            self._removing = False
            for line in result.transcript:
                log.info("wrangler: %s", line)
            for line in result.lines():  # what was left or not found is a warning also when everything went
                plain = result.complete and not line.startswith(("note:", "failed:"))
                (log.info if plain else log.warning)("Cloudflare: %s", site_publish.scrub(line))
            missing = not_found_text(result)
            if result.complete:
                log.info(tr("Sito rimosso da Cloudflare; la cartella sul computer resta"))
                if site_publish.forget_published(doc):
                    if doc.path:
                        try:
                            doc.save()
                        except Exception as exc:  # noqa: BLE001 - said in the log
                            log.error("Salvataggio non riuscito: %s", exc)
                    else:
                        self.window._dirty(True)
                pane.set_removing(False)
            else:
                text = site_publish.scrub("; ".join(result.failures) or tr("non tutto è stato cancellato"))
                pane.set_removing(False, tr("non tutto è stato rimosso da Cloudflare ({0}); premi di nuovo Rimuovi "
                                            "dal web per continuare", text))
            self.window.workspace.populate(doc)
            if missing:  # not only in the log: the site may still be on the web, in another account
                self.window._warn(missing)

        def failed(summary, details=""):
            self._removing = False
            for line in wrangler.transcript:
                log.info("wrangler: %s", line)
            text = site_publish.scrub(summary.split(": ", 1)[-1] if summary else tr("errore"))
            pane.set_removing(False, text)
            self.window._error(site_publish.scrub(summary), site_publish.scrub(details))

        self._removing = True
        pane.set_removing(True)
        if not self.window.runner.run(tr("Rimozione da Cloudflare"), job, done, failed):
            self._removing = False
            pane.set_removing(False)
            return False
        return True

    # --------------------------------------------------------------- preview
    def start_preview(self) -> str | None:
        record = self.pane.record
        if record is None:
            return None
        folder = site.site_folder(self.window.doc, record)
        if not (folder / site.MANIFEST).exists():
            self.window._warn(tr("La cartella {0} non contiene più il sito: costruiscilo di nuovo.", folder))
            return None
        self.stop_preview()
        try:
            self.preview = site.Preview(folder).start()  # 127.0.0.1, a free port
        except OSError as exc:
            self.window._warn(tr("Il server dell'anteprima non è partito: {0}", exc))
            return None
        url = self.preview.url
        log.info(tr("Anteprima del sito web su {0}", url))
        self.pane.set_preview(url)
        self.open_browser()
        return url

    def open_browser(self) -> None:
        if self.preview is not None:
            QDesktopServices.openUrl(QUrl(self.preview.url))

    def stop_preview(self) -> None:
        """The server stopped, its port and its thread freed (closing the project or the window calls it too)."""
        preview, self.preview = self.preview, None
        if preview is not None:
            preview.stop()
            log.info(tr("Anteprima del sito web fermata"))
        self.pane.set_preview("")

    def open_folder(self) -> None:
        record = self.pane.record
        if record is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(site.site_folder(self.window.doc, record))))

    # --------------------------------------------------------------- the project
    def set_document(self, doc) -> None:
        if self.pane.document is not doc:
            self.stop_preview()
            self.pane.failure = ""
        self.pane.set_document(doc)

    def refresh(self) -> None:
        """Products built or removed: the chunks and the state of the site read again, the ticks kept."""
        pane, doc = self.pane, self.window.doc
        listed = [pane.chunks.item(i).data(Qt.ItemDataRole.UserRole) for i in range(pane.chunks.count())]
        if pane.document is not doc or len(listed) != len(doc.chunks) or \
                any(a is not b for a, b in zip(listed, doc.chunks)):
            self.set_document(doc)  # another project, a chunk added or removed: the list made again
            return
        pane.refresh_chunks()
        if pane.isVisible():
            pane.count_records()  # units drawn or removed meanwhile
        pane.read_record()

    def close(self) -> None:
        self.stop_preview()


__all__ = ["WebPane", "WebPublishing", "UnpublishDialog", "ask_removal", "removal_items", "not_found_text",
           "state_names", "product_names", "default_folder", "folder_problem", "plan_text", "paradata_texts",
           "page_texts", "page_text",
           "attachment_reasons", "build_problem_texts", "date_text", "issue_texts", "data_modes"]
