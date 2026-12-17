# Uno splat pulito, poi una mesh da presentare

Un reperto, un frammento o una piccola struttura fotografati tutto intorno: le foto mascherate con SAM 2.1 perché
conti solo l'oggetto, un Gaussian splat addestrato dal plugin *Spirula* sulle foto mascherate, lo splat portato nelle
coordinate del rilievo, una mesh ricavata dallo splat, alleggerita dal plugin *Mesh (MeshLab)* e aperta in Blender dal
plugin *Blender ed EMtools* per render e presentazioni.

## Che cosa ottieni

* maschere sulle foto, così che lo sfondo, il piatto girevole o le persone di passaggio restino fuori;
* uno splat (`splat.ply`) che, da ogni punto di vista vicino alle foto, somiglia alle foto, nelle coordinate del
  rilievo;
* una mesh dallo splat (PLY, OBJ, glTF, GLB o STL), decimata fino a un peso che un visualizzatore o una pagina web
  reggono;
* una scena di Blender con la mesh e, se vuoi, le camere allineate con dietro le loro foto.

## Che cosa serve

* I plugin **Spirula**, **Mesh (MeshLab)** e **Blender ed EMtools** ([Installare un plugin](../plugins/guides.md#install)).
* SAM 2.1 per le maschere: *Strumenti > Disegno > Segment Anything (SAM) > Installa / aggiorna SAM 2.1...* (si installa
  nel suo ambiente).
* Per Spirula: Spirula Studio (il plugin propone di installarlo) e una scheda grafica con Vulkan - i chip Apple,
  NVIDIA, AMD, Intel; i Mac Intel e i computer ARM con Windows o Linux non hanno una build di Spirula Studio
  ([Che cosa serve prima](../plugins/spirula.md#before)).
* Per Mesh (MeshLab): pymeshlab, che il plugin installa (circa 300 MB); non c'è per Windows su ARM.
* Blender 4.2 o successivo.

## I passi

### 1. Foto e maschere

*Flusso di lavoro > Foto e chunk > Aggiungi foto...* con le foto fatte tutto intorno all'oggetto. Poi *Strumenti > Foto
e maschere > Maschere delle foto > Maschere con SAM 2.1*: resta solo l'oggetto al centro di ogni foto, il resto è
mascherato in rosso
([Maschere](../gui/photos-markers.md#maschere), [Strumenti > Foto e maschere > Maschere delle
foto](../gui/menus.md#strumenti-foto-e-maschere-maschere-delle-foto)).
Scorri le foto: *Disegna la maschera sulla foto* aggiunge un'area mascherata, *Togli la maschera* ne restituisce una.
Nello stesso menu ci sono gli altri modi di farle: *Maschere dallo sfondo...*, *Maschere da un colore (fondale)...*,
*Maschere dal modello*, oppure *Importa maschere (immagini)...* fatte con un altro programma.

Su un sito invece che su un oggetto, maschera a mano le persone, i mezzi e i teli che si muovono fra una foto e
l'altra: lasciano fantasmi in uno splat ([Le foto](../plugins/spirula.md#photos)).

### 2. Allineare e densificare

*Flusso di lavoro > Allinea foto...*, poi *Costruisci nuvola densa...*: gli splat partono dai suoi punti
([Elaborazione](../gui/processing.md)). Le parti mascherate non si usano per allineare né nelle mappe di profondità.
Barre di scala o marker danno i metri quando l'oggetto non ha coordinate
([Barre di scala](../gui/photos-markers.md#barre-di-scala)).

### 3. Addestrare lo splat con le maschere

*Plugin > Spirula > Addestra Gaussian splatting...* ([Addestrare](../plugins/spirula.md#train)):

* *Preset*: *centered-object* per un oggetto fotografato tutto intorno di cui lo sfondo non interessa; *3dgs* per
  una scena; *in-the-wild* quando la luce cambia fra le foto;
* *Usa le maschere delle foto* spuntato (il predefinito): le parti mascherate restano fuori dall'addestramento
  ([Punti di partenza e maschere](../plugins/spirula.md#seed));
* *Punti di partenza*: *nuvola densa del chunk*;
* *Qualita' (iterazioni)*: *low* per un primo sguardo, poi *medium* o *high*.

Lo splat diventa il prodotto *splat* del chunk.

### 4. Guardarlo ed esportarlo

*Plugin > Spirula > Apri lo splat in Spirula Studio*. *File > Esporta > Dai plugin > Splat (PLY 3D Gaussian
Splatting)...* lo
scrive nelle coordinate del rilievo, per altri visualizzatori di splat ([Guardare lo splat](../plugins/spirula.md#view)).

### 5. Una mesh dallo splat

Per una mesh, addestra un'altra volta con il preset *meshing*, poi *Plugin > Spirula > Mesh dallo splat...*: i formati,
il *Colore* (*per vertice*, *texture (OBJ, glTF, GLB)* o *nessuno*) ([Mesh dallo splat](../plugins/spirula.md#mesh)).
Il PLY resta fra le versioni del modello come *Mesh dallo splat (Spirula, ...)*: nell'*Area di lavoro*, sotto il
modello 3D, tasto destro, *Rendi attiva (la usano gli altri strumenti)*. Da qui in poi gli altri strumenti lavorano
su quella.

### 6. Alleggerirla con MeshLab

*Plugin > Mesh (MeshLab) > Pannello Mesh (MeshLab)* ([Il pannello](../plugins/mesh-tools.md#program)):

1. *Misura*: chiusa o aperta, parti separate, difetti ([Misura](../plugins/mesh-tools.md#measure));
2. *Ripara la topologia...* quando la misura mostra difetti ([Ripara la topologia](../plugins/mesh-tools.md#repair));
3. *Decima...* fino a un numero di facce: i bordi restano dove sono, e la texture, se c'è, si conserva
   ([Decima](../plugins/mesh-tools.md#decimate)).

Ogni risultato è una nuova versione del modello; quella di prima resta fra le versioni
([Versioni](../plugins/mesh-tools.md#versions)). Tieni attiva quella decimata.

### 7. In Blender

*Plugin > Blender ed EMtools > Pannello Blender ed EMtools*. Spunta *Camere e foto* se vuoi le camere allineate con
le loro foto raddrizzate, poi *Apri in Blender (aggiornato dal vivo)* ([Apri in Blender](../plugins/blender-em.md#blender)).
Senza un em.json il plugin chiede una volta la cartella del progetto ([Il progetto EM](../plugins/blender-em.md#project)).
Il rilievo scritto è il modello attivo del chunk, con la sua texture quando ce l'ha: in Blender sta nella collezione
**PPG Rilievo**, le camere in **PPG Camere** ([Camere e foto](../plugins/blender-em.md#cameras)). Con l'*Aggiornamento
dal vivo* acceso, una nuova versione resa attiva nel programma arriva in Blender da sola
([Aggiornamento dal vivo](../plugins/blender-em.md#live)).

## Alla fine

* le maschere delle foto, nel progetto;
* `splat.ply` nella cartella dell'addestramento, e la sua esportazione nelle coordinate del rilievo;
* la mesh dallo splat e la sua versione decimata, fra le versioni del modello;
* la cartella del progetto EM (`RB/<chunk>/<chunk>.glb`, le foto raddrizzate, `ppg_scene.json`) e una scena di
  Blender su di essa.

## Attenzione, e quanto ci vuole

* **Uno splat non è un rilievo**: misure, sezioni e volumi vengono dalla nuvola densa e dal modello del programma, non
  dallo splat ([Limiti](../plugins/spirula.md#limits)).
* **Tempo**: su un Apple M4 Pro, 57 foto da drone di 9 megapixel, dimezzate, in qualità *low* hanno preso 13 minuti;
  *high* e *ultra* prendono ore ([Leggere i risultati](../plugins/spirula.md#reading)).
* **SAM 2.1 tiene l'oggetto al centro** di ogni foto: controlla le foto in cui l'oggetto è vicino al bordo, e
  correggile a mano.
* **Rimagliare o chiudere i buchi** fa facce senza coordinate di texture: il risultato tiene i colori dei vertici.
  Decimazione, levigatura e riparazione conservano la texture ([Il modello](../plugins/mesh-tools.md#model)).
* **La mesh dallo splat** si rompe in grandi triangoli piatti dove poche foto vedono la superficie.
