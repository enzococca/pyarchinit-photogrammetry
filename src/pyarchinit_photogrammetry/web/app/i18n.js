// The words of the page in its two languages. The titles of the layers and of the attributes come from site.json.

export const WORDS = {
  it: {
    layers: 'Livelli', measure: 'Misura', distance: 'Distanza', area: 'Area', stop: 'Fine',
    info: 'Informazioni', hint: 'Un clic sulla pianta: coordinate, quota e attributi.',
    measureHint: 'Clic per ogni vertice, doppio clic per chiudere.',
    x: 'X (m)', y: 'Y (m)', height: 'Quota (m)', noHeight: 'nessuna',
    length: 'Lunghezza', surface: 'Superficie', perimeter: 'Perimetro',
    local: 'Coordinate locali: origine al centro del rilievo, quote relative.',
    crs: 'Sistema di riferimento', loading: 'Caricamento…',
    failed: 'La pagina non ha potuto leggere i dati del rilievo.',
    noRanges: 'Questo server non dà i file a pezzi (richieste HTTP Range): le immagini e le quote sono '
      + 'scaricate per intero, e la pagina è più lenta.',
    noRangesLeft: 'Troppo grandi per essere scaricati per intero, questi livelli non sono mostrati. '
      + 'Serve un server che risponda alle richieste Range:',
    made: 'Fatto con', language: 'English', fit: 'Tutto il rilievo',
    clear: 'Cancella', plan: 'Pianta', model3d: 'Modello 3D', home: 'Vista iniziale', firstPage: 'Pagina iniziale', model: 'Modello',
    hint3d: 'Un clic sul modello o sulla nuvola: coordinate e quota del punto. Trascinare per ruotare, tasto destro o due dita '
      + 'per spostare, rotella per avvicinarsi.',
    measureHint3d: 'Clic sul modello per ogni vertice, doppio clic o Fine per chiudere, Esc per annullare.',
    length3d: 'Lunghezza 3D', planLength: 'Lunghezza in pianta', rise: 'Dislivello (ultimo − primo)',
    area3d: 'Superficie 3D', planArea: 'Superficie in pianta',
    failed3d: 'Il modello 3D non può essere mostrato: il browser non ha WebGL o i dati non sono leggibili.',
    sections: 'Sezioni', section: 'Sezione', elevation: 'Prospetto', noSections: 'Nessuna sezione a questa data.',
    hintSection: 'Un clic sulla sezione: posizione lungo la traccia (u), quota o altezza (v) e attributi.',
    measureHintSection: 'Clic per ogni vertice sul piano della sezione, doppio clic per chiudere.',
    u: 'u lungo la traccia (m)', v: 'v (m)', vHeight: 'v = quota', showOnPlan: 'Mostra in pianta',
    drawingSvg: 'Disegno (SVG)', downloadCloud: 'Scarica la nuvola (COPC)', dates: 'Date',
    nothingThisDate: 'Niente a questa data.',
    record: 'Scheda', relations: 'Rapporti stratigrafici', noRecord: 'Nessuna scheda per questa unità.',
    hypothesis: 'Ipotesi ricostruttiva (non misurata)',
    about: 'circa', approximate: 'Volume approssimato: i solidi si sovrappongono, o non è stato controllato.',
    volumes: 'Volumi delle US', noGroup: 'Senza gruppo', volumesFailed: 'Volumi delle US non leggibili.',
    layerStyle: 'Opacità e stile', opacity: 'Opacità', colour: 'Colore', lineWidth: 'Spessore delle linee',
    pointSize: 'Dimensione dei punti', fill: 'Riempimento', fillOpacity: 'Opacità del riempimento', reset: 'Ripristina',
    layersFailed: 'Questi livelli non sono stati letti (il server non li ha dati):',
    attachment: 'Allegato', attachments: 'Allegati', paradata: 'Paradati',
    restingOn: 'Ipotesi che si basano su questo documento', notInPyArchInit: 'non ancora in PyArchInit',
    licence: 'Licenza', kind_document: 'Documento', kind_extractor: 'Estrattore', kind_combiner: 'Combinatore',
    kind_property: 'Proprietà', openWide: 'Apri lo schema', close: 'Chiudi',
    attachmentOne: 'allegato', attachmentMany: 'allegati', video: 'Video', file: 'File',
    openOriginal: 'Apri il file originale', previous: 'Precedente', next: 'Successivo', seenAbove: 'già sopra',
    videoNotPlayed: 'Questo browser non riproduce il video: apri il file originale.', alsoHere: 'In questo punto anche:',
    remains: 'Resti', reconstruction: 'Ricostruzione', both: 'Entrambi', volumesOnly: 'Volumi',
    phaseAll: 'tutte', phaseOne: 'una alla volta', phases: 'Fasi',
    elements: 'Elementi', hypotheses: 'Ipotesi', part: 'parte', parts: 'parti', hide: 'Nascondi', show: 'Mostra',
    inSurvey: 'È nel rilievo: si vede con il modello 3D e non si nasconde da sola.',
    inSurveyMany: 'Le unità misurate si vedono nel rilievo: non si nascondono una per una.',
    onlyThis: 'Solo questo', showAll: 'Mostra tutto', hiddenOne: 'nascosto', hiddenMany: 'nascosti',
  },
  en: {
    layers: 'Layers', measure: 'Measure', distance: 'Distance', area: 'Area', stop: 'Done',
    info: 'Information', hint: 'Click the plan: coordinates, height and attributes.',
    measureHint: 'Click for each vertex, double click to end.',
    x: 'X (m)', y: 'Y (m)', height: 'Height (m)', noHeight: 'none',
    length: 'Length', surface: 'Surface', perimeter: 'Perimeter',
    local: 'Local coordinates: origin at the centre of the survey, relative heights.',
    crs: 'Reference system', loading: 'Loading…',
    failed: 'The page could not read the data of the survey.',
    noRanges: 'This host does not serve files by parts (HTTP range requests): the pictures and the heights '
      + 'are downloaded whole, and the page is slower.',
    noRangesLeft: 'Too large to be downloaded whole, these layers are not shown. '
      + 'A host that answers range requests is needed:',
    made: 'Made with', language: 'Italiano', fit: 'Whole survey',
    clear: 'Clear', plan: 'Plan', model3d: '3D model', home: 'Home view', firstPage: 'Home page', model: 'Model',
    hint3d: 'Click the model or the cloud: coordinates and height of the point. Drag to rotate, right button or two fingers '
      + 'to pan, wheel to zoom.',
    measureHint3d: 'Click the model for each vertex, double click or Done to end, Esc to cancel.',
    length3d: '3D length', planLength: 'Plan length', rise: 'Height difference (last − first)',
    area3d: '3D area', planArea: 'Plan area',
    failed3d: 'The 3D model cannot be shown: the browser has no WebGL or the data cannot be read.',
    sections: 'Sections', section: 'Section', elevation: 'Elevation', noSections: 'No section at this date.',
    hintSection: 'Click the section: position along the trace (u), height (v) and attributes.',
    measureHintSection: 'Click for each vertex on the plane of the section, double click to end.',
    u: 'u along the trace (m)', v: 'v (m)', vHeight: 'v = height', showOnPlan: 'Show on the plan',
    drawingSvg: 'Drawing (SVG)', downloadCloud: 'Download the cloud (COPC)', dates: 'Dates',
    nothingThisDate: 'Nothing at this date.',
    record: 'Record', relations: 'Stratigraphic relations', noRecord: 'No record for this unit.',
    hypothesis: 'Reconstructive hypothesis (not measured)',
    about: 'about', approximate: 'Approximate volume: the solids overlap, or this was not checked.',
    volumes: 'Unit volumes', noGroup: 'No group', volumesFailed: 'Unit volumes not readable.',
    layerStyle: 'Opacity and style', opacity: 'Opacity', colour: 'Colour', lineWidth: 'Line width',
    pointSize: 'Point size', fill: 'Fill', fillOpacity: 'Fill opacity', reset: 'Reset',
    layersFailed: 'These layers could not be read (the host did not give them):',
    attachment: 'Attachment', attachments: 'Attachments', paradata: 'Paradata',
    restingOn: 'Hypotheses resting on this document', notInPyArchInit: 'not yet in PyArchInit',
    licence: 'Licence', kind_document: 'Document', kind_extractor: 'Extractor', kind_combiner: 'Combiner',
    kind_property: 'Property', openWide: 'Open the diagram', close: 'Close',
    attachmentOne: 'attachment', attachmentMany: 'attachments', video: 'Video', file: 'File',
    openOriginal: 'Open the original file', previous: 'Previous', next: 'Next', seenAbove: 'already above',
    videoNotPlayed: 'This browser does not play the video: open the original file.', alsoHere: 'Also at this point:',
    remains: 'Remains', reconstruction: 'Reconstruction', both: 'Both', volumesOnly: 'Volumes',
    phaseAll: 'all', phaseOne: 'one at a time', phases: 'Phases',
    elements: 'Elements', hypotheses: 'Hypotheses', part: 'part', parts: 'parts', hide: 'Hide', show: 'Show',
    inSurvey: 'It is in the survey: the 3D model shows it, and it cannot be hidden alone.',
    inSurveyMany: 'The measured units are seen in the survey: they cannot be hidden one by one.',
    onlyThis: 'Only this', showAll: 'Show all', hiddenOne: 'hidden', hiddenMany: 'hidden',
  },
};

// Whether ``value`` is a text given in both languages: an object of ``it`` and ``en`` only.
export function isWords(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return false;
  const keys = Object.keys(value);
  return keys.length > 0 && keys.every((k) => k === 'it' || k === 'en');
}

// A title written as {it: ..., en: ...} (or as plain text) in the language asked for.
export function pick(title, language) {
  if (title === null || title === undefined) return '';
  if (typeof title === 'string') return title;
  return title[language] || title.it || title.en || Object.values(title)[0] || '';
}
