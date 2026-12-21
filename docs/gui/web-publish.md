# Publishing the web site of a survey

The pane **Publish on the web** builds the site of a survey as a folder (see
[Exports and reports](exports.md#web-site-publish-on-the-web)). Its step 4, **Publish**, puts that folder on
**Cloudflare** for free with your own Cloudflare account; the folder can also go to any other static hosting by hand
(at the end of this page).

**Video** - *From the survey to a reconstruction on the web* (1:36)

<video controls preload="none" playsinline poster="https://ppg-video.pyarchinit.com/cross-reconstruction-web.jpg" src="https://ppg-video.pyarchinit.com/cross-reconstruction-web.mp4" width="100%"></video>

The program never asks for, reads or keeps a password, a token or a key: it runs **wrangler**, the command line of
Cloudflare, which you install and log in to yourself. It reads only what wrangler answers, and what it shows or keeps of
it is cleaned of anything that looks like a token, an account id or an e-mail address. The project keeps only the
address of the site, the name of the Cloudflare project and of the bucket, and the date.

## What is free (read on Cloudflare's documentation on 14 November 2026)

| Service | Free plan | Source |
|---|---|---|
| **Pages**: files per site | 20,000 (100,000 on paid plans) | [Pages limits](https://developers.cloudflare.com/pages/platform/limits/) |
| **Pages**: size of one file | 25 MiB | same page |
| **Pages**: requests and traffic of a static site | free and unlimited | [Pages pricing](https://developers.cloudflare.com/pages/functions/pricing/) |
| **Pages**: projects per account | 100 | Pages limits |
| **Pages**: range requests | answered with the whole file (`200`), not by parts | [Serving Pages](https://developers.cloudflare.com/pages/configuration/serving-pages/) |
| **R2**: storage | 10 GB-month a month (Standard storage) | [R2 pricing](https://developers.cloudflare.com/r2/pricing/) |
| **R2**: writes (Class A: upload, list, CORS rule) | 1 million a month | same page |
| **R2**: reads (Class B: download, head) | 10 million a month | same page |
| **R2**: traffic out (egress) | free | same page |
| **R2**: one upload with wrangler | up to 315 MB | [Upload objects](https://developers.cloudflare.com/r2/objects/upload-objects/) |
| **R2**: public `r2.dev` address | rate-limited, "for development purposes" only; no cache, no Access | [Public buckets](https://developers.cloudflare.com/r2/buckets/public-buckets/) |

R2 must be turned on once for the account ("R2 subscription", a checkout in the dashboard); the R2 pages do not say
whether a payment method is asked when the use stays within the free tier: expect the dashboard to ask for one.
Workers static assets have the same file limits as Pages (20,000 files, 25 MiB a file); Pages is not deprecated and
`wrangler pages deploy` publishes a folder without any configuration file, so the program uses Pages.

A single file above 315 MB cannot go to R2 with wrangler: on a large drone survey it is the orthophoto. Build the site
again with a coarser orthophoto - **Orthophoto resolution** among the advanced options of the pane, or
`ppg web build ... --ortho-resolution 0.022` - which averages a whole number of pixels (2.2 cm from 1.1 cm: four
times smaller); the 3D model and the DEM keep their detail.

**Where the files go.** With **Automatic** (the default) the whole site goes to Pages when every file is within
25 MiB and there are at most 20,000 files - a normal trench with the default size of 500 MB usually is. Otherwise the
page (`index.html`, `site.json`, `app/`, and the files of the [first page](#the-first-page-of-the-site)) goes to Pages
and the folder `data/` (orthophoto, DEM, model, cloud) to an
**R2 bucket**, which serves files by parts: the viewer reads large rasters a piece at a time. On Pages alone the
viewer takes each raster whole (up to 50 MB a file, the viewer's own limit): it works, it is only slower to open.

## The first time, step by step

1. **A Cloudflare account**: sign up for free at <https://dash.cloudflare.com/sign-up>.
2. **Node.js**: install it from <https://nodejs.org> (the LTS version).
3. **wrangler**: in a terminal (*Terminal* on macOS, *PowerShell* on Windows):

        npm install -g wrangler

   The program never installs it by itself. It looks for `wrangler` on the PATH and in the usual folders of Node
   (Homebrew, `~/.npm-global/bin`, nvm, Volta), then for `npx --no wrangler` (which never downloads anything).
4. **Log in**, once. Since 1.10.1 the simplest way is the program itself: press **Check** in step 4 and, when it says
   wrangler is not logged in, press **Log in to Cloudflare** (below). Or in the same terminal:

        wrangler login

   When wrangler is not installed but `npx` finds it (it sits only in the cache of npx), `wrangler` alone answers
   *command not found*: type `npx wrangler login` instead. The pane and `ppg web publish cloudflare` name the command
   as you can type it, from the one they found. The browser opens on Cloudflare: allow wrangler. The credentials stay
   with wrangler; the program never sees them.
5. In the program: build the site (steps 1-2 of the pane), then in step 4 write the **Pages project** name
   (lowercase letters, digits, dashes; the site will be at `https://<name>.pages.dev`; Cloudflare adds a suffix when
   the name is taken, and the pane shows the address it gives).
6. Press **Check**: the pane finds wrangler, sees whether you are logged in (`wrangler whoami`) and shows the **plan**:
   how many files and MB go to Pages and to R2, each free limit with *within* or *over*, what becomes public, the
   warnings (in amber) and what stops the publication (in red). Nothing is sent.
7. Press **Publish...**: a message says that the site becomes **public** - anyone with the address can open it and
   download its files - and asks for confirmation. A site built with **Real coordinates** asks a second time, in red:
   it tells anyone where the site is. Without both answers nothing is sent.
8. The publication runs in the background with *Cancel*; the commands of wrangler and their answers go to the Log pane.
   At the end the pane and the Workspace (**Web site**) show the address, with **Open in the browser** and **Copy the
   address**; the address is kept with the project. The address is read from wrangler's answers, never guessed: when
   they do not say it, the pane says so, the answers go whole (cleaned) to the Log pane - send them to us - and you
   write the address (from the dashboard, *Workers & Pages*, or `wrangler pages project list`) in the field below.

**Log in to Cloudflare** (since 1.10.1). When the check says wrangler is not logged in, step 4 shows this button: the
program runs your own `wrangler login` (the same command a terminal would run), wrangler opens the browser, you sign
in there, and when wrangler ends the program checks again by itself (the login and the plan). Meanwhile the step says
*complete it in the browser*; **Cancel** stops wrangler, and after 10 minutes without an answer it stops by itself.
Nothing of what wrangler prints - the sign-in address, the account - is kept, written to the Log pane or shown: only
whether it worked. The program never reads wrangler's files.

**A terminal from the program** (since 1.10.1): *Tools > Automation > Open a terminal* opens the terminal of your
system in the folder of the project with `ppg`, `npx` and `wrangler` reachable ([Tools](menus.md#tools)).

**Started from the application** (Finder, Start menu) wrangler has no folder of its own to work in: since 1.10.1 the
program gives it a cache folder of yours in the temporary directory (`WRANGLER_CACHE_DIR`, unless you set one), so
commands such as `pages project list` no longer end with *Missing file or directory: /.wrangler/cache*. When a command
fails, the message starts from wrangler's `[ERROR]` line.

**"Not logged in" right after a login that worked**: a folder `~/.wrangler` holding only `cache` or `logs` was
made by running wrangler with the home folder as working folder, and wrangler now takes it for its configuration
and finds no login there. Delete that folder and press **Check** again: the login is kept elsewhere. Since 1.10.1
the pane and the error messages name the folder when they find it (they only check that it exists).

Publishing again sends only what changed: Pages skips the files it already has, and the program remembers the files
sent to R2 (`.ppg-publish.json` in the site folder, never published) so that it sends only new or changed ones and
deletes those no longer in the site. A connection lost for a moment does not end the publication: the file is tried
again after 5, 20, 60 and 120 seconds, and if it still fails, publishing again goes on from the files already sent. When
the site is built again after a publication, step 4 says *to redo*.

## When the data go to R2

The pane asks for a **bucket** name (3-63 lowercase letters, digits, dashes). Use a bucket for this site alone: the
program writes its CORS rule (GET and HEAD with the `Range` header from the page's address), replacing any other. It
creates the bucket when it is not there, uploads each data file with its content type and a cache of one hour, and
turns on the bucket's public **r2.dev** address, which the published copy of `site.json` uses (the folder on your
disk stays as it was built). Everything in that bucket becomes public.

The r2.dev address is meant for trying: for a site that stays online, connect a **custom domain** to the bucket in the
dashboard (*R2 > the bucket > Settings > Custom Domains*; the domain must be on Cloudflare) and write its `https://`
address in **Address of the data**: the program then leaves r2.dev alone.

Not every data file goes to the bucket. The files the page reads whole as text - the GeoJSON of the units, the
drawings and the sections, the records (`records.json`), the tables and pages of the plugins - stay on Pages when each
is within its 25 MiB: Pages compresses them (a 5.7 MB GeoJSON of stones and contours travels as about 1 MB) and does
not limit the rate of their requests, while the r2.dev address does (that same file took from 8 to 37 seconds). Only
the rasters (read by parts), the pictures of the plugins' tables, the 3D model and the point cloud (a tileset with all
its tiles) go to R2; the published
`site.json` points to each file where it is. A file an earlier publication sent to the bucket and that now stays on
Pages is deleted from the bucket at the next publication.

The page itself does not wait for the drawings: the plan, the rasters and the list of the layers come first, and a
layer whose drawings are still on their way says *Loading…* in its row until they arrive. A layer whose file cannot
be read is named in the notice above the list; the rest of the page works.

## The first page of the site

Since 2.5.0 the site can open on a page that presents the project: what the site is, who is responsible for it and what
can be seen. The map and the 3D are one click away. Without this page the site opens on the map, as before.

**What the visitor sees.** The address of the site opens the page. From top to bottom: the logo, the links to the
sections and to the other language; a large image; the title, the subtitle and the description, with the buttons *Open
the map* and *Open the 3D*; **Explore**, with the map, the 3D model, the elevations and sections, and the
reconstructions; **The surveys**, with their dates; **People**; at the bottom the logos of the institutions, the
licence, how to cite the site and the contacts. Only what the site has and what you filled in is there: a section left
empty does not appear. On the map and in the 3D, the link *Home page* at the top goes back to the page.

![The first page of a published site: large image, title and buttons, Explore, the surveys with their dates, people, logos and contacts](../img/gui/web-site-page.png){ width=640 }

### Making the page

1. In the pane **Publish on the web**, step 1, press **First page...**. The line beside the button says whether the
   page is on and how many people are on it.
2. **Texts**: title, subtitle, description, licence and how to cite. In the description an empty line starts a new
   paragraph. With no title the page takes that of the site.

    ![The window First page of the site, tab Texts: title, subtitle, description, licence and how to cite in Italian and English](../img/gui/web-page-texts.png){ width=640 }

3. **Images and colours**: the large image, the logo, the background (*Light* or *Warm*), one colour for the buttons and
   the titles, and the pictures of *Explore* ([below](#the-images)). The sample beside the colour shows how a button will
   look; a colour too light to be read is darkened.

    ![The tab Images and colours: large image, logo, background and colour, the four pictures of Explore](../img/gui/web-page-images.png){ width=640 }

4. **Surveys**: the date of each survey and a line of text ([below](#the-dates-of-the-surveys)).
5. **People**: press **Add**, then write name, role, institution and, if you want, a link and a photograph. Without a
   photograph the page shows the initials. *Up* and *Down* change the order. A person without a name does not appear.
6. **Logos and contacts**: the logos of institutions and funders, with name and link, and the text of the contacts. An
   e-mail address or an `https://` address written in the contacts, in the licence or in how to cite becomes a link.
7. Press **Preview**: the page opens in the browser as it will be. Only your computer sees it, until you close the
   window. The buttons to the map and the 3D work only in the site itself. What had to be left out is said at the bottom
   of the window.
8. Press **OK**. The page is kept in the project, and the project is saved, with any other change not saved yet.
   Nothing is online yet.
9. Press **Build the site** (step 2), look at the whole site with **Start the preview** (step 3), then **Check** and
   **Publish...** (step 4), as [for any site](#the-first-time-step-by-step).

**The box The site opens on this page**, at the top of the window, turns the page on and off. It turns on by itself the
first time you write a text or choose an image. If you turn it off yourself it stays off, and what you wrote stays in
the project. To take the page off a site already online, turn the box off, press OK, then build and publish again. The
copies published before can still be opened, each at its own address, with the names and the photographs they had: see
[After a change](#after-a-change).

**Languages.** The window has a column for each language ticked in step 1 of the pane. A box left empty in one language
shows the text of the other. With both languages the address opens the Italian page, and the link *English* leads to
the other one. The names of the chunks, of the people and of the institutions are the same in both.

**Links** of people and logos must start with `https://` or `mailto:`. Any other is marked in red and left out of the
page.

**Cancel** (or Esc) asks before throwing away what you changed. **If the project cannot be saved**, a message says why:
the page is in the open project but not on the disk, so save the project again before closing it.

### The images

Use JPEG, PNG or WebP files. The program makes a copy for the page without the hidden data of the photograph (position,
camera) and keeps it beside the project; your file is not touched. A project never saved asks to be saved first.

- **The large image** is a wide band across the whole window, so its top and bottom may be cut: choose a wide picture.
  If it shows a reconstruction, tick **It is a reconstruction hypothesis**: the page writes under the image that it is
  not the present state.
- **The pictures of Explore.** Without one of yours, the map takes the orthophoto and the elevations take the first
  elevation or section, from the latest survey: the one with the latest date on the page. The 3D takes a view of the
  model, else of the point cloud or of the volumes, and the reconstructions a view of them on the model, both drawn by
  the program from the south-east: give your own for another side. In the preview, the pictures taken from the survey appear
  only after the site has been built once.
- **Use the 3D view** takes what the 3D view shows at that moment. Before opening the window, open the **Model** tab
  and turn the model as you want it. The cameras, the markers, the scale bars and the region are left out of the
  picture; the view itself does not change.
- **Two different views**, for instance one for the large image and one for *3D model*: take the first and press OK;
  turn the model; press **First page...** again and take the second.

**Images refused.** An **SVG** is never published, because it can hold programs: save it as PNG and use that. An image
that is **too large** (over 89 megapixels) must be reduced first. The message says which file and why. If an image is
missing when the site is built, the page goes out without it and the Log pane says so.

### The dates of the surveys

Each line of the tab **Surveys** is a chunk of the project. Its date is the one set on the chunk, otherwise the earliest
of its photographs. It follows the chunk until you type another: the year, or the year and the month, are enough
(`2025`, `2025-06`, `2025-06-12`). A date in red is not valid: until you correct it the page shows no date for that
survey, not even that of the chunk. The preview and the build say so.

![The tab Surveys: a date and a line of text for each survey](../img/gui/web-page-surveys.png){ width=640 }

**The dates you see there become public**, even if you typed none of them and even if *One date at a time* is off. To
keep one off the page, **clear it**. The page shows only the surveys ticked in step 1 of the pane, in order of date.

### What becomes public with the page

The names, the photographs, the contacts and the dates on the page, and the texts exactly as you wrote them. Two things
to remember:

- a place named in a text is public too, even when the site is built in the **Local frame**;
- the box **Names of people** has nothing to do with this page: it is for the records and the drawings. The people you
  write here are always published. Ask them first.

**Check** lists all this: the names one by one, how many photographs of people, whether there are contacts, how many
surveys with their date. **Publish...** says it again before asking you to confirm. If the page is built again with any
change after **Check**, the publication stops and asks for a new check.

### After a change

When you change the page, or the date of a chunk shown on it, step 2 says *to redo*, with *first page* among the
changes. The site online stays as it was until you build and publish again.

**Names, photographs and contacts taken off the page.** Publishing again changes the main address only. Cloudflare Pages
keeps every copy published before at an address of its own, and whoever has that address still sees the person you
removed, or the whole page you turned off. After publishing again, delete the earlier copies (the *deployments*): the
commands are in [Names of people](#names-of-people). Or use **Remove from the web...**
([Deleting the site](#deleting-the-site)), which deletes them all, and publish again.

**Files of yours in the folder of the site.** If it holds a file or a folder of your own named `map.html`, `page`,
`it.html` or `en.html` where the page must go, the program does not touch it and does not build: it says which one. Move
it, or choose another folder.

**From the command line** `ppg web build` uses the page the project has; `--no-page` builds the site without it:

    ppg web build PROJECT.ppg SITE_FOLDER             # with the first page, when it is on
    ppg web build PROJECT.ppg SITE_FOLDER --no-page   # the site opens on the map

## Unit records and volumes

Since 2.1.0 a site can carry the **records of the stratigraphic units** kept in PyArchInit and the **volumes of the
units** made by the program (or modelled in Blender and brought back by the blender-em plugin).

**What the visitor gets.** A click on a unit - its polygon on the plan, its outline on an elevation, its volume in
the 3D view - opens its record in the side panel: the title (`US 12 - Strato`), then the fields by group as the US
form of PyArchInit groups them (identification, definition, location, description, chronology, formation and
features, excavation, measures, heights, masonry) and the stratigraphic relations. Empty fields are not shown; the
names of the fields are in the languages of the page, the values as written in the database. Each relation toward a
unit that the site has is a button: it selects that unit (on the plan its polygons drawn over and in view, in the 3D
view its volume marked) and opens its record; a relation toward a unit the site does not have stays plain text. A
unit with no record says *No record for this unit*. The 3D view gets the layer **Unit volumes**: a translucent solid
for each unit, the selected one more opaque with its edges, and their list, where each can be hidden
([below](#taking-a-reconstruction-apart)); a click on a volume gives the same record,
also when the volume lies behind the model. While measuring (*Distance*, *Area*) a click takes the nearest surface,
the model or a volume, so that a volume under the ground does not change the measure. A chunk with volumes and no
model gets a 3D view with the volumes alone.

![A unit's record in the published site: the fields by group and the relations as buttons](../img/gui/web-site-record.png)

**The boxes** in step 1 of the pane, under the products:

- **Unit records from PyArchInit** (off by default) can be ticked once PyArchInit is connected (*PyArchInit* menu);
  until then its tooltip says so. Ticked, the pane says beside it how many units of the ticked chunks have their
  record (*12 units of 15 with their record*), counted as the build will match them and following the products
  ticked; its tooltip lists the units without a record with the reason (*no number*, *no site*, *no record with this
  number*, *several possible records*) and those whose record was found ignoring the type or the area. A database
  that cannot be read is said in red beside the box (*PyArchInit cannot be read*, the error in its tooltip).
- **Paradata and attachments** (since 2.4.0, under the records): see
  [Reconstructions, paradata and attachments](#reconstructions-paradata-and-attachments).
- **Names of people** (off by default): see [Names of people](#names-of-people).

![Step 1 of the pane Publish on the web: Unit records from PyArchInit ticked with the count of the units matched, Heights of the masonry units and Names of people](../img/gui/web-pane-records.png){ width=420 }

**What becomes public** with the records: the record of each unit of the site that matches exactly one row of
`us_table` - the columns that describe the unit (identification, definitions, place, texts, chronology, formation,
excavation, measures, heights, relations, the masonry tab), 101 in all, with the texts as they are written
(descriptions, interpretations, observations). Never published: the system and administrative columns, the accounts
of whoever wrote a record, the catalogue numbers and the lists of documents and places that mean nothing outside the
database (27 columns), and any column that a newer PyArchInit adds and the program does not know. The three columns
with the names of people (`schedatore`, `direttore_us`, `responsabile_us`) only with the box **Names of people**. No
photograph of a unit goes to the site without the box **Paradata and attachments**
([below](#reconstructions-paradata-and-attachments)). Step 4 lists the records under what becomes public (**Check**, and
`--dry-run` on the command line), and **Publish...** says it in its confirmation: *the records of 12 stratigraphic
units become public too, their texts included: names typed in a text are not looked for*. A name written inside a
description, an interpretation or a note is published as it is written, with the box **Names of people** on or off:
read the texts before publishing, or leave the box of the records off.

![The confirmation of Publish...: the records of the units and the names of people become public](../img/gui/web-publish-consent.png){ width=360 }

**How a unit finds its record.** The site of a unit is the `sito` of its polygon, else the site of the project; a
unit with no site or no number has no record, and the units of another site are never read. Among the rows of that
site with the same number (compared as text, spaces trimmed): those with the same area and type; none, those with
the same area whatever the type (a polygon is `US` until someone sets its type); a polygon without an area, the
same two steps over every area. A step gives the record only when exactly one row is left: with several rows the
unit has none - never a guess. A volume takes the record of the polygon of its chunk with the same type and number
(and area, when both have one), else it is matched in the same way with the site of the project. The relations come
from `rapporti` of the record.

**A snapshot.** The records are those of the moment the site is built: the published site is files and never
talks to the database. A record changed in PyArchInit reaches the site when the site is built and published again.

**Heights in a local frame.** In the local frame (the default) the site does not say where the survey is, and the
heights of its DEM are lowered by a whole number of metres. The absolute heights of a record (`quota_abs`,
`quota_max_abs`, `quota_min_abs`) are lowered by the same amount, so that they agree with what the visitor reads on
the DEM; when nothing in the site fixes that amount (no DEM, model, cloud, volume or drawn height) they are left
out, since publishing them would tell the true heights. The relative heights (`quota_relativa`, `quota_max_rel`,
`quota_min_rel`) go as written. A height written with a comma (`245,30`) is read; a text with anything else in it
(`245,30 m s.l.m.`) is left out in a local frame. With **Real coordinates** every height goes as written.

**Heights of the masonry units.** The form of PyArchInit does not say whether `quota_min_usm` and `quota_max_usm`
are absolute or relative: it depends on how they were taken, so the program asks whoever publishes. The choice
**Heights of the masonry units** under the box of the records: *do not publish* (the default: neither a true
height published nor a relative one made wrong without a word from you), *relative* (published as written, like
`quota_relativa`) or *absolute* (lowered like `quota_abs`, left out when nothing fixes the amount). With **Real
coordinates** the choice is hidden: both go as written, which is right either way. The two boxes and the choice are
kept with the other settings of the pane, in the project.

**The volumes** are the product **Unit volumes** (`proxies`), ticked by default for a chunk that has them: all the
volumes of the chunk (`chunk.meta["proxies"]`). A volume of the program has four faces for
each cell of the DEM; for the site each one is thinned to about 20,000 faces, a chunk to about 600,000, keeping
each solid closed and its thickness (a layer three centimetres thick does not collapse), and `proxies.glb` stays
under the 25 MiB of a Pages file. A volume whose file is missing or unreadable, or that cannot be thinned, is left
out and said in the notes of the build. In a local frame the volumes join the chain that fixes the base of the heights (after the DEM,
the model and the cloud), so a chunk with volumes alone does not publish their true heights. No file path, no
internal id and not the `sito` written with a volume go to the site. Colours: those of the program, unless a plugin
groups the units (for instance the epochs of the blender-em plugin, [plugins](../plugins.md#on-the-web-site-of-a-survey)):
then the list has a box for each group that has volumes, the volumes in no group in a last group *No group*. A measured
unit made of pieces apart on the ground (the walls of one masonry unit, 5 cm apart at least) is published in its pieces,
the largest first: no new unit numbers, nothing changes in the project. Each piece is thinned alone, so near walls stay
apart. A crumb - less than 1 % of the plan of the unit and than 0.25 m² - goes with the nearest piece; of more than 200
pieces the smallest do too, and the notes of the build say how many. A unit that cannot be parted is published whole, and the notes say
that too.

![The 3D view of the published site: the unit volumes grouped by epoch (blender-em plugin), the model hidden, a selected volume with its record](../img/gui/web-site-volumes.png)

**Without PyArchInit.** When the box is ticked but PyArchInit is not connected, or its database cannot be read at
the moment of the build, the pane builds the site without the records and says so in the Log pane (*Site without
the unit records: ...*); the build is not stopped. The command line instead stops: `ppg web build --pyarchinit`
ends with code 1 and builds nothing when the database cannot be read (below).

## Reconstructions, paradata and attachments

Since 2.4.0 a site with the unit records can carry three things more: the **looks of the reconstructive hypotheses**
modelled in Blender, the **paradata** that tell what a hypothesis rests on, and the **attachments** of the records
(the photographs, drawings and documents that PyArchInit links to a unit), with the **licence** of the site.

**What the visitor gets.**

- *The paradata.* In PyArchInit a document (`DOC`), an extractor (`Extractor`), a combiner (`Combinar`) and a
  property (`property`) are rows of `us_table` like the units, told apart by their type, and the links between them
  are written in their relations: these are the nodes of the Extended Matrix. Each node the site publishes has its
  record, opened like that of a unit (the same fields, no stratigraphic relations). The record of a hypothesis (a
  virtual unit) ends with **where it comes from**: under each property and each document, indented, the combiners, the
  extractors and the documents they rest on; every node is a button that opens its record (a paper clip says how many
  attachments it has), and a node the site does not publish is plain text. **Open the diagram** shows the whole graph
  in a window over the page, in columns - the units it rests on, the hypothesis, its properties, the combiners, the
  extractors, the documents; a link that skips a column passes under its boxes (*Close* or Esc closes it). The record of a document lists the **Hypotheses
  resting on this document**, each a button. A hypothesis drawn in the program and not yet in PyArchInit says *not
  yet in PyArchInit*.
- *The attachments.* A unit picked on the plan or in the 3D view has its record at the top of the panel, and the bar
  over the view has a button **Attachments (8)** that brings to them: in the record they come after the fields, before
  the relations. Each is a tile with its picture, its caption, what it is and its size. A picture or a video opens
  large over the page, with the whole caption and *Open the original file*; the arrows (on the page or of the keyboard)
  and a swipe go to the previous and the next; *Close*, Esc or a press beside the picture goes back. A video (`.mp4`,
  `.m4v`, `.webm`, and `.mov` where the browser plays it) is played there, nothing of it downloaded before. A PDF and
  any other file open apart.
- *What is at a point.* A click on the plan gives what is painted on top there - a hypothesis over the remains - marked
  by a yellow outline; what lies under it is named above the record (**Also at this point**), each a button.
- *The licence.* At the foot of the page: its name, a link to its text when the address starts with `https://`,
  and the authors after it when the site is built with **Names of people**.
- *The reconstructions.* A hypothesis with a look shows it in the 3D view in place of its translucent volume, and
  on the plan its picture seen from above, cut to its footprint with a thin dark outline; a click on either gives the
  record of the hypothesis. At the head of the list of the layers (plan and 3D): **Remains** (the model, the cloud,
  the orthophoto, the relief and the volumes measured; the hypotheses hidden, their polygons too), **Reconstruction**
  (the looks, and the translucent volume of a hypothesis without one; on the plan the orthophoto, the relief and the
  DEM hidden, the units and the drawings kept; in the 3D view the model, the cloud and the measured volumes hidden)
  or **Both**; the box **Volumes** shows every hypothesis as its translucent volume instead of its look; **Phases**:
  *all*, or *one at a time* with the list of the phases - the volumes, the looks and the unit polygons of the other
  phases hidden, those in no phase kept. The phases are the groups of the volumes (the epochs of the blender-em
  plugin): they are there also on a site without looks. Each element can be hidden alone
  ([below](#taking-a-reconstruction-apart)).

**The box Paradata and attachments** in step 1 of the pane, under **Unit records from PyArchInit**: it can be
ticked only with the records ticked and PyArchInit connected (its tooltip says why when it cannot). Ticking the
records ticks it too - untick it to publish the records alone; unticking the records unticks it. Like the records it
is off at first, and it is kept with the other settings of the pane. The looks are the product **Reconstruction**,
ticked by default for a chunk whose hypotheses have one; they need the product **Unit volumes** (without it, a note
of the build) and do not need the box.

**What becomes public** with the box:

- the paradata **connected** to the published units: from each unit with a record the build follows the links of
  the relations (`>>` and `<<`), in the direction written, as long as one of the two ends is a paradata node; a unit
  or a hypothesis reached is an end. A unit reached that the site does not publish appears in a card by its name
  alone, without record or attachments. The type of each link (*has documentation*, *has property*, *has data
  provenance*, *combines*, *extracted from*...) is read as PyArchInit reads it (the connection rules of the Extended
  Matrix, data model 1.6.72); a link drawn the wrong way round stays a generic link and is not walked backwards.
  Paradata connected to no published unit are left out and counted;
- the records of those nodes, with the columns of the records of the units (the names of people only with their
  box);
- **every attachment** of each unit with a record and of each paradata node published: images, PDFs and other
  files, cleaned as below;
- the **licence** of the site.

**The cleaning, and its limits.** Every image is made again: turned as its orientation says, its colours in sRGB, at
most 2048 pixels on its long side (never enlarged) with a thumbnail of 256, without EXIF, XMP, IPTC, GPS position,
colour profile or any other text of the original. The picture of a video (640 pixels) is the preview PyArchInit keeps of
it, or a frame of the video when that is missing or small. A PDF is rewritten (with pypdf, the extra `pdf`, in `[all]` and in
the applications) without its document information, without the XMP of any of its parts, without the names of the
authors of its notes, and its JPEG pictures without their EXIF, XMP and IPTC; the result is checked. A file is
published under a number (`media/3.jpg`), never under its name or its path; its caption is the description of the
media in PyArchInit, with the paths of the computer cut out. What the program does not do:

- it does not look into the texts: a name typed in a caption, a description of a node or a record of the paradata is
  published as it is written, as with the records of the units; nor does it look at what a picture shows;
- it has no cleaner for the other files (office documents, videos, archives, 3D models...), nor for a PDF it cannot
  rewrite or check (pypdf missing, encrypted, broken, JPEG 2000 pictures): those are published **as they are**, with
  whatever their metadata hold, and each is named in step 4 and in the confirmation (*metadata not removed*). Leave
  out of PyArchInit's media, or of the box, what must not go.

**Attachments left out**, each listed in step 4 and in the confirmation with its reason:

- **active content**, which would run on the address of the site or in a PDF reader: the files `.html`, `.htm`,
  `.xhtml`, `.xht`, `.shtml`, `.mht`, `.mhtml`, `.svg`, `.svgz`, `.js`, `.mjs`, `.cjs`, `.xml`, `.xsl`, `.xslt`;
  the XML data files `.kml`, `.kmz`, `.gpx`, `.gml`, `.qgs`, `.qgz`, `.dae`, `.x3d`, `.xsd`, `.rss`, `.atom`, `.rdf`,
  `.owl`, `.xspf`; any file whose first bytes are markup (`<` followed by a letter, `?` or `!`: HTML, SVG, XML of
  any kind) whatever its name; and the PDFs with scripts, actions, embedded files, rich media or XFA forms;
- the **images that cannot be read**, whose position and metadata could therefore not be removed: never published as
  they are. When PyArchInit has a reduced copy of the image (its resized copy, else its thumbnail) the program cleans
  and publishes that instead, and says how many images came from such a copy;
- a file missing from this computer, one that cannot be read, one on a remote store (never downloaded), one over
  315 MB.

An attachment without a caption is named in the lists by its number and its chunk (*attachment 2 of chunk 1*).

**Sizes and R2.** The attachments count in the size of the site with the rasters, the sections and the drawings:
the model and the cloud get what is left of the budget. Step 2 says how much of the size they take (*of which
attachments 12.3 MB*). They go wherever the data go: on Pages when every file of the site fits (a file over 25 MiB,
or more than 20,000 files in all, sends the data to R2), else in the bucket - all of them, even those small enough to stay on Pages, since the page
reads every attachment at the address of the data. A **video** sends the data to R2 as soon as a bucket is named,
however small it is: Pages sends a file only whole, and Safari (iPhone, iPad, Mac) may then not play it in the page;
without a bucket step 4 says so. While files of the site are in that bucket the data go on there, also when the video
is taken out, so that what left the site is removed; with **Pages** chosen, or another bucket or none, step 4 says how
many files stay public in the first one.

**Licence and embargo.** PyArchInit keeps the licence, the embargoes and the authors of a site in its **paradata
store**, a GraphML file `paradata_<site>.graphml` (the name of the site in lower case, each character that is not a
letter, a digit or `_` made `_`, the `_` at its two ends dropped). The program only reads it, where PyArchInit puts it: for a SQLite database beside
the database file; for PostgreSQL in `<root>/<host>_<port>_<database>/<site>/`, the root being
`PYARCHINIT_WORKSPACE_DIR`, else PyArchInit's QGIS setting *paradata_workspace* (read from the settings of the QGIS
profile that opens by default), else `pyarchinit/pyarchinit_DB_folder` in your home folder.

- The **licence** (its SPDX name and its address) is written at the foot of the page, also when an embargo holds the
  paradata back. Sites with different licences get none, and step 4 says so.
- An **embargo in force** holds back the paradata of its site: their records, their nodes and their attachments. It
  is in force when one of the embargoes of the site ends after today, or when its date is missing or cannot be read
  (a date is read as `YYYY-MM-DD`): an embargo nobody can date is never taken as ended. The records of the units and
  their attachments are still published, and the codes of the paradata stay in the relations of the unit records as
  they are written. The reason of an embargo is never read.
- A store that is there but **cannot be read** holds the paradata back as an embargo would (it may hold one), and is
  named as such (*paradata store not readable*); so does a store the program cannot place (*paradata store not
  found*).
- A SQLite site **without a store** holds nothing back and has no licence.
- A PostgreSQL store **not found** holds nothing back - its folder depends on settings the program may not see - but
  step 4 names it with the folder looked in (*paradata store not found for a PostgreSQL database: looked in ...*):
  if PyArchInit keeps the store elsewhere, an embargo in it is not seen. Check before publishing.
- The **authors** go only with **Names of people**, and only those of the sites not held back.

**The consent.** Step 4 (**Check**, and `--dry-run` on the command line) and the confirmation of **Publish...** list
what the paradata add: how many paradata records and attachments become public (images, PDFs, other files; with
several chunks, counted in every chunk that publishes them), each file published with its metadata, each attachment
left out and why, the paradata left out (not connected to a published unit, or held by an embargo), each site held
back with the date of its embargo or the reason, that the codes of the paradata stay in the relations, the images
taken from PyArchInit's reduced copy, the licence written on the page or why there is none, and the problems met by
the build (an old database without the media tables, a store not found). The build writes all this in
`.ppg-site-report.json` in the site folder, a hidden file that is never published. Building the site again always
asks for a new **Check**; and if the site folder is built again between **Check** and **Publish...** (by
`ppg web build`, for instance) with any change in these lists or in the licence, the publication stops and asks for
a new check.

## Other rasters

Since 2.2.0 the site can also show other rasters of the chunk as layers of the plan: the relief products (slope,
aspect, sky-view factor, openness, local relief models), the kept versions of the DEM and of the orthophoto, the
multispectral indices and the thermal orthophoto, the results of the raster calculator and the rasters of the plugins
(the analyses of the Terrain plugin, Sentinel-2 maps, geophysical grids...). In step 1 of the pane, under
*Products*, the line **Other rasters** lists those the ticked chunks have, one box each, **off by default**; a raster
whose plugin asks for it is ticked already (the choice is kept with the site, as the other options). Not listed: a
raster in another reference system than the chunk, one not north up, the DEM and the orthophoto of the chunk (they
are the site's own layers).

Each raster goes as an image (`data/rasters/<name>.tif`, a WebP COG with transparency where the raster has no data)
in the frame of the site, as the orthophoto: in the local frame moved with everything else and without a reference
system. Its values are turned into colours at the build - a colour ramp for one band, a colour per class for classes,
its own colours for an RGB raster - so the page needs no analysis and no value is published but the ends of the ramp
and the classes. On the page it is a layer of the plan, off when the page opens, with its switch and, under it, its
legend: the ramp with its two ends and the unit, or the classes with their colours. The ends of a DEM version are
heights of the site (in the local frame, from the same zero as the DEM of the site - or, when the site has no other
heights, from the whole metre under the lowest cell of the DEM version itself), not the true ones. In the local
frame a ramp shows its numbers only when whoever made the raster said its values are not heights (the program for
its relief products, indices and thermal rasters; a plugin with `heights: false` in its record): a raster nobody
describes - a GeoTIFF found in the chunk folder, a result of the raster calculator, which is named by its name and
never by its formula - may hold true heights, so its ramp goes without numbers; and the classes the program finds
in such a raster (an integer raster with few values, which may be an integer DEM) go as colours alone, without
their values. A local chunk publishes only
rasters without a reference system: one in a system lies elsewhere.

How a raster is shown comes from its record in the register of the layers of the project (the plugins write it,
see the plugin guide); without one the program guesses: a ramp between the 2nd and 98th percentile, classes for an
integer raster with few values, its colours for three bands of bytes. The rasters count in the size of the site like
the orthophoto and the DEM: the model and the cloud get what is left of the budget. Names of the layers and of the
classes go through the same cleaning as every text of the site (no path of the computer).

From the command line: `ppg web rasters PROJECT.ppg` lists the names (`*` marks those a plugin asks to publish),
`ppg web build PROJECT.ppg SITE --raster NAME` (repeatable) publishes them.

## Taking a reconstruction apart

In the 3D tab the visitor can lift the roof off, open a wall, leave the stair alone. The list of the layers has the
**Elements** (*Unit volumes* on a site without hypotheses): each is the volume of a unit together with its look.

- **The boxes.** Each element has a box that shows or hides it, whatever the mode (**Remains**, **Reconstruction**,
  **Both**) and with the box **Volumes** too. What is hidden is not clicked nor measured, and its look leaves the memory of
  the device.
- **The measured units in the survey.** On a site with the looks of hypotheses, as long as the 3D model is in view and the
  box **Volumes** is off, the volumes of the measured units are not painted: the survey itself shows them, in **Remains** as
  in **Both**. A click names them and opens their record all the same, and the one marked is coloured. They cannot be taken
  out of the survey one by one: their boxes and **Hide** are off, and a line of the list says it. Their volumes are painted,
  and hidden one by one, with **Volumes** on, with the 3D model off or at 0 %, or on a site without a 3D model.
- **The groups**: *Remains* and *Hypotheses* - the phases, when a plugin groups the units - and in them the families a
  plugin gives (*Walls*, *Roofs*...). The box of a group hides or shows all of it, with a dash when only a part is
  hidden; a press on its name folds or opens it. With more than eight elements the groups are folded at first. The list
  has the elements of the mode and of the phase shown, in the order of their numbers.
- **The pieces** of a unit, when it is in separate pieces (*3 parts*, at the end of its row): each has a box.
- **From the model**: a click on an element - or on its name in the list - marks it, and over the model appear its name,
  **Hide** and **Only this** (all the others that can be hidden; the model and the cloud keep their own box). The same buttons are
  over its record.
- **The way back**: as long as something is hidden, the model says how much (*3 hidden*) beside **Show all**. The plan
  does not draw the look of a hidden element either, and says the same over its list.

![The 3D view of a published site, an invented house: the roof and a wall hidden in the list of the elements, the stair marked, Hide, Only this and Show all over the model](../img/gui/web-site-parts.png)

The choices are kept in the browser of who looks, for that site, like the opacity of the layers. **Show all** shows
again what the mode, the phase and the date in view have; what was hidden of the others stays hidden until it is in view
and shown. What is kept for an element that a new build no longer has is dropped.

**What an element is called**: its type and number, then what it is (*USVs 5 - Roof*): the stratigraphic definition of
its record (without one, the interpretative one); for a unit without a record, the title a plugin gives
([plugins](../plugins.md#on-the-web-site-of-a-survey)), else the attribute `nome` of its own polygon (that of its
site, when two sites of the project have the same number) when the units of the plan are published. Without any of these, the number alone. A name is published as it is written, as the texts of the
records are. So that a wall, a roof or a stair can be hidden alone, give each its own proxy (its own `USVs`).

## Opacity and style of the layers on the page

- **The plan opens** on what the orthophoto shows (the DEM, where there is none) without its empty edges and the smallest
  stray patches, as long as these are together under a hundredth of it: many small trenches stay.
- **Whole survey** shows all that the orthophoto covers, of the dates shown, those patches too.

A drawing or a unit far larger than the survey does not make it small, and is reached by zooming out. A site built with an older version takes this when it is built again.

Every layer of the plan - the orthophoto, the shaded relief, the other rasters, the stratigraphic units, the traces of
the sections, the drawings and each of their groups (*Pietre*, *Curve di livello*...) - has a small **⚙** button at the
end of its row in the list of the layers. A click opens a panel under the row (a second click, or the button of
another layer, closes it):

- **Opacity**, 0-100 %, for every layer; for a raster it is all there is: its colours are made at the build and are
  not changed on the page;
- for the units, the drawings and each group of drawings also **Colour**, **Line width** (1-8 px), **Point size**
  (2-12 px, for points) and **Fill** with its **Fill opacity** (for polygons); a control shows only when the layer or
  the group has that kind of geometry. The choices of a group come over those of its layer; the labels stay as they
  are;
- **Reset** brings the layer (or group) back to the looks of the site.

In the 3D tab the model and the point cloud have the same button with the opacity alone; the unit volumes keep their
own (lighter when not chosen), and are hidden one by one ([above](#taking-a-reconstruction-apart)). A layer, a group or a model at 0 % answers no click, and a group at 0 %
loses its labels too.

The choices belong to whoever looks: the page keeps them in that browser, for that site (they survive a reload and a
new build of the same site), and nobody else sees them; the button of a layer changed is in colour. In a private
window or with storage blocked the page works the same and forgets the choices when it is closed. Nothing of this goes
into the site: to change what everybody sees, change the layers in the program and publish again.

![The plan of a published site: the orthophoto at 65 %, the units in green, the panel of the group Pietre open with its colour, line width and fill](../img/gui/web-site-looks.png)

## Names of people

Since 2.0.0 the site does not publish the attributes in which PyArchInit keeps the name of a person:

- `schedatore`, `direttore_us`, `responsabile_us`, `disegnatore`: who recorded a unit, who directed, who was in
  charge, who drew;
- `responsabile`, `responsabile_scheda`, `compilatore`, `nome_compilatore`: who is in charge of a survey unit or of
  a record, who filled it in;
- `team_members`, the team of a survey unit, and `draa`, the author of a drawing in the records of the materials.

Nor those in which it keeps the account of whoever wrote a record: `last_modified_by`, `created_by`, `updated_by`,
`editing_by`. They are left out of everything the site publishes - units, spot heights, drawings (a layer imported
among them brings its columns), sections and elevations, the records of the units, what the plugins add (their
layers, tables and legends). Nothing changes in the project or in PyArchInit: the names stay there.

**The box Names of people** (since 2.1.0, step 1 of the pane, off by default; `ppg web build --people`,
`export_site(people=True)`): ticked, the names go to the site - the attributes above wherever the site would publish
them, and in the records of the units the group *People* with `schedatore`, `direttore_us` and `responsabile_us`.
Since 2.4.0, with the box **Paradata and attachments**, it also puts the authors of the sites (from PyArchInit's
paradata store) at the foot of the page, after the licence.
The accounts of whoever wrote a record are never published, ticked or not. A site built with the names says so in
`site.json` (`"people": true`), step 4 lists them under what becomes public and **Publish...** says it in its
confirmation (*the names of people of the records and drawings become public*). If the site is built again between
**Check** and **Publish...** with more records or with the names, the publication stops and asks for a new check.
The box decides only the attributes named here: a name typed inside a text is not looked for, whether the box is
on or off (below).

An attribute is recognised by its name, whatever the case of its letters and whatever stands between them
(`Disegnatore`, `Direttore US`, `direttore-us`, `nomeCompilatore`), also as a shapefile cuts a long name: to its
first ten characters (`responsabi`, `nomeCompil`) or to eight and a number (`responsa_1`, `lastModi_1`). What it
holds is left out whole; so is a column whose cut name is the one of these fields, even when it held something else
(`last_modified`, a date, cut to `last_modif`). What the program does not do:

- a name that says more is another attribute and is published (`disegnatore2`, `us_disegnatore`), and so is a
  column that is not in the list (`autore`, `rilevatore`), and so is a name a shapefile cut to a word of its own
  (`Direttore US` cut to `Direttore`): take such a column out of the layer before importing it, or leave the
  drawings out of the products of the site (step 1);
- it does not look for names in the texts: a name written elsewhere - in the title or the description of the site,
  in a label, in a note, in the name of a layer or of a drawing - is published as it is written.

The sites built with versions 1.9.0 to 1.10.2 hold those attributes with the others: the panel of a click and the
files under `data/` show, for instance, who drew a unit (1.9.0 built the site, to be put online by hand; since
1.10.0 the program publishes it). To take the names off a site that is already online:

1. Build the site again (step 2) and publish it again (step 4) with 2.0.0 or later: the main address and the data then
   give the new files (the data within the hour of their cache).
2. Delete the earlier deployments. Cloudflare Pages keeps them, each at an address of its own
   (`<hash>.<name>.pages.dev`, the one wrangler prints): publishing again changes what `<name>.pages.dev` shows and
   leaves them where they are, so the copy published before can still be opened at its address.
   `npx wrangler pages deployment list --project-name <name>` lists them and
   `npx wrangler pages deployment delete <id> --project-name <name>` deletes one (commands of Cloudflare, read on its
   documentation on 15 November 2026).

Or use **Remove from the web...** ([Deleting the site](#deleting-the-site)), which deletes the project with all its
deployments, and publish again.

A site put online in another way - its folder copied to a server, a repository behind GitHub Pages - is replaced
there with the folder built again. Where the hosting keeps what was published before, the names stay in it: a Git
repository, for instance, keeps the earlier files of `data/` in its history until the history is rewritten or the
repository is made again.

## Restricting who can open the site: Cloudflare Access

The program publishes a public site. To let only some people open it, set **Cloudflare Access** (Zero Trust) in the
dashboard, after publishing:

1. *Workers & Pages* > your project > *Settings* > **Enable access policy**: this protects the preview addresses.
2. To protect the main `<name>.pages.dev` address as well: *Manage* on the policy just made, then in *Access >
   Applications* open the application, *Configure*, and in *Public hostname* delete the `*` from the *Subdomain*
   field (Cloudflare's own steps: [Known issues of Pages](https://developers.cloudflare.com/pages/platform/known-issues/)).
3. Write who may enter (for instance a list of e-mail addresses, who receive a code by e-mail).

Data in R2 behind the r2.dev address cannot be protected by Access: with a restricted site use a custom domain for the
bucket and protect it with Access too, or keep the whole site on Pages.

## Deleting the site

Since 1.10.2, step 4 has **Remove from the web...**, shown when the site folder records a publication (the file
`.ppg-publish.json` the program writes in it). The program removes only what it published itself from that folder:

- the Cloudflare Pages project, with all its deployments: the address of the site stops working;
- the public r2.dev address of the bucket, only when the program turned it on;
- the files it sent to the R2 bucket, one by one; other files of the bucket are never touched;
- the bucket itself only when you tick **Delete the bucket too**, which is enabled only when the program created
  the bucket, and only after every file it sent is gone (a bucket holding other files is not deleted).

A custom domain you connected to the bucket is never touched, and the site folder on your computer stays. The window
lists what will be removed, says it cannot be undone, and enables its button only once you type the name of the
project. The removal runs like the publication: its steps in the log, **Cancel** stops it. It goes in the order of
the list: the Pages project first, so that the address of the site stops answering before the slower removal of the
data. If it is cancelled or a step fails, press **Remove from the web...** again: it goes on with what is left. Once
everything went, the record in the folder is removed and the project forgets the address.

wrangler looks only in the Cloudflare account it is logged in to. A project or a bucket it does not find there counts
as removed, and the program says so: a window in the application, a `note:` line on the command line, with its name
and the address the publication recorded. If the site or its data still answer at that address, they are in another
account: delete them in the dashboard of that account (*Workers & Pages*, *R2*).

Publishing the folder again after a removal left halfway makes again what was removed: the next removal starts from
the beginning.

Sites published before 1.10.2 did not record whether the program created the bucket or turned on its r2.dev address:
for them both are left as they are (the window says so); turn them off in the dashboard if you wish.

By hand, in the dashboard: *Workers & Pages* > the project > *Settings* > **Delete project**; *R2* > the bucket >
delete its objects, then the bucket, or turn off its public address in *Settings*.

## From the command line

    ppg web login cloudflare                                             # your wrangler login (since 1.10.1)
    ppg web publish cloudflare SITE_FOLDER --project NAME --dry-run      # the plan, nothing run or sent
    ppg web publish cloudflare SITE_FOLDER --project NAME --yes-public
    ppg web publish cloudflare SITE_FOLDER --project NAME --bucket NAME-data --yes-public
    ppg web publish cloudflare SITE_FOLDER --project NAME --yes-public --yes-true-coordinates   # site built with --frame crs
    ppg web unpublish cloudflare SITE_FOLDER [--delete-bucket] [--yes]   # remove it from Cloudflare (since 1.10.2)

`ppg web login cloudflare` does nothing when wrangler is logged in already; otherwise it runs `wrangler login`
(`--timeout` seconds, 600 by default; Ctrl+C stops it) and prints only whether it worked.
`--yes-public` is required; a site built with real coordinates also needs `--yes-true-coordinates`. Other options:
`--data auto|pages|r2`, `--data-url https://...` (a custom domain of the bucket), `--origin https://...` (another
address of the page allowed to read the bucket), `--record PROJECT.ppg` (keeps the address in the project).

The wrangler commands the program runs, in order: `whoami --json`; `pages project list --json` and, for a new project,
`pages project create NAME --production-branch main` (again with `--force` when wrangler 4.173 or later hands it to
Workers and fails there, as wrangler itself says to); with R2: `r2 bucket info BUCKET` (and `r2 bucket create
BUCKET` when missing), `r2 object put BUCKET/KEY --file FILE --content-type TYPE --cache-control "public,
max-age=3600" --remote` for each new or changed file, `r2 object delete BUCKET/KEY --remote` for each file gone,
`r2 bucket dev-url enable BUCKET -y` and `r2 bucket dev-url get BUCKET` (without a custom domain), `r2 bucket cors set
BUCKET --file RULE.json -y`; last `pages deploy FOLDER --project-name NAME --branch main --commit-dirty=true`.

`ppg web unpublish cloudflare` prints what it will remove and, without `--yes`, asks you to type the name of the
project; `--delete-bucket` deletes the bucket too (only when the program created it); `--record PROJECT.ppg` forgets
the address in the project once everything went. It ends with code 1 when something was not removed: run it again
to go on. The wrangler commands, in order: `pages project delete NAME --yes`, `r2 bucket dev-url disable BUCKET -y`
(when the program turned the address on), `r2 object delete BUCKET/KEY --remote` for each file the program sent,
last `r2 bucket delete BUCKET` (when asked and allowed). A project or a bucket that wrangler does not find in its
account is written as `not found in this Cloudflare account (it counts as removed)`, with a `note:` line naming the
address to check.

The site itself is built by `ppg web build` ([A survey as a web site](../api.md#a-survey-as-a-web-site)). Since
2.1.0, with the records of the units and the names of people:

    ppg web build PROJECT.ppg SITE_FOLDER --pyarchinit                         # the records, database of config.cfg
    ppg web build PROJECT.ppg SITE_FOLDER --pyarchinit --url DATABASE          # a SQLite path or an SQLAlchemy URL
    ppg web build PROJECT.ppg SITE_FOLDER --pyarchinit --usm-heights relative  # none (default), relative, absolute
    ppg web build PROJECT.ppg SITE_FOLDER --people                             # the names of people too
    ppg web build PROJECT.ppg SITE_FOLDER --pyarchinit --paradata              # since 2.4.0: paradata, attachments, licence
    ppg web build PROJECT.ppg SITE_FOLDER --no-page                            # since 2.5.0: without the first page

`--pyarchinit` reads the rows of `us_table` of the sites of the units (the database of PyArchInit's `config.cfg`,
or `--url`), prints `records: N of M units` and, for each unit without a record, its chunk and the reason (`no
number`, `no site`, `no row`, `several rows`). When the database cannot be read it prints `PyArchInit cannot be
read: ...` and ends with code 1, building nothing - unlike the pane, which builds the site without the records and
says so in the Log pane. `--usm-heights` is the choice of the heights of the masonry units
([above](#unit-records-and-volumes)); with `--frame crs` both heights go as written, whatever it says; `--people` works with or without `--pyarchinit`
(the names of the drawings too). `--product proxies` is the unit volumes, among the products taken by default.

`--paradata` (since 2.4.0, off by default, like the box) adds to `--pyarchinit` the paradata, the attachments and
the licence ([above](#reconstructions-paradata-and-attachments)); without `--pyarchinit` it says so and publishes
none. After the size of the site it prints `paradata: N records, M attachments (X MB)`, then each item left out
with its reason, the sites held back (`paradata held by an embargo until YYYY-MM-DD: ...`, `the embargo date of
... cannot be read`, `the paradata store of ... is not found`, `the paradata store of ... cannot be read`), each file published with its metadata
(`metadata not removed`) or left out, the problems met (`problem: ...`) and why no licence is written. When the
paradata cannot be read from the database the site is built without them, and the error is printed.
`--product looks` is the looks of the hypotheses (with `proxies`), also among the products taken by default.

## Other hostings

- **Any static hosting** (a university server, Netlify, an S3 bucket...): copy the site folder as it is. The host
  should answer range requests (`Accept-Ranges: bytes`) for the large rasters; without them the viewer takes each file
  whole up to 50 MB.
- **GitHub Pages**: the published site may be at most 1 GB, with a soft limit of 100 GB of traffic a month and of 10
  builds an hour ([GitHub Pages limits](https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits));
  Git refuses files above 100 MB. Good for small surveys: push the folder to a repository and turn on Pages.
- **Tailscale** for a private preview to colleagues: start `ppg web serve SITE_FOLDER` and, in another terminal,
  `tailscale serve 8765` (only the computers of your tailnet see it) - or `tailscale funnel 8765` to open it to the
  internet for a while.
