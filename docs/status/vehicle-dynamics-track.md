# Strecke & Querdynamik: aktueller Stand

**Herkunft:** neu verfasst 18.09.2026 aus dem Logbuch [`docs/logs/projekt-stand.md`](../logs/projekt-stand.md)
(vollständig durchgesehen bis zum letzten Eintrag vom 18.09.2026). Ab jetzt hier
direkt in-place aktualisieren, wenn sich der Stand ändert - das Logbuch bleibt
das chronologische Protokoll mit den Herleitungen.
**Zweck:** aktuell gültiger Stand zu Höhendaten/Streckengeometrie, Spreewaldring-
Ideallinie/Rundenzeit-Simulation, Lenkwinkel/Kurvenradius/Quergrip inkl.
CAN-Kurvenmodell, Kraftkreis, Bremsmodell und Schaltzeiten/Zugkraftunterbrechung.
Ergänzt [Performance-Modell-Status](performance-model.md) (Antriebsstrang/IMU) um
die streckenbezogenen Themen.

## Höhendaten & Streckengeometrie

- Primärquelle Berlin-Brandenburg-Kernschleife: LGB-Brandenburg-ALS-Punktwolken
  (`data.geobasis-bb.de`, EPSG:25833, 1×1km-Kacheln, LAS-Klasse-2-Bodenpunkte)
  plus seit 06.09.2026 zusätzlich **DGM-XYZ** - ein bereits fertig gerastertes
  1m-DGM derselben Quelle, kleiner und ohne Klassifizierungsschritt, füllt
  gezielt Lücken der ALS-Kacheln (ALS hat Vorrang, keine bestehende Kachel wird
  überschrieben). Siehe "Neue Hoehendaten-Quelle gefunden: DGM-XYZ (LGB
  Brandenburg) schliesst Luecken der ALS-Punktwolken (06.09.2026)".
- Kachelbasierte Speicherstruktur (`data/elevation/tiles/<e_km>_<n_km>.npz`,
  lazy LRU-Cache) statt einem großen dichten Gitter. Stand nach dem
  30.08.2026-Nachtrag ("spät nachts"): 150 Kacheln, **98,8 % der GPS-Punkte der
  Kernregion abgedeckt** (vorher 72,5 %).
- **Berlin-Fallback** (`gdi.berlin.de` WMS, Layer `c_dgm1`): automatisch
  eingebunden für Punkte ohne lokale Kachelabdeckung, persistent gecacht.
  Enthielt bis 30.08.2026 spät nachts einen Bug (NODATA-Sentinel `-9999` wurde
  als echte Höhe akzeptiert, 238 Cache-Einträge betroffen) - behoben, hat keine
  der bis dahin berichteten Kernaussagen verfälscht.
- **Südtirol-Rückfahrt-Korridor** (Bayern/Thüringen/Sachsen-Anhalt, für die
  31.07.2026-Heimfahrt-Logs): eigene Quellen je Bundesland (siehe "Suedtirol-
  Rueckfahrt 31.07.2026 - Vollanalyse ueber Nacht (30.08.2026)" für Details/URLs).
  **Bayern-DGM1 bleibt in diesem Datensatz unzuverlässig** (RMSE mit
  Steigungskorrektur schlechter als ohne) - Bayern-Segmente sind bewusst von
  der Gefällekorrektur ausgeschlossen. Thüringen und Sachsen-Anhalt werden
  verwendet.
- GPS-Höhe liegt systematisch **~40 m über** der DGM-Höhe (ellipsoidisch WGS84
  vs. orthometrisch DHHN2016, bekannter Geoid-Effekt) - für Steigungen/Gefälle
  immer die DGM-Werte verwenden, GPS-Höhe nur als groben Vergleich.
- Brücken-Problem: das DGM zeigt an Brücken/Unterführungen das Gelände
  UNTER der Brücke, nicht die Fahrbahn. Lösung: automatische OSM-Brücken-
  Erkennung (`fetch_osm_bridges`) + lineare Interpolation entlang der
  Fahrtstrecke (`get_elevation_along_track()` - **diese Funktion verwenden,
  nicht `get_elevation()` direkt**). Für Regionen ohne dedizierte
  Brücken-Kachel-Logik (Bayern/Thüringen/Sachsen-Anhalt) zusätzlich ein
  generischer Plausibilitätsfilter (`STEP_GRADE_MAX=15%`, verwirft
  physikalisch unmögliche Sprünge zwischen GPS-Punkten als Brücken-Artefakt).
- Effekt auf das Fahrleistungsmodell (aktuellster Stand, 06.09.2026): RMSE mit
  Gefällekorrektur **0,170 m/s²** (73 von 94 Top-Speed-Segmenten mit
  vertrauenswürdiger Korrektur, Bayern ausgeschlossen), ~5 % besser als ohne
  Korrektur.
- Spreewaldring: seit 07.11.2026 Kachel `409_5761` aus DGM-XYZ da (ALS liefert dort 404), deckt die
  ganze Mittellinie ab. Die Strecke ist fast eben: 1,4 m Höhenspanne, Steigung |p95| 0,65 %, örtlich
  bis +2,0 % (je über 30 m geglättet). Die Rundenzeit-Simulation rechnet weiterhin ohne Steigung. Nicht
  gegen eine eigene Fahrt geprüft. Siehe Logbuch „Spreewaldring: Höhendaten nachgeladen“.

## Spreewaldring Racing-Line & Rundenzeit

- **Streckenmodell (NEU 07.11.2026, `scripts/spreewaldring_track_model.py`):** weiße Randlinie aus dem Orthofoto
  verfolgt (Karten aus PhotoCraft, Viterbi über die ganze Runde), dazu Höhe je Querschnitt aus dem DGM. Ergebnis
  `results/spreewaldring_track_model.{json,csv}`, 1-m-Schritte, Hauptschleife 2494,7 m (3D 2494,8 m). Breite von
  Linienmitte zu Linienmitte 8,88 m (p5 8,71, p95 9,10), Linie selbst rund 0,5 m, außen also rund 9,4 m. Linie
  gesehen links 98 %, rechts 97 %, sonst überbrückt und markiert (Einmündungen). Prüfung: Rand auf dem geraden Stück
  Streuung 0,05–0,11 m (Altstand 0,27–0,61 m). Innen- und Außenrand unterscheiden sich in den Kurven wie erwartet um
  die Breite. Das DGM zeigt rund 2–2,5 % Querneigung, in Kurven nach innen. **Die alten Radien waren oft zu klein**
  (s = 330 m: 34 statt 24 m), Rundenzeit mit gleicher Physik μ=1,0 107,21 → 102,81 s, μ=1,3 96,41 → 92,38 s. Die
  Rundenzeit-Simulation `spreewaldring_lap_simulation.py` rechnet seit 07.11. auf diesem Modell (noch in der Ebene,
  ohne Steigung und Querneigung), siehe Tabelle im nächsten Punkt. Ideallinien-Skripte und Editor seit 07.11. ebenfalls,
  Tabelle im übernächsten Punkt, die Zeiten weiter unten sind Altstand. `spreewaldring_track_surface.py` bleibt nur
  Führungslinie für die Randverfolgung. Nutzerskizze
  (Boxengasse, Boxenausfahrt) dient als Korridor: Die Boxengasse läuft jetzt vom Mauerfuß (Schatten gehört zur Fahrbahn)
  bis zur Markierung vor dem Zelt, 7,2–8,3 m in den Abschnitten an der Mauer, sonst rund 5–5,8 m. Nicht gegen eine eigene Fahrt geprüft. Logbuch: „Spreewaldring:
  Streckenmodell aus Orthofoto und DGM“.
- **Fahrzeugmodell aus den Logs in der Streckensimulation (07.11.2026, `scripts/mx5_vehicle_model.py`,
  `results/mx5_vehicle_model.json`), nur NS-R2:** Winterreifen sind laut Nutzer ausdrücklich ausgenommen (keine
  Rundenzeit-, Ideallinien- oder Grip-Rechnungen, Regel vom 01.10.). Grip-Ellipse: quer **0,911 g** (höchstes
  0,5-s-Mittel des CAN-Sensors, 15.09. bei 115 km/h; am Haftabriss bricht die Querbeschleunigung ein, deshalb kein
  „gehalten“), bremsen 0,74 g (`BRAKE_CAP_G`, ABS), Antrieb 0,57 g (Traktionsgrenze). Zugkraftlücken aus den Logs
  0,30/0,30/0,45/0,60/0,40 s statt ATTACK 0,15–0,25 s. Wahres Tempo: Fahrzeugmodell in `VehicleSpeed`, Strecke in
  Metern, v und a werden mit 0,971 umgerechnet, die Parameter bleiben (offener Punkt 9 in `performance-model.md`).
  Rundenzeit auf der alternierenden Linie **103,76 s** (ohne Drehzahl-Limiter 103,71 s) statt Literatur μ=1,0 98,34 s; davon Quergrenze +3,4 s, Bremse
  +0,7 s, Antrieb +0,6 s, wahres Tempo +0,5 s, Schaltlücken +0,3 s. Mit Quer-μ 1,0/1,1/1,3 sonst gleich: 100,6/97,5/92,4 s.
  Gemessen ist die höchste erreichte Grenze, keine gezielte Grenzfahrt. Das Skript läuft nicht in der Tagespipeline.
  Steigung und Querneigung gehen nicht ein. Editor-Ausgangslinie (alternierende Linie): NS-R2 104,35 s, Literatur
  99,16 s. **Gangplan für die ganze Runde (`plan_gears`):** wägt jede Schaltung gegen ihre Lücke ab, in Bremszonen
  kostet Schalten nichts, je Punkt und Gang bleibt die Pareto-Front aus Zeit und Tempo (seit 08.11.); die Anzeige zeigt
  den gerechneten Gang. **ECU-Soft-Limiter (08.11.):** ab Gang 1–4 7303/7377/7146/7194 U/min (Gang 5/6 wie 4,
  ohne Daten) fällt das Moment linear auf 0, über 30 U/min (Gang 1/2) bzw. 230 U/min (Gang 3–6), aus 32 Eingriffen in
  68 Vollgaszügen (`ecu_limiter_events.py`). Kostet auf der alternierenden Linie 0,05 s: der Plan schaltet 3→4 früher.
  Im 2. Gang kommt die Simulation wie die echten Züge bis ~7480 U/min. **Motorlast, Drosselklappe, Gaspedal (08.11.):**
  `throttle_trace()` rechnet sie rückwärts aus dem simulierten Tempo (umgekehrtes `accel()`, dann Teillastkennfeld
  ETC → Moment rückwärts, Pedal aus gemessenem ETC × Drehzahl). Vollgas = Simulation beschleunigt so stark wie der
  Motor kann (Last 78-93 % wie 0x167, TP 90 %); im Limiter schließt die Klappe bei Pedal 100. Alternierende Linie:
  46 % der Punkte Vollgas, 35 % Pedal 0, 19 % Teilgas. Editor und Dash zeigen dieses Pedal statt 100/0/Anteil;
  Rundenzeit unverändert (reine Rückrechnung). **Kupplung (08.11.):** gemessene Pedalverläufe (`mx5_vehicle_model.py`
  „clutch“) zeitgenau auf jede Schaltung der Simulation (`shift_events`, `clutch_trace()`): Hochschalten um die
  Zugkraftlücke (114 zügige Schaltungen unter Last), Zurückschalten beim Bremsen (251 einzeln, 318 mehrere Gänge),
  Anfahren im stehenden Start (118, endet bei 17 km/h). Nur Anzeige, die Rundenzeit rechnet weiter mit der Lücke. Offen: In
  Kehren entsteht eine enge V-Linie, das Modell kennt keine Übergänge. Geprüft 08.11.: Die Linien verlangen beim Umsetzen
  nicht mehr als in den Logs gezeigt (Querruck ≤ 2,2 g/s, Gierbeschl. ≤ 60 °/s²), und in engen Kurven gibt es keinen
  Beleg für weniger Quergrip (folgt dem Lenkrad bis 0,82 g). Eine Grenze dafür bräuchte Daten am Limit.
- **Beschleunigung der Simulation gegen die Logs (08.11.):** Vollgasabschnitte je Gang (CAN, bereinigt um Steigung,
  Wind, Luftdichte, Masse) gemessen/Simulation Gang 2/3/4 0,98/0,99/1,00, roh 0,93/0,97/0,99; Gang 1 0,80 (Traktion,
  n=10), Gang 5/6 1,04/1,16 (bekannt offen, auf der Runde nicht genutzt). Durchzüge mit Schaltungen unter gleichen
  Bedingungen: real 1-5 % schneller (50-100 0,95, 80-130 0,99, 100-150 0,95). Die Simulation rechnet mit Referenzluft
  1,20 kg/m³ und 1181 kg, an kalten Tagen ist das Auto in echt einige Prozent schneller.
- **Rundenzeit-Optimierung (08.11., `spreewaldring_lap_time_optimizer.py`):** minimiert die Rundenzeit von
  `simulate_lap_full()` direkt (Koordinatenabstieg über Querversätze alle ~12 m, periodischer Spline), Start = Nutzerlinie
  aus dem Editor (102,94 s). Grenzen: Korridor wie im Editor (weiße Linie, keine Curbs, Nutzerentscheid), Lenkrate ≤ 240 °/s,
  Querruck ≤ 2,7 g/s, Gierbeschleunigung ≤ 108 °/s² (in den Logs gezeigt). Ergebnis **101,32 s** im Editor nachgerechnet
  (Optimierer 101,28 s, 0,04 s davon Radius-Knicke, die der Editor glättet); Ausgangslinie 104,35 s. Import in den Editor:
  `results/spreewaldring_lap_time_optimizer_editor_import.json` (harte Fixpunkte an allen 832 Punkten). **Seit 08.11.
  Standard-Ausgangslinie des Editors** (NS-R2 101,32 s, Literatur 96,01 s); ohne die Ergebnisdatei die alternierende Linie.
- **Mittellinie, einfacher Löser, gemessen NS-R2 (08.11.): 114,75 s statt 112,24 s.** `accel_envelope()` nahm das Maximum
  über alle Gänge ohne Redline-Ausschluss, das Kennfeld läuft über 7500 flach weiter: Gang 1 lieferte bei 120 km/h
  (16 000 U/min) 4,5 m/s². Der Limiter-Faktor schneidet das jetzt ab, die alten Mittellinien-Zeiten unten waren zu schnell.
- **Rundenzeiten auf der Mittellinie des Modells (07.11.2026, gleiche Physik, alte Linie → neu):** μ=1,0 107,21 → 102,81 s,
  μ=1,3 96,41 → 92,38 s, μ=1,0 Kraftkreis 111,21 → 105,61 s, μ=1,3 Kraftkreis 99,54 → 94,44 s, gemessener Kraftkreis
  105,62 → 100,47 s. Das sind Mittellinie und Hotlap-Modell, keine gemessene Runde.
- **Ideallinien auf dem Modell (07.11.2026, gleiche heutige Physik, alte Geometrie → Modell):** Krümmungsminimierung
  μ=1,0 96,93 → 97,31 s, μ=1,3 87,54 → 87,81 s; alternierend 92,72 → 92,48 s, 83,53 → 83,43 s; Kurven nacheinander
  93,45 → 94,03 s, 84,26 → 84,64 s; Editor-Ausgangslinie 99,51 → 100,40 s (alles noch mit Literatur-μ). Die Ideallinie hing kaum an der wackelnden
  Mittellinie. Der Korridor ist aber schmaler (Maximum 14,4 → 8,9 m für den Fahrzeugmittelpunkt): Einmündungen zählen nicht mehr als
  Fahrbahnaufweitung. `spreewaldring_racing_line_search.py` ist veraltet und bricht an der eigenen Portprüfung ab,
  das tat es schon vor der Umstellung (1,14 s).
- **Streckengeometrie:** vollständig aus OSM rekonstruiert (way `172927073`,
  Knoten 3 bis 94, die dieselben OSM-Punkte sind - Runde schließt sich in den
  Rohdaten selbst, **keine erfundene Schließgerade mehr nötig**). Siehe
  "Spreewaldring Training Center - Streckenrekonstruktion aus OSM (NEU,
  30.08.2026)". Länge OSM-roh 2488,3 m.
- **Orthofoto-Verfeinerung** (LGB-Orthofoto, 20 cm Bodenauflösung) + Savitzky-
  Golay-Glättung (90 m Fenster) der Mittellinie: Länge **2489,9 m** (die früher hier
  genannten 2529,5 m, 13 Kurven waren der Stand vor der Glättung), 12 Kurven, Radien 11–72 m. Siehe "Orthofoto-Verfeinerung der Streckengeometrie (NEU,
  30.08.2026)".
- **Fahrbahn als Fläche statt Mittellinie** (Sättigungsschwelle statt
  Farbabstand, erfasst die weiße Randlinie korrekt mit): Hauptschleife Breite
  Median **9,60 m** (nahe Betreiberangabe 10 m), Boxengasse 11,8 m, zwei
  Verbindungsstücke A/C. Siehe "Fahrbahn als Flaeche statt Mittellinie (NEU,
  30.08.2026)".
- **Ideallinie/Rundenzeit-Fortschritt** (quasi-stationäres
  Zweipass-Punktmassenmodell, Reifen-mu-Bandbreite 1,0–1,3 aus Literatur für
  Nankang NS-R2; **gilt nur bis 01.10.2026**, seitdem Winterreifen 195/50 R16 (Hankook
  bis 18.11., ab 20.11. neue Falken HS02) mit deutlich weniger Grip):

  | Modellstufe | mu=1,0 | mu=1,3 |
  |---|---:|---:|
  | Mittellinie (keine Ideallinie) | 110,52 s | 99,54 s |
  | Krümmungsminimierung ("elastic band") | 100,51 s | 90,99 s |
  | Alternierend optimiert (Linie↔Geschwindigkeit, kombinierter Kraftkreis) | 96,03 s | 86,98 s |

  Siehe "Erste Rundenzeit-Simulation Spreewaldring", "Erster Ideallinien-Versuch
  fuer den MX-5 ND", "Alternierende Linie/Geschwindigkeits-Optimierung ..."
  (alle NEU, 30.08.2026).
- **Interaktiver Ideallinien-Editor** (`scripts/spreewaldring_racing_line_editor.py`, seit 07.11.2026 lokaler
  Python-Dienst, http://127.0.0.1:8732/; der Browser zeichnet nur, die Rechnung ist dieselbe wie in den Skripten):
  Lenkgeschwindigkeit ist jetzt eine echte physikalische
  Randbedingung (**max. 240°/s**, realistische Korrekturen ~70°/s). Nach drei
  verworfenen Fixpunkt-Ansätzen (Smootherstep-Kette, Hermite-Spline,
  Minimum-Krümmungs-QP - alle rein geometrisch, ignorieren Geschwindigkeit)
  hält der vierte: gemeinsame **querkraftbasierte Relaxation**, Fixpunkte als
  weiche Federziele (`SOFT_PIN_PULL=0,3`), 10 cm Randpuffer
  (`EDGE_MARGIN_M`). Siehe "Interaktiver Ideallinien-Editor fuer
  Spreewaldring ..." und "Nachtrag: mehrere nahe Fixpunkte ..." (beide
  07.09.2026).
- **"Natürliches Gasmodell"** (experimentell, Default AUS; Vollgas-sobald-möglich
  "Zeitoptimal" bleibt Standard): APP% aus einer an einer echten Kurve
  kalibrierten Lenkrate-Formel statt Bang-Bang, mit Ausroll-Vorausschau als
  Sicherheitsnetz (Bisektion, kann appFrac nur erhöhen, nie senken - macht das
  Modell konstruktiv nie langsamer als die reine Formel). Nach Nachrüsten
  einer **Rückschalt-Logik** in beiden Modellen (vorher konnten beide nur
  hochschalten - ein echter Bug, kostete an Kurvenausgängen bis zu 62 % der
  möglichen Beschleunigung):

  | Modell | Rundenzeit (25-Bearbeitungen-Testdatensatz, 1g-Grenze) |
  |---|---:|
  | Zeitoptimal | 99,194 s |
  | Natürliches Gasmodell | 99,337 s |

  **Hinweis 01.10.2026:** Das Antriebsmodell rechnet jetzt mit Motor-Drehträgheit
  (J_e = 0,143 kg·m²) und einer Reifen-Traktionsgrenze von 6650 N statt des
  4450-N-Deckels (siehe `performance-model.md`, Abschnitt 6). Die Szenarien von
  `spreewaldring_lap_simulation.py` werden dadurch 2,4–3,3 s schneller:
  μ=1,0: 110,52 → 107,21 s; μ=1,3: 99,54 → 96,41 s; μ=1,0 Kraftkreis:
  114,01 → 111,21 s; μ=1,3 Kraftkreis: 102,21 → 99,54 s; gemessener Kraftkreis:
  108,18 → 105,62 s. Die Editor-Werte oben stammen noch vom alten Modell.

  Beide unter der 240°/s-Lenkraten-Grenze (max. 95°/s gemessen). Siehe
  "Nachtrag (09.09.2026): 'Natuerliches Gasmodell' ueberholt 'Zeitoptimal' ..."
  und "Nachtrag (09.09.2026, Fortsetzung): Rueckschalt-Logik nachgeruestet ...".
- **Wichtige Einordnung (Nutzer):** "Zeitoptimal" ist trotz des Namens keine
  echte obere Schranke, sondern eine gierige Heuristik ohne vorausschauende
  Schaltstrategie - beide Modelle sind Arbeitsmodelle, kein bewiesenes
  Optimum. In der Realität ist eine perfekt gierige Vollgas-Strategie ohnehin
  nicht fahrbar.
- **Bremsmodell in der Rundenzeit-Simulation** integriert (reales, nicht
  theoretisches Kraftkreis-Modell) - Details siehe Abschnitt Bremsmodell unten.
- **Offen/bekannte Einschränkungen:** kein Gewichtstransfer, keine Aero; Fahrzeugbreite 1,74 m und Radstand
  2,31 m sind Annahmen (Herstellerangabe bzw. Literatur, nicht G184-vermessen);
  `spreewaldring_racing_line_search.py` hat einen eigenen, veralteten Physik-Port und läuft nicht mehr.

## Oschersleben (A-Kurs, Stand 08.11.2026)

Streckenmodell `scripts/oschersleben_track_model.py` (OSM, DOP20, DGM1, EPSG:25832), selbes Verfahren wie Spreewaldring: 3669,1 m (Betreiber 3667), Breite Median 11,07 m, 14 Kurven (7 links, 7 rechts, wie der Betreiber), Höhe 81,2–88,1 m. Nur A-Kurs (S-Kurve), Nutzerentscheid. Boxengasse seit 08.11.2026 als eigene Segmente (Einfahrt 491,8 m, Fastlane 267,0 m bei 4,05 m Breite, Arbeitsbereich 249,0 m bei 8,83 m, Ausfahrt 310,1 m, zwei Fahrerlager-Anbindungen). Im Editor nur Anzeige, die Rundensimulation fährt sie nicht; die Wiedergabe startet in Oschersleben aus der mittleren Box (Limit 80 km/h bis zur Querlinie am Westende, `pit_start_trace()`).

Simulation `scripts/oschersleben_lap_simulation.py` (NS-R2 aus den Logs): Mittellinie 133,76 s, alternierend 120,69 s, direkt auf Rundenzeit optimiert 118,92 s (im Editor nach dessen Ausreißer-Glättung 119,23 s), Nutzerlinie aus dem Editor 117,95 s; alternierend mit Literatur μ = 1,0 / 1,3: 114,24 / 104,76 s. **Ideallinie seit 08.11.2026:** `scripts/racing_line_ocp.py` (freie Bahn, Rundenzeit als Ziel, IPOPT) 113,40 s, die Startlinien enden gleich. **Die Rundensimulation rechnet seit 08.11.2026 mit Krümmung über ±6 m statt ±15 m** (`LAP_CURVATURE_WINDOW_M`), das Fenster sah Knicke nicht: Alle älteren Rundenzeiten, auch am Spreewaldring, sind zu günstig (Spreewaldring-Ausgangslinie 101,32 → 109,71 s). **Spreewaldring-Ideallinie** mit demselben Verfahren: 101,36 s, im Editor Ausgangslinie (Logbuch „Ideallinie Spreewaldring“). Keine eigene Fahrt dort, Steigung nicht in der Physik. Im Editor über das Auswahlfeld „Strecke“ (`/?track=oschersleben`). Herleitung: Logbuch [„Oschersleben“](../logs/projekt-stand.md).

## Lenkwinkel/Kurvenradius/Quergrip

- OBD-Kanal `STEER_ANGL_EPS` (Lenkwinkel) + `STEER_SPD_EPS` seit 01.09.2026
  verfügbar. Kinematisches Modell (kein Schwimmwinkel-Term):
  `omega = k(Lenkwinkel) * Lenkwinkel * v`, `a_lat = v * omega`.
- **Nullpunkt-Offset-Problem gelöst:** 8 von 9 Lenkwinkel-Logs hatten einen
  systematischen Offset (bis +148°, siehe "Zwei neue Logs vom 02.09.2026 ...").
  Korrektur per OSM-Geradeausfahrt-Methode (`steering_zero_offset.py`, GPS+
  Straßengeometrie, unabhängig vom Lenkwinkel-Kanal selbst). Offset-Drift
  INNERHALB einer Fahrt explizit geprüft und **ausgeschlossen** (Power-Check
  bestätigt: die Methode würde ab ca. 2°/h Drift zuverlässig erkennen,
  gemessen wurden <0,2°/h) - ein Offset pro Log ist ausreichend, entsteht
  vermutlich einmalig beim Sensor-/ECU-Start. **Gilt nur für den Handy-Kanal:** über 38 CAN-Fahrten
  ergab dieselbe Methode Median 0,00°, max 0,7° (Methodenrauschen). Seit 02.10.2026 läuft
  `steering_zero_offset.py` deshalb nur noch für Handy-Logs, CAN-Fahrten nehmen Offset 0. Die
  Lenkmodell-Kalibrierung ist dadurch unverändert (k1 0,020554, R² 0,990, LOO 1,20°/s).
- **Kalibrierung seit 02.10.2026 nur noch aus CAN:** 1570 Kurven aus
  `can_corner_event_analysis.py` (≥ 11 km/h), Referenz-Gierrate direkt aus
  `YawRate_CAN` statt Handy-GPS+Gyro. `k(Lenkwinkel) = k1 + k2*|Lenkwinkel|`
  mit **k1=0,020555, k2=+0,0000272, R²=0,990, LOO-RMSE=1,20°/s** (vorher
  Handy: 315 Punkte, R²=0,941, LOO 3,40°/s). Der Gain **steigt** leicht mit
  dem Lenkwinkel (passt zu tan(Radeinschlag)). Der frühere Befund „sättigender
  Gain, k2<0“ (07.09.2026) war ein Artefakt der Handy-Referenz: auf denselben
  Handy-Kurven allein ergibt sich weiter k2<0, auf CAN nicht. Handy-Kurven
  dienen nur noch als Rückfall (< 50 CAN-Punkte). Konstanten im
  Racing-Line-Editor nachgezogen. Siehe Logbuch „CAN als führende Quelle in
  der Pipeline (2026-10-02)“.
- **Kurvenradius aus dem Lenkwinkel:** nur grobe Schätzung (Median-Fehler
  19,8 %, p90 45,3 %) - **nicht** für präzise Streckengeometrie geeignet
  (dafür OSM+Orthofoto verwenden, siehe oben). Kalibrierbasis nur für
  R=10,8–81,7 m / v=11,2–71,8 km/h validiert, keine unabhängige Bestätigung
  für größere Radien (Autobahn-/Rennstrecken-Bereich). Siehe "Kurvenradius aus
  dem Lenkwinkel - Genauigkeitscheck (02.09.2026, Nutzerfrage)".
- **Methodische Einordnung a_lat_peak vs. a_lat_mean:** bei Kurven nahe/über
  der Haftgrenze (Schleudern/Übersteuern, Schwimmwinkel-Effekt) überschätzt
  `a_lat_peak` die reine Kurvenbeschleunigung deutlich - nutzerbestätigt an
  der 2,47g-Kurve (A111-Auffahrt, mean nur 1,21g). **Für Grip-/mu-Schätzungen
  `a_lat_mean` bevorzugen**, `a_lat_peak` nur zur groben Einordnung nutzen.
  Siehe "Nutzer-Bestaetigung zur 2.47g-Kurve (27.08.2026, A111-Auffahrt) ...".
- **CAN-Ablösung des OBD-Modells** (13.09.2026): `SteeringAngle_CAN` vs.
  nullpunktkorrigiertem `STEER_ANGL_EPS`: r=0,999, slope=0,977 - praktisch
  identisch, aber der CAN-Kanal hat **kein** Offset-Problem.
  `LateralAcc_CAN`/`YawRate_CAN` (RCM, direkt gemessen statt kinematisch
  hergeleitet) gegen das validierte OBD-Modell: r=0,910/0,950, RMSE
  0,069g/2,08°/s. **CAN-Lenkwinkel/RCM-Signale sind seither die bevorzugte
  Quelle für alle neuen CAN-Logs.** Siehe "Kurvenmodell, erster Baustein:
  CAN-Querdynamik-Kanaele gegen OBD-Lenkwinkelmodell validiert
  (2026-09-13)".
- **CAN-nativer Kurvendetektor** (`can_corner_event_analysis.py`) ersetzt für
  CAN-Logs die alte GPS+Gyro-Heuristik: einfache Schwellwerterkennung
  (`|a_lat|>0,15g`) direkt auf dem validierten RCM-Signal, keine
  Fensterei/Kreuzvalidierungs-Maschinerie mehr nötig. Löste zwei vom Nutzer
  gefundene Bugs des alten Ansatzes (LKW-Verkehr fragmentierte eine
  durchgehende Kurve; ein schneller Sweeper wurde komplett übersehen) sowie
  einen S-Kurven/Schikanen-Merge-Bug (Vorzeichenwechsel beendet jetzt immer
  das laufende Ereignis). Siehe "Kurvenmodell, Fortsetzung: Nutzer-Review
  deckt 2 echte Bugs auf, CAN-nativer Kurvendetektor gebaut (2026-09-13,
  selber Tag)".
- **Empirisches Kurvengeschwindigkeitsmodell:** v_peak 7–223 km/h,
  a_lat_peak 0,18–0,83g über **220 nutzerbestätigte Kurven aus 7 Fahrten**
  (Stand 14.09.2026, siehe "Kurvenmodell auf alle CAN-Logs erweitert
  (2026-09-14)"). Alles Alltagsfahrten, keine Grenzbereichsfahrt - **bestätigt
  als Untergrenze das bisherige Literatur-mu-Bracket 1,0–1,3**, ändert nichts
  daran. Ein einzelner GPS/Gyro-only-Referenzpunkt "am Limit" (ESP-Eingriff
  dokumentiert, daher eher obere Range-Grenze als sauberer Messwert) liegt als
  einziger Punkt über der unteren Bracket-Grenze.

## Kraftkreis

- `can_traction_circle.py`: Kraftkreis-Check direkt aus RCM-Signalen
  (`LateralAcc_CAN` + `LongitudinalAcc_CAN`, zeitgleich vom selben Sensor,
  keine Rückrechnung), 7 CAN-Logs, 273.280 Samples.
- Hülle ist erkennbar **nicht kreisförmig** (nach Bereinigung, siehe Korrektur
  unten): max. Bremsen **0,74g**, max. Beschleunigen **0,51g**, max. Quer
  **0,82g**. Physikalisch plausibel (Bremsen nutzt 4 Räder, Beschleunigen bei
  RWD nur die Hinterachse).
- **Korrektur (wichtig):** der ursprüngliche max-Beschleunigungswert (0,57g)
  war durch einen Schaltvorgang verunreinigt (Kupplungs-/Antriebsstrang-Schlag
  beim Wiedereinkuppeln unter Volllast, kein reines Reifentraktionslimit) -
  nach Ausschluss von Schaltfenstern (Kupplung aktiv + 1,0s Nachlauf) sinkt der
  Wert auf 0,51g, die Bremsen/Beschleunigen-Asymmetrie wird dadurch sogar
  **deutlicher** sichtbar (1,18x → 1,32x). Siehe "Kraftkreis-Check, Korrektur:
  der staerkste Radschlupf-Kandidat war ein Schaltvorgang, kein Reifenschlupf
  (2026-09-14, selber Tag)".
- Alles klar unter dem echten Reifenlimit (Alltagsfahrten) - Form-/
  Untergrenzen-Indikation, keine Grenzwertmessung. Zeigt aber, dass die
  Rundenzeit-Simulation mit EINEM gemeinsamen mu für Kurve und Bremse die
  reale Asymmetrie verschenkt (bisher nicht umgesetzt, siehe Spreewaldring-
  Abschnitt).
- Radschlupf-Kandidaten aus den 4 `WheelSpeed_CAN`-Kanälen sind **nicht
  belastbar** - dasselbe Rauschniveau (bis 4,5 km/h Abweichung) tritt auch bei
  unbelasteter Geradeausfahrt ohne jede Beschleunigung auf.
- **Je Reifensatz (30.11.2026, `grip_circle_by_tire.py`, Plot `results/grip_circle_by_tire.png`):**
  0,5-s-Mittel, ohne Schalten und < 20 km/h, Hülle = 99,5-%-Perzentil je 15°-Sektor, alle 24 Sektoren
  mit ≥ 50 Proben. Quer −/+ | Bremsen | Beschleunigen [g]:
  NS-R2 (52 Logs, 12,3 h, ~20 °C) 0,79/0,89 | 0,95 | 0,53;
  Hankook abgefahren (74 Logs, 22,6 h, ~10 °C) 0,77/0,80 | 0,75 | 0,55;
  Falken (34 Logs, 8,2 h, ~3 °C) 0,61/0,70 | 0,76 | 0,45.
  Weiterhin Fahrintensität, nicht Limit; Reifenlimit nur an ABS/TCS-Proben belegt (NS-R2 662, u. a.
  ABS-Bremsungen bei ~0,9 g; Hankook 384; Falken 194, Median r nur 0,37 g = Eingriffe bei Glätte/Nässe).
  Temperatur und Fahrbahn unterscheiden sich je Satz, kein reiner Reifenvergleich.

## Bremsmodell

- **CAN-Bremsereignisse seit 02.10.2026** (`can_brake_event_analysis.py`, läuft für jedes neue
  CAN-Log): 1028 Bremsungen aus 61 CAN-Fahrten. Die Verzögerung aus `LongitudinalAcc_CAN` stimmt
  mit der aus dem Tempoabfall überein (r=0,964, Verhältnis 0,99). Mittlere Verzögerung p50/p95
  0,15/0,29 g; **ABS-Bremsungen 0,69–0,79 g** (4 Fälle, 15.09./26.09./01.10., alle noch NS-R2).
  **`BRAKE_CAP_G` seit 02.10. = 0,762 g** (Nutzerentscheid: Bremsmodell auf den performanteren
  Semis NS-R2, Winterreifen bleiben vermutlich dahinter zurück): härteste ABS-Bremsung ≥ 1,5 s der
  NS-R2-Fahrten (15.09. 171047, 112→57 km/h). Das formale Maximum 0,802 g ist ein 0,78-s-Ereignis
  bei 45 km/h. Vorher 0,4772 g aus Handy/OBD (deutlich unterschätzt). Rundenzeit bei μ=1,0:
  theoretisches Reifenlimit 102,73 s, mit 0,762 g 103,00 s (+0,27 s; mit 0,477 g waren es ~+2 s).
- Reales, datenbasiertes Bremsmodell (229 echte Bremsvorgänge aus
  `BFP_PRE_MZ` + OBD-Tempoabfall, `scripts/braking_model.py`) ersetzt die
  reine Reifenkraftkreis-Theorie für die Längsverzögerung in der
  Rundenzeit-Simulation.
- **`BRAKE_CAP_G`** (bis 01.10. 0,4772 aus Handy/OBD, seit 02.10. 0,762 aus CAN, siehe oben) ist Standard-Default
  in `simulate_lap_combined_friction()` - gilt nur für die
  Längsverzögerung, nicht die Kurven-Querbeschleunigung
  (`brake_cap_g=None` erzwingt weiterhin das alte theoretische Verhalten für
  Vergleiche). Effekt (02.10., CAN-Bremsungen NS-R2, μ=1,0): theoretisch (Reifenkraftkreis)
  102,73 s, real Median (0,146g) +11,08 s, p95 (0,292g) +3,83 s, Standard (0,762g) +0,27 s.
- Zwei "Bang-Bang"-Glättungen für realistischeres, fahrbares Pedalverhalten:
  1. **Vollgas-Inseln** kürzer als `MIN_ACCEL_HOLD_M=40m` zwischen zwei
     Bremszonen werden zu konstanter Teillast geglättet
     (`smooth_wasted_accel_brake`).
  2. **Isolierte kurze Bremsinseln** (Spiegelfall) werden rückwärts in eine
     sanftere Verzögerung vorverlegt (`smooth_short_brake_spikes`) - die
     Zielgeschwindigkeit am Ende bleibt exakt erhalten.
- Verlässliches Kriterium für eine echte Bang-Bang-Stelle: lokale Extrema in
  v(s) (Vorzeichenwechsel der Steigung), **nicht** das rohe Brems-Flag (das
  flackert normal an jedem Kurvenscheitel, viele Falsch-Positive).
  Systematisch über die GANZE Runde verifiziert, nicht nur am Einzelbeispiel.
- Teillast-Prozentanzeige korrigiert: `throttleFrac` jetzt als Anteil der
  Radkraft im Bereich [`coastAccel()`, `accel_envelope()`] statt Anteil der
  Netto-Beschleunigung (vorher zeigte reines Geschwindigkeit-Halten
  fälschlich 0 % Gas).
- Bekannte Grenzen: `MIN_ACCEL_HOLD_M=40m` ist eine grobe Schätzung (Committing-
  Zeit für Pedalwechsel), kein gemessener Wert. Ein kleines Restrauschen in
  Kurve 1 (Array-Nahtstelle des Optimierungsfensters) bleibt bestehen - drei
  reine Geometrie-Glättungsansätze getestet und verworfen (machten die
  Rundenzeit alle schlechter), Teillast-Glättung bleibt der richtige Hebel für
  diese Fehlerklasse. Siehe "Nachtrag: reales Bremsmodell uebernommen,
  Bang-Bang-Glaettung fuer beide Pedale, systematisch auf der ganzen Runde
  verifiziert (08.09.2026)".

## Schaltzeiten/Zugkraftunterbrechung

- **Erster CAN-Kupplungsdaten-Check** (14.09.2026): reale
  Kupplungsbetätigungsdauer 0,96–2,40 s (Median je Gangpaar 1,12–1,61 s)
  gegen die `ATTACK_SHIFT_S`-Defaults aus [Performance-Modell-Status](performance-model.md)
  (0,15/0,15/0,17/0,23/0,25 s für 1→2 bis 5→6, Literatur-Default für maximale
  Fahrleistung) - **4,5x (5→6) bis 10,7x (1→2) langsamer**. Einordnung: kein
  Widerspruch zu `ATTACK_SHIFT_S`, da alle bisherigen CAN-Logs entspannte
  Alltagsfahrten sind, keine Attack-Fahrt. Siehe "Schaltzeit-Check aus
  CAN-Kupplungsdaten: reale Schaltzeiten 4.5-10.7x langsamer als
  ATTACK_SHIFT_S (2026-09-14, selber Tag)".
- **Neuester Stand, höchste Priorität (18.09.2026):** Kupplungsbetätigungsdauer
  ist nur ein Proxy, **kein direktes Maß für den tatsächlichen
  Vortriebsverlust**. Neues Skript `shift_traction_gap_analysis.py` misst die
  echte Zugkraftlücke direkt aus der Hinterachs-Radgeschwindigkeit
  (angetriebene Räder; die Vorderachse dippt ~0,10s später - Hecktriebler-
  Signatur, Vorderachse spürt den Drehmomentabriss nur zeitversetzt über die
  Fahrzeugverzögerung als Ganzes).

  | Gangpaar | n | Kupplungszeit (Median) | Zugkraftlücke (Median) | Verhältnis |
  |---|---:|---:|---:|---:|
  | 1→2 | 64 | 1,61 s | 0,45 s | 3,6x |
  | 2→3 | 93 | 1,40 s | 0,55 s | 2,6x |
  | 3→4 | 63 | 1,30 s | 0,80 s | 1,6x |
  | 4→5 | 20 | 1,37 s | 1,40 s | 0,98x |
  | 5→6 | 9 | 1,18 s | 0,60 s | 2,0x |

  (249 Hochschaltungen gesamt.)
- **Klarstellung zum Verhältnis mit `ATTACK_SHIFT_S`/dem alten 0,41s-Wert:**
  dieser neueste Eintrag **bestätigt die `ATTACK_SHIFT_S`-Defaults
  (0,15–0,25 s) nicht und aktualisiert sie auch nicht** - auch die
  physikalisch sauberere Zugkraftlücken-Messung bleibt eine Messung an
  entspannter Alltagsfahrt, keine Attack-/Grenzbereichsfahrt, und liegt mit
  0,45–1,40 s weiterhin deutlich über den `ATTACK_SHIFT_S`-Werten.
  `ATTACK_SHIFT_S` bleibt unverändert der Literatur-Default für die
  Hotlap-Simulation, jetzt aber mit einer methodisch saubereren
  (wenn auch weiterhin nicht-Attack-) Referenzgröße als der reinen
  Kupplungszeit. Der frühere pauschale Diagnosewert **0,41 s** (siehe
  [Performance-Modell-Status](performance-model.md)) liegt größenordnungsmäßig
  innerhalb der neuen Zugkraftlücken-Spanne, ist damit aber ebenfalls **nicht
  bestätigt** - andere Messgrundlage (ein Pauschalwert über alle
  Gänge/Situationen vs. Alltagsfahrt-Zugkraftlücke je Gangpaar), keine
  Gleichsetzung.
- **Nebenfund - selbst ertapptes Kupplungsschleifen:**
  `candump-2026-09-12_211833` (5→6 @ t=1048.0s): Kupplungszeit 2,40 s bei nur
  0,40 s echter Zugkraftlücke (Verhältnis 6,0x) - Pedal hing ~1,7 s bei ~10 %
  Restweg fest, obwohl der Schaltvorgang mechanisch längst fertig war.
  Nutzerbestätigt als echter Fahrfehler bei einem hastig abgebrochenen
  Vollgas-Run. Neues Skript `clutch_ride_detection.py` fand **6 ähnliche
  Ausreißer** (Schleifzeit 1,16–1,78 s) über 313 Gangwechsel-Ereignisse - der
  Rest der Verteilung liegt sauber unter 0,58 s.
- Beide neuen Skripte (`shift_traction_gap_analysis.py`,
  `clutch_ride_detection.py`) laufen automatisch in der täglichen Pipeline.
  Bestzeiten-Tracking je Gangpaar+Richtung (`shift_time_best.json`) sowie
  Kurven-Spitzenwert-Tracking (`corner_peak_best.json`, Stand 14.09.2026:
  rechts 0,81g/links 0,82g) laufen ebenfalls automatisch mit, neue Rekorde
  erscheinen als Info-Findings im Pipeline-Report.

## Tankstand

- **FLI-Sensor liest nichtlinear**, unterschätzt systematisch stärker nahe
  vollem Tank. Ground-Truth-Abgleich (03.09.2026, echte Zapfsäulen-Messung):
  bei FLI~15 % Unterschätzung um 2,43 l (~26,7 % relativ), bei FLI~90 %
  Unterschätzung um 4,40 l (~9,8 % relativ) - **kein konstanter Offset**,
  sondern wachsende Unterschätzung zum vollen Tank hin (typisches
  Schwimmer-/Geberverhalten).
- Tankkapazität **45 l** durch den Ground-Truth-Punkt bestätigt (9,11 l
  Restmenge + 35,89 l Nachfüllmenge = 45,00 l, exakt passend).
- Konsequenz: nur die zwei Logs mit echtem Ground-Truth-Wert
  (`2026-09-03 163254`/`165821`) wurden rückwirkend korrigiert (Masse
  +0,9 kg/+1,6 kg) - alle anderen ~60+ Logs bleiben auf der linearen Annahme
  (`level_pct/100*45l`), da der Effekt (<0,3 % der Gesamtmasse) deutlich
  unter der ohnehin bekannten WOT-Modellunsicherheit (5–8 %) liegt.
- **Offen:** nur 2 Ankerpunkte (~15 %, ~90 %) - keine vollständige
  nichtlineare FLI→Liter-Kurve rekonstruierbar, v.a. der Bereich nahe leer
  und 30–70 % fehlen noch. Siehe "Tankstand-Kalibrierung: FLI-Sensor liest
  nichtlinear, unterschaetzt v.a. nahe voll (03.09.2026)".
- Überholt seit 26.09./26.10.: Liter ≈ 3,0 + 1,10 · `Fuel_Tank` (gesättigt ab 42,8 l) und der
  Kraftstoffzähler 0x420 (4913 Schritte/l), siehe `status/can-open-fields.md`. Das Dash zeigt seit
  04.11. Zähler-Liter (voll = 45 l = 100 %, 9,5 l = 0 %), siehe `status/can-bus.md`.
