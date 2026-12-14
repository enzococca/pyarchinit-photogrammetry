# pyarchinit-photogrammetry

Fotogrammetria open source per l'archeologia e il BIM dei beni culturali, integrata con
[PyArchInit](https://github.com/pyarchinit/pyarchinit).

Dalle foto a nuvole di punti, modelli, DEM e ortofoto georeferenziati, con gli strumenti che servono
in uno scavo: target codificati e punti di controllo, sezioni e piante, curve di livello e volumi,
unità stratigrafiche e quote con i campi di PyArchInit, profili ceramici, classi dei punti, Segment
Anything 2.1, esportazione IFC. Un'applicazione desktop, una riga di comando (`ppg`) e una libreria
Python sullo stesso motore, che gira sulla CPU (anche Apple Silicon). Codice sorgente GPL-2.0-or-later; le applicazioni
per macOS e Windows e i wheel del nucleo nativo GPL-3.0-or-later ([licenza](#licence)).

[:material-heart: Sostieni il progetto su PayPal](https://paypal.me/enzococca){ .md-button }

<div class="grid cards" markdown>

-   :material-download: **[Installazione](install.md)**

    L'applicazione per macOS e Windows, oppure `pip install` su macOS, Windows e Linux (x86-64 e
    ARM).

-   :material-school: **[Tutorial](tutorials/index.md)**

    Passo per passo, con il progetto dimostrativo e con le foto vere di un tell.

-   :material-monitor: **[Interfaccia](gui/index.md)**

    Menu, pannelli e strumenti della finestra (in inglese).

-   :material-language-python: **[API Python](api.md)**

    Documenti, chunk e flusso di lavoro negli script, anche dentro la finestra (*Console Python*).

-   :material-database: **[PyArchInit](pyarchinit.md)**

    Ortofoto, DEM, modelli, US, quote e sezioni in un database PyArchInit.

-   :material-puzzle-outline: **[Plugin](plugins.md)**

    Azioni di menu, comandi e formati di esportazione aggiunti; il
    [repository dei plugin](https://github.com/enzococca/pyarchinit-photogrammetry-plugins).

-   :material-book-open-variant: **[Guide ai plugin](plugins/guides.md)**

    Passo per passo per archeologi: i dati, i dialoghi e i risultati di ogni plugin, a cominciare dalla
    geoarcheologia (sondaggi, superfici di contatto, sezioni, un modello 3D delle unità).

-   :material-transit-connection-variant: **[Flussi di lavoro](workflows/index.md)**

    Il programma e i suoi plugin insieme, passo per passo, dalle foto al risultato.

</div>

![La vista del DEM con le US da PyArchInit, curve di livello e una sezione](img/gui-layers.png)

## Cosa fa

* **Ricostruzione**: allineamento (COLMAP), mappe di profondità (CPU, PatchMatch in Rust, oppure
  COLMAP/OpenMVS), nuvola densa con confidenza, modello (Poisson, campo di altezze o fusione delle
  mappe di profondità), texture, DEM e ortofoto (ortofoto vera, senza cuciture, con patch, a piena
  risoluzione anche su tell grandi).
* **Georeferenziazione**: target ArUco/AprilTag e cerchi codificati di Metashape (stessi numeri) trovati da soli, punti di controllo e di verifica,
  barre di scala, ottimizzazione delle camere sui punti di controllo, rapporto con gli errori.
* **Archeologia**: sezioni e piante in scala (SVG/DXF), curve di livello, volumi di scavo e riporto,
  visualizzazioni del rilievo (sky-view factor, openness, multi-hillshade), un [TIN con linee di
  rottura](tin.md), US e quote disegnate sull'ortofoto e sui prospetti, proposte di US e rapporti, colori Munsell, profili ceramici dal piatto rotante,
  pietre ed elementi con SAM.
* **Scambio**: PyArchInit (SQLite/SpatiaLite e PostgreSQL/PostGIS), QGIS dal vivo, QField, IFC 4,
  scene I3S, COPC, 3D Tiles, glTF; importazione di progetti Metashape, WebODM e Photo3D.
* **[Assistente](gui/assistant.md)**: domande sul progetto e sul programma, e script eseguiti con un clic e annullati
  in un solo passo - un modello locale di base, Claude o OpenAI senza che niente di privato esca dal computer.

## Stato

Versione 1.7: applicazione desktop, riga di comando e libreria. Sorgenti, segnalazioni e versioni
sono su [GitHub](https://github.com/enzococca/pyarchinit-photogrammetry); il piano delle prossime
versioni è nella [roadmap](roadmap.md).

## Licenza { #licence }

Il codice sorgente è distribuito con la licenza GNU GPL versione 2 o successiva (GPL-2.0-or-later),
come PyArchInit. Le applicazioni costruite da esso (i pacchetti per macOS e Windows) e i wheel del
nucleo nativo (`pyarchinit-photogrammetry-core`) sono distribuiti con la licenza GNU GPL versione 3
o successiva (GPL-3.0-or-later), perché includono componenti con la licenza Apache 2.0 (OpenCV nelle
applicazioni, alcuni crate Rust del nucleo nativo), compatibile con la versione 3 della GPL ma non
con la versione 2.
