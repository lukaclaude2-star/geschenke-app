# App Store: Checkliste für Luka

Stand 05.11.2026, Abschnitte 3, 4, 7 und 8 aktualisiert am 02.12.2026 (Sicherheitscheck).
Was Claude schon gebaut hat, steht unten unter „Erledigt“. Hintergrund und
Quellen: `recherche.md`. Prüfen, was automatisch prüfbar ist:
`python scripts/pruefe_store_bereit.py --live`

## 1. Vorher klären (nur du)

- [ ] **Gewerbe anmelden**, bevor die erste Provision fließt. Partnerlinks sind gewerblich,
      auch wenn die App gratis ist. Siehe Vault `Projekte/gewerbe` und `Wissen/kleingewerbe-als-schueler`.
- [ ] **Apple Developer Program** (99 $ im Jahr) als Einzelperson. Dein Name steht dann als
      Anbieter im Store.
- [ ] **Welche Adresse wird öffentlich?** Impressum und EU-Händlerstatus (DSA) verlangen eine
      Anschrift, unter der man dir Post zustellen kann, dazu Telefon und E-Mail. Ohne Firmenadresse
      ist das deine Wohnadresse. Eine Geschäftsadresse oder ein Impressum-Service kostet Geld.
- [ ] **Eigene E-Mail für die App** anlegen (z. B. neues Gmail-Konto). Sie steht öffentlich im
      Impressum, im Store und auf der Support-Seite.
- [ ] **App-Name:** „Geschenke“ ist im Store sicher vergeben. Vor der Wahl im Markenregister
      suchen: register.dpma.de und euipo.europa.eu (kostenlos).

## 2. Angaben eintragen (Claude macht das, wenn du sie nennst)

- [ ] Name, Straße, PLZ und Ort, E-Mail, Telefon → `rechtliches/rechtliches.json` (Abschnitt
      `angaben`). Die Webseiten zeigen sie nach dem nächsten Render-Deploy, die App erst mit dem
      nächsten App-Build (die Texte liegen offline in der App).
- [x] **USt-IdNr.** ins Impressum: seit 23.12.2026, als `ust_idnr` in `IMPRESSUM_JSON`
      (Render und GitHub-Secret). Die Steuernummer gehört nicht hinein.

## 3. Groq (2 Minuten, kostenlos)

- [ ] console.groq.com → Settings → **Data Controls → Zero Data Retention** einschalten. Dann
      speichert Groq gar nichts mehr. Sag Claude Bescheid, dann fällt der Satz „bis zu 30 Tage“
      aus Datenschutzerklärung und Zustimmung.

- [ ] **Render:** im Dashboard prüfen, dass der Dienst in **Frankfurt** läuft (`render.yaml` sagt
      es, die Datenschutzerklärung auch). Außerdem nachsehen, ob der Auftragsverarbeitungsvertrag
      (render.com/dpa) automatisch gilt oder im Dashboard abgeschlossen werden muss.
- [ ] **Render-Tarif des Workspace** prüfen (Workspace Settings → Plan). Die Datenschutzerklärung
      sagt „Protokolle 7 Tage“, das gilt laut render.com/docs/logging für **Hobby**. Bei Pro sind
      es 14 Tage: dann Claude Bescheid sagen.

## 4. App Store Connect

- [ ] **Händlerstatus (DSA):** Geschäftlich → Compliance → „Händler“ (Trader) wählen, weil du
      Provision verdienst. Adresse, Telefon, E-Mail bestätigen (Apple schickt Codes an beide).
      Ohne Status ist die App in der EU nicht im Store.
- [ ] **Neue App:** Bundle-ID `de.luka.geschenke`, Sprache Deutsch, Kategorie Lifestyle
      (Zweitkategorie Shopping).
- [ ] **URLs:**
      - Datenschutz: `https://geschenke.onrender.com/datenschutz`
      - Support: `https://geschenke.onrender.com/support`
- [ ] **App-Datenschutz** (das „Etikett“ im Store), passend zum Privacy Manifest in der App:
      - Werden Daten erhoben? **Ja**
      - Typ: **Nutzerinhalte → Andere Nutzerinhalte**
      - Zweck: **App-Funktionalität**
      - Mit der Identität verknüpft? **Nein**
      - Für Tracking verwendet? **Nein**
      - **Produktinteraktion** (Nutzungsdaten): nur ankreuzen, solange Groq ohne Zero Data
        Retention bis zu 30 Tage protokolliert. Grund: Für Ideenkarten geht mit, welche Ideen schon
        gezeigt wurden (nur deren Kurz-IDs, `app/ideen.py`); das kann dann bei Groq liegen. Die
        Wunsch-Gewichte gehören zur Beschreibung der Person und fallen schon unter „Andere
        Nutzerinhalte“. Wenn ja: ebenfalls App-Funktionalität, nicht verknüpft, kein Tracking,
        und Claude ergänzt `NSPrivacyCollectedDataTypeProductInteraction`
        im Privacy Manifest (Etikett und Manifest müssen gleich sein). Mit Zero Data Retention:
        nicht ankreuzen.
      - Sonst nichts ankreuzen (keine Kennungen, kein Standort, keine Kontakte). E-Mails an den
        Support kommen nicht über die App und gehören nicht ins Etikett. „Sensible Infos“ nicht
        ankreuzen: Die App fragt nicht danach und bittet, Gesundheitsangaben wegzulassen.
- [ ] **Altersfreigabe** (Fragebogen mit 4+/9+/13+/16+/18+, Stand der Apple-Referenz
      „Age ratings values and definitions“ am 02.12.2026). Ehrlich beantworten:
      - **Alkohol, Tabak oder Drogen: „Infrequent“ (selten)** → **13+**. Im Katalog sind rund
        1.800 Alkohol-Produkte (Wein, Gin, Tasting-Sets) von knapp 45.000; sie kommen nur, wenn die
        Person dazu passt. „Frequent“ hieße 18+.
      - **Sexualität oder Nacktheit** (drei Punkte: „Mature or Suggestive Themes“, „Sexual Content
        or Nudity“, „Graphic Sexual Content and Nudity“). Der Server-Fix aus dem Sicherheitscheck
        sitzt in `GESPERRT_MUSTER` (`app/vokabular.py`), nicht in `ramsch.json`: Sexspielzeug,
        Erotik, Tabak (auch Tabak-Samensets), Cannabis und Dampfer kommen nie. **Dessous sperrt er
        nicht:** laut Prüfer 151 Hunkemöller-Produkte (Strings, Bodys, BHs), dazu rund 30
        Wäsche-Titel anderer Shops (Mey, Calida, Falke, SKIMS). Apple zählt zu „Mature or
        Suggestive Themes“ ausdrücklich „sensual or suggestive imagery, censored or implied nudity“,
        zu „Sexual Content or Nudity“ „brief or partial nudity“ (Quelle: Apple, „Age ratings values
        and definitions“, developer.apple.com/help/app-store-connect/reference/app-information/age-ratings-values-and-definitions,
        abgerufen 02.12.2026). Ehrliche Antwort, **Entscheidung bei dir**:
        - *Dessous bleiben drin:* Mature or Suggestive Themes **Infrequent** (9+), Sexual Content
          or Nudity **Infrequent** (13+, vorsichtig, weil Produktfotos Models in Unterwäsche zeigen
          können), Graphic **None**. Ergebnis bleibt **13+**, das gibt der Alkohol ohnehin. Tauchen
          Dessous im Test bei einer Partnerin ständig auf, ist Suggestive „Frequent“, das hieße 16+.
        - *Dessous gesperrt* (in allen Shops, nicht nur Hunkemöller; Server-Arbeit an
          `GESPERRT_MUSTER`): alle drei **None**. Ergebnis bleibt **13+** wegen Alkohol.
      - **Werbung: Ja** (Partnerlinks mit „Anzeige“, auch wenn heute noch keine aktiv sind;
        bleibt 4+ und erspart eine neue Antwort, wenn Awin kommt).
      - **Uneingeschränkter Webzugriff: Nein** (Shop-Links öffnen Safari, keine Webansicht in der
        App). „Ja“ hieße 16+.
      - **Nutzergenerierte Inhalte: Nein, Nachrichten und Chat zwischen Nutzern: Nein** (der Chat
        ist nur mit der KI, niemand sieht Texte anderer). Fragt der Fragebogen eigens nach KI oder
        Chatbots, dort **Ja**. Apples Referenzseite führt dafür am 02.12. keinen eigenen Punkt.
      - Gewalt, Glücksspiel, Gewinnspiele, Medizin, Horror, Schimpfwörter, Social Media, Dating,
        Standort, Kindersicherung, Altersprüfung: **Nein**.
      - Ergebnis: **13+**. Wenn Apple trotzdem höher einstuft, nicht diskutieren, sondern Claude
        Bescheid sagen (dann eher Alkohol für junge Nutzer filtern als die Angabe schönen).
- [ ] **Verschlüsselung:** nichts zu tun, steht in der App (`ITSAppUsesNonExemptEncryption = false`).
- [ ] **Screenshots:** Apple verlangt die größte iPhone-Größe (6,9 Zoll, 1320 × 2868). Mach
      Bildschirmfotos am iPhone 14, Claude bringt sie auf das Format.
- [ ] **Hinweise für die Prüfung** (App Review Information → Notes), auf Englisch einfügen:

```
No account or login is needed.
The app uses a free server that can take up to 60 seconds to wake up on the very first request.
On launch the app only calls a status endpoint (/health) to wake the server. It sends no user
data.
The conversation uses a third-party AI (Groq). Before any conversation text or description of a
person is sent, the app explains what is shared and with whom and asks for explicit permission
(Guideline 5.1.2(i)). The permission can be withdrawn in Settings.
Product photos load directly from the shops' image servers.
Product links open the shop in Safari; purchases happen in the shops (Guideline 3.1.3(e)).
The app sells nothing itself.
This version contains no affiliate links. Affiliate links added later will be labeled "Anzeige"
(German for "Ad").
Legal notice and privacy policy: Settings → Datenschutz und Rechtliches.
```

Den Satz „This version contains no affiliate links“ nur so lassen, wenn wirklich keine
Partnerlinks aktiv sind (heute: keine). Sind welche aktiv, ersetzen durch:
`Affiliate links are labeled "Anzeige" (German for "Ad"). Commission does not affect the order.`

- [ ] **Während der Prüfung:** GitHub → Actions → „Server wachhalten“ → Run workflow (hält 6 Stunden
      wach, danach bei Bedarf neu starten).

## 5. Signieren und Hochladen ohne Mac (Claude baut es, sobald das Konto da ist)

Heute baut die CI unsigniert für SideStore. Für den Store braucht es zusätzlich, alles im
Entwicklerportal und als GitHub-Secrets:
- [ ] Distribution-Zertifikat (Claude erzeugt die Anfrage per `openssl`, du lädst sie hoch)
- [ ] App-Store-Provisioning-Profil für `de.luka.geschenke`
- [ ] App-Store-Connect-API-Schlüssel (Rolle „App Manager“)
Dann lädt ein Workflow den Build zu TestFlight hoch. Erst TestFlight testen, dann einreichen.

## 6. Geld verdienen

- [ ] **Awin** (nach dem Gewerbe): als Werbefläche die App angeben. Feeds aus Partnerprogrammen
      erlauben die Produktfotos. Partnerlinks bekommen in der App automatisch „Anzeige“, solange
      ihre Domain in `app/partnerlinks.py` steht (Awin ja). Bei jedem neuen Netzwerk (z. B. CJ)
      oder eigenem Shop-Programm: Claude die Domain nachtragen lassen, sonst fehlt „Anzeige“.
- [ ] **Amazon PartnerNet** (später): Dann muss der Satz „Als Amazon-Partner verdiene ich an
      qualifizierten Verkäufen.“ in „So entstehen die Vorschläge“ (Claude ergänzt). Vorher prüfen:
      Amazon erlaubt Preisangaben nur aus der eigenen Schnittstelle; die geschätzten Preisspannen
      der Ideenkarten müssten dann eventuell weg.

## 7. Restrisiken (bewusst entscheiden)

1. **Produktfotos ohne Vertrag:** Die App bindet Fotos der Shops direkt ein (keine Kopie). Das ist
   deutlich weniger riskant als Kopieren, aber nicht null. Am sichersten: zum Start nur Shops,
   mit denen ein Partnervertrag besteht.
2. **Preisangaben:** Karte und Merkliste zeigen „zzgl. Versand“, die Detailansicht
   „inkl. MwSt., zzgl. Versand“. Es fehlt ein Stand-Datum am Preis („Stand TT.MM.“): Dafür muss
   der Server je Produkt das Abrufdatum mitliefern. Die Preise sind so alt wie die letzte
   Sammlung der Quellen (Stand 02.12.: Quellen vom 07.11.).
3. **Öffentliche Adresse** (siehe oben).
4. **Kein echter Schutz des App-Tokens:** Er steckt in jeder öffentlichen App. Die Drosselung
   (15 Anfragen pro Minute, 200 am Tag je Verbindung, die Sammelsuche zählt je Person) begrenzt,
   was eine Verbindung vom Groq-Kontingent verbrauchen kann. Wer viele IP-Adressen hat, kommt
   trotzdem weiter. Echter Schutz (App Attest) geht erst mit dem bezahlten Konto.
5. **Geteilte IP-Adresse:** Eine Schulklasse im selben WLAN zählt als eine Verbindung. Probieren
   viele gleichzeitig, kommt „Gerade kommen sehr viele Anfragen“. Bei Bedarf Grenzen anheben
   (`DROSSEL_PRO_MINUTE`, `DROSSEL_PRO_TAG` als Umgebungsvariable bei Render).

## 8. Am iPhone testen (nächste SideStore-Version)

- [ ] Neue Suche → erst „bevor wir loslegen.“, „Nicht jetzt“ geht zurück, „Einverstanden“ startet.
- [ ] Gespeichertes Profil wischen nach Widerruf → wieder die Zustimmung.
- [ ] Widerruf mitten in der Suche: Start → Neue Suche → Chat → Wischen, dann im Reiter
      Einstellungen widerrufen, zurück zum Start-Reiter → Wischen und Chat dürfen nicht weiterlaufen.
- [ ] Profil per Chat ändern ohne Zustimmung → Zustimmung als Blatt, danach wird gesendet.
- [ ] Chat zeigt oben „Du schreibst mit einer KI. Sie kann sich irren.“
- [ ] Einstellungen → Datenschutz und Rechtliches: Impressum, Datenschutzerklärung, So entstehen
      die Vorschläge, Hilfe und Kontakt, Lizenzen lesbar, Links tippbar.
- [ ] Beim Wischen oben das Info-Symbol → „So entstehen die Vorschläge“.
- [ ] „Alle Daten löschen“ → Rückfrage, danach leer, Einführung kommt nicht wieder.
- [ ] Das Token-Feld in den Einstellungen ist weg.
- [ ] Nach dem Update fragt die App einmal neu nach der Zustimmung (Zustimmungstext Version 2)
      und zeigt den Satz „keine Einwilligung nach Art. 6 Abs. 1 lit. a“ lesbar, auch bei sehr
      großer Schrift.
- [ ] Merkliste → Produkt antippen: unter Preis und Shop steht „inkl. MwSt., zzgl. Versand“,
      der Shopname wird nicht abgeschnitten (auch Schriftstufe „Sehr groß“). Bei Ideenkarten
      steht nichts.

## Erledigt (Claude, 05.11.2026, Zweig `app-store-recht`)

- Zustimmung vor dem ersten KI-Kontakt, widerrufbar (Apple 5.1.2(i)); KI-Hinweis im Chat (AI Act)
- Impressum, Datenschutzerklärung, „So entstehen die Vorschläge“, Hilfe, Lizenzen: in der App
  (offline, 2 Tipper) und als Webseiten
- „Anzeige“ an Partnerlinks (Karte und Merkliste), Erklärung der Reihenfolge beim Wischen
- „Alle Daten löschen“ (auch alte Sicherungsdateien)
- Privacy Manifest, Verschlüsselungs-Angabe, CI prüft beides in jedem Build
- Server: Drosselung je Verbindung, Längen- und Größengrenzen (auch für Wünsche und Ausschlüsse),
  Sicherheits-Header, `/docs` aus, keine Nutzertexte mehr im Log, nur Web-Links werden geöffnet
- Abhängigkeits-Prüfung (`pip-audit`) in der CI, Geheimnis-Scan über den Git-Verlauf (sauber)
- Workflow „Server wachhalten“ für die Prüfphase
