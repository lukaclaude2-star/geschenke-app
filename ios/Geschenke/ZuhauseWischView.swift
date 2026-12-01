import GeschenkeCore
import SwiftUI

/// Wischen im Zuhause-Stil (DESIGN.md 6b): Die Karte darunter ist verpackt und öffnet sich mit
/// dem Zug. Richtig gute Treffer (beste 10 % nach Stichwörtern, nie nach Provision) bleiben
/// verpackt und packen sich aus, sobald sie oben liegen. Vorlage: Demo `2026-11-05-wischkarte-2`.
struct ZuhauseWischView: View {
    @EnvironmentObject private var zustand: AppZustand
    @Environment(\.accessibilityReduceMotion) private var bewegungReduziert
    @ObservedObject var modell: KartenStapelModell
    @State private var versatz: CGSize = .zero
    @State private var wischt: String?
    @State private var flugJa = false
    @State private var auspackID: String?
    @State private var auspackFortschritt: Double = 0
    @State private var ausgepackt: Set<String> = []
    @State private var trefferIDs: Set<String> = []
    @State private var bewertet: Set<String> = []
    @State private var gemerkt = 0
    @State private var weitergeschoben = 0
    /// Merken über den Knopf: die Pille knallt auf die Karte, bevor sie fliegt.
    @State private var knallID: String?
    @State private var knallGross = true
    @State private var knallVibriert = false
    @State private var zucken: CGFloat = 0
    @State private var funken = 0
    @State private var funkenOrt = UnitPoint(x: 0.3, y: 0.12)
    @State private var zeigeGelernt = false
    @State private var zeigeMerkliste = false
    @State private var zeigeSoEntstehen = false
    @State private var gewichteBeimOeffnen: [Gewichtung] = []
    private let schwelle: CGFloat = 110

    private var tempo: AuspackTempo { AuspackTempo.aus(zustand.daten.auspacken) }
    private var zug: CGFloat { min(1, abs(versatz.width) / schwelle) }

    var body: some View {
        VStack(spacing: 12) {
            if let hinweis = modell.duennHinweis {
                Text(hinweis).font(.zuhause(.footnote, .halbfett)).foregroundStyle(Look.preis)
            }
            ZStack {
                if modell.stapel.isEmpty { leer } else { StapelDeko() }
                // Drei Karten: die dritte liegt unsichtbar bereit und blendet beim Wegwerfen ein
                let oben = Array(modell.stapel.prefix(3))
                ForEach(oben.reversed()) { eintrag in
                    karte(eintrag, rang: oben.firstIndex(of: eintrag) ?? 0)
                }
            }
            .frame(maxHeight: .infinity)
            .overlay {
                GeometryReader { geo in
                    Funken(ausloeser: funken)
                        .position(x: geo.size.width * funkenOrt.x, y: geo.size.height * funkenOrt.y)
                }
            }
            // Platz für das herausschauende Geschenk, damit es nicht an den Knöpfen klebt
            .padding(.bottom, 14)
            // Die Geste hängt am Stapel: Wer während Flug oder Auspacken zieht, übernimmt sofort
            // die nächste Karte (am einzelnen Kartenblatt ginge die Geste beim Wechsel verloren).
            .contentShape(Rectangle())
            .gesture(ziehen, including: modell.stapel.isEmpty ? .none : .all)
            if !modell.stapel.isEmpty {
                HStack(spacing: 14) {
                    Button { wegOben(ja: false) } label: {
                        Label("weiter", systemImage: "xmark")
                            .font(.zuhause(.headline, .fett)).foregroundStyle(Look.text)
                            .frame(maxWidth: .infinity, minHeight: 52)
                    }
                    .buttonStyle(DruckStil(farbe: Look.karte, kante: Look.karteKante))
                    Button { wegOben(ja: true) } label: {
                        Label("merken", systemImage: "heart.fill")
                            .font(.zuhause(.headline, .fett)).foregroundStyle(Look.aufFokus)
                            .frame(maxWidth: .infinity, minHeight: 52)
                    }
                    .buttonStyle(DruckStil())
                }
                .labelStyle(.titleAndIcon)
            }
        }
        .padding(.horizontal, 18)
        .padding(.bottom, 8)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .zuhauseHintergrund()
        .navigationTitle(modell.titel)
        .navigationBarTitleDisplayMode(.inline)
        // Merken spürt man deutlicher als Weiter (DESIGN.md 6)
        .sensoryFeedback(.impact(weight: .medium), trigger: gemerkt)
        .sensoryFeedback(.impact(weight: .light), trigger: weitergeschoben)
        .toolbar {
            ToolbarItemGroup(placement: .topBarTrailing) {
                // § 5b Abs. 2 UWG: Hauptkriterien der Reihenfolge direkt bei den Ergebnissen.
                Button { zeigeSoEntstehen = true } label: { Image(systemName: "info.circle") }
                    .accessibilityLabel("So entstehen die Vorschläge")
                Button { modell.zurueck() } label: { Image(systemName: "arrow.uturn.backward") }
                    .disabled(!modell.kannZurueck || wischt != nil)
                    .accessibilityLabel("Zurück")
                Button {
                    gewichteBeimOeffnen = modell.personen.map(\.gewichtung)
                    zeigeGelernt = true
                } label: { Image(systemName: "slider.horizontal.3") }
                    .accessibilityLabel("Was ich gelernt habe")
                Button { zeigeMerkliste = true } label: {
                    HStack(spacing: 3) {
                        Image(systemName: "heart.text.square")
                        Text("\(zustand.daten.merkliste.count)").font(.footnote.monospacedDigit())
                    }
                }
            }
        }
        .sheet(isPresented: $zeigeGelernt, onDismiss: {
            modell.sichernJetzt()
            if modell.personen.map(\.gewichtung) != gewichteBeimOeffnen {
                Task { await modell.neuSortieren() }
            }
        }) {
            GelerntView(modell: modell)
        }
        .sheet(isPresented: $zeigeSoEntstehen) { RechtstextBlatt(dokumentID: "nutzung") }
        .sheet(isPresented: $zeigeMerkliste) {
            NavigationStack {
                MerklisteView(zumWischen: { zeigeMerkliste = false })
                    .toolbar { ToolbarItem(placement: .topBarLeading) { Button("Fertig") { zeigeMerkliste = false } } }
            }
            .presentationBackground(Look.hintergrund)
        }
        .onChange(of: modell.stapel.map(\.id)) { alt, _ in
            bewerteNeue()
            // Beim ersten Laden packt sich ein Treffer zur Begrüßung etwas verzögert aus.
            obenPruefen(verzoegerung: alt.isEmpty ? 0.35 : 0)
        }
        .task {
            modell.verbinde(zustand)
            if modell.stapel.isEmpty { await modell.nachladen() }
            bewerteNeue()
            obenPruefen(verzoegerung: 0.35)
        }
    }

    // MARK: Karte

    @ViewBuilder private func karte(_ eintrag: StapelKarte, rang: Int) -> some View {
        let person = modell.personen[eintrag.person]
        let istOben = rang == 0
        let folgt: CGFloat = rang == 1 ? zug : 0
        ZuhauseKarte(karte: eintrag.karte,
                     grund: passtWeil(eintrag.karte, gewichtung: person.gewichtung),
                     istTreffer: trefferIDs.contains(eintrag.id),
                     name: person.name ?? "diese Person",
                     fuer: modell.istSammel ? modell.name(eintrag.person) : nil)
            .overlay { verpackung(eintrag, rang: rang, name: person.name) }
            .overlay(alignment: .top) { if istOben { stempel } }
            .overlay(alignment: .topLeading) { if istOben && knallID == eintrag.id { knallPille } }
            .modifier(Zucken(anteil: istOben ? zucken : 0))
            .scaleEffect(istOben ? 1 : 0.96 + 0.04 * folgt)
            .offset(y: istOben ? 0 : 20 * (1 - folgt))
            .offset(istOben && !bewegungReduziert ? versatz : .zero)
            .rotationEffect(.degrees(istOben && !bewegungReduziert ? Double(versatz.width / 18) : 0))
            .opacity(deckkraft(rang: rang))
            .allowsHitTesting(istOben)
            .zIndex(Double(3 - rang))
            .accessibilityElement(children: .combine)
            .accessibilityAction(named: "Merken") { wegOben(ja: true) }
            .accessibilityAction(named: "Weiter") { wegOben(ja: false) }
    }

    private func deckkraft(rang: Int) -> Double {
        switch rang {
        case 0: return bewegungReduziert && wischt != nil ? 0 : 1
        case 1: return 1
        default: return wischt != nil ? 1 : 0
        }
    }

    @ViewBuilder private func verpackung(_ eintrag: StapelKarte, rang: Int, name: String?) -> some View {
        let anhaenger = name ?? (modell.istSammel ? modell.name(eintrag.person) : "dich")
        if rang == 0 {
            if auspackID == eintrag.id {
                Verpackung(offen: 0, auspacken: auspackFortschritt, name: anhaenger, ruhig: bewegungReduziert)
            } else if bleibtVerpackt(eintrag) {
                Verpackung(offen: 0, auspacken: 0, name: anhaenger, ruhig: bewegungReduziert)
            }
        } else if rang == 2 || bleibtVerpackt(eintrag) {
            Verpackung(offen: 0, auspacken: 0, name: anhaenger, ruhig: bewegungReduziert)
        } else {
            Verpackung(offen: Double(zug), auspacken: 0, name: anhaenger, ruhig: bewegungReduziert)
        }
    }

    private var knallPille: some View {
        Text("merken").font(.zuhause(.title3, .extrafett)).foregroundStyle(Look.aufFokus)
            .padding(.horizontal, 16).padding(.vertical, 6)
            .modifier(DruckFlaeche(farbe: Look.fokus, kante: Look.fokusKante, gedrueckt: false, hoehe: 4))
            .rotationEffect(.degrees(-8))
            .scaleEffect(knallGross ? 2 : 1)
            .opacity(knallGross ? 0 : 1)
            .padding(24)
            .allowsHitTesting(false)
            .accessibilityHidden(true)
    }

    private var stempel: some View {
        WischStempel(zug: versatz.width, weiterGrund: Look.karte, rand: 20)
    }

    @ViewBuilder private var leer: some View {
        VStack(spacing: 12) {
            if modell.laedt {
                ProgressView().tint(Look.akzentText)
                Text(modell.wachtAuf ? wachtAufText : "Suche passende Geschenke …")
                    .font(.zuhause(.subheadline)).foregroundStyle(Look.leise)
            } else if let fehler = modell.fehler {
                Text(fehler).font(.zuhause(.subheadline)).foregroundStyle(Look.leise).multilineTextAlignment(.center)
                Button("Nochmal versuchen") { Task { await modell.nachladen() } }.buttonStyle(RandKnopf())
            } else {
                Image("coco-geschenk").resizable().scaledToFit().frame(width: 120).accessibilityHidden(true)
                Text("Mehr passende Geschenke habe ich gerade nicht. Lockere Budget oder Ausschlüsse im Profil oder ändere die Gewichtung oben rechts.")
                    .font(.zuhause(.subheadline)).foregroundStyle(Look.leise).multilineTextAlignment(.center)
            }
        }
        .padding()
    }

    // MARK: Ablauf

    private func bleibtVerpackt(_ eintrag: StapelKarte) -> Bool {
        tempo.dauer > 0 && trefferIDs.contains(eintrag.id) && !ausgepackt.contains(eintrag.id)
    }

    /// Entscheidet für neu geladene Karten einmal, ob sie richtig gute Treffer sind, damit sich
    /// die Auswahl beim Wegwischen nicht nach und nach verschiebt.
    private func bewerteNeue() {
        let neue = Set(modell.stapel.map(\.id)).subtracting(bewertet)
        guard !neue.isEmpty else { return }
        var treffer = Set<String>()
        for (nummer, person) in modell.personen.enumerated() {
            let karten = modell.stapel.filter { $0.person == nummer }.map(\.karte)
            treffer.formUnion(richtigGuteTreffer(karten, gewichtung: person.gewichtung))
        }
        trefferIDs.formUnion(treffer.intersection(neue))
        bewertet.formUnion(neue)
    }

    private var ziehen: some Gesture {
        DragGesture()
            .onChanged {
                // Wer während Flug oder Auspacken zieht, will weiter: alles sofort zu Ende bringen
                allesBeenden()
                versatz = CGSize(width: $0.translation.width, height: $0.translation.height * 0.3)
            }
            .onEnded { wert in
                guard let karte = modell.stapel.first, wischt == nil else { return }
                let weit = wert.translation.width
                let schwung = wert.predictedEndTranslation.width
                if weit > schwelle || schwung > schwelle * 2.6 {
                    if !bewegungReduziert {
                        funkenOrt = UnitPoint(x: 0.85, y: 0.4)
                        funken += 1
                    }
                    weg(karte, ja: true, fingerTempo: wert.velocity)
                } else if weit < -schwelle || schwung < -schwelle * 2.6 {
                    weg(karte, ja: false, fingerTempo: wert.velocity)
                } else {
                    // nicht weit genug: Karte und Verpackung gleiten im selben Takt zurück
                    withAnimation(.easeOut(duration: 0.22)) { versatz = .zero }
                }
            }
    }

    /// `fingerTempo`: Fingergeschwindigkeit beim Loslassen (pt/s), damit die Karte mit dem Schwung
    /// weiterfliegt statt abzubremsen. Knöpfe werfen mit einem ruhigen Standardtempo.
    /// Knöpfe und Bedienungshilfen: Ein zweiter Druck während Flug oder Auspacken wirft gleich
    /// die nächste Karte, statt verschluckt zu werden.
    private func wegOben(ja: Bool) {
        allesBeenden()
        guard let karte = modell.stapel.first else { return }
        if ja && !bewegungReduziert { merkenMitKnall(karte) } else { weg(karte, ja: ja) }
    }

    /// Hat sich der Stapel während des Knalls geändert (Nachladen, Umsortieren), darf die alte
    /// Kennung nicht stehen bleiben, sonst blockiert sie jedes weitere Merken.
    private func knallAbbrechen(_ karte: StapelKarte) {
        guard knallID == karte.id, wischt == nil else { return }
        ohneAnimation {
            knallID = nil
            zucken = 0
        }
    }

    /// Pille knallt auf die Karte (150 ms), Funken und Vibration, Karte zuckt (120 ms), dann fliegt sie.
    private func merkenMitKnall(_ karte: StapelKarte) {
        guard wischt == nil, knallID == nil else { return }
        ohneAnimation {
            knallID = karte.id
            knallGross = true
            knallVibriert = false
        }
        DispatchQueue.main.async {
            withAnimation(.easeOut(duration: 0.15)) { knallGross = false }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
            guard knallID == karte.id, wischt == nil else { knallAbbrechen(karte); return }
            gemerkt += 1
            knallVibriert = true
            funkenOrt = UnitPoint(x: 0.3, y: 0.12)
            funken += 1
            withAnimation(.linear(duration: 0.12)) { zucken = 1 }
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.12) {
                guard knallID == karte.id, wischt == nil else { knallAbbrechen(karte); return }
                ohneAnimation { zucken = 0 }
                weg(karte, ja: true, gespuert: true)
            }
        }
    }

    /// Bringt laufenden Flug und laufendes Auspacken sofort ans Ende; ein Treffer, der oben liegt
    /// und noch gar nicht angefangen hat, verliert seine Verpackung ohne Ablauf.
    private func allesBeenden() {
        // Ein laufender Knall wird sofort zur fertigen Entscheidung
        if let id = knallID, wischt == nil, let karte = modell.stapel.first, karte.id == id {
            ohneAnimation { zucken = 0 }
            weg(karte, ja: true, gespuert: knallVibriert)
        }
        flugAbschliessen()
        auspackenBeenden()
        if let oben = modell.stapel.first, bleibtVerpackt(oben) { ausgepackt.insert(oben.id) }
    }

    /// `gespuert`: Der Knall hat schon vibriert.
    private func weg(_ karte: StapelKarte, ja: Bool, fingerTempo: CGSize = .zero, gespuert: Bool = false) {
        guard wischt == nil, modell.stapel.first?.id == karte.id else { return }
        if bleibtVerpackt(karte) { ausgepackt.insert(karte.id) }
        if !gespuert {
            if ja { gemerkt += 1 } else { weitergeschoben += 1 }
        }
        let zielX: CGFloat = ja ? 560 : -560
        let rest = abs(zielX - versatz.width)
        let geschwindigkeit = max(abs(fingerTempo.width), 1300)
        // Routine höchstens 300 ms (DESIGN.md 6)
        let dauer = min(0.28, max(0.16, Double(rest / geschwindigkeit)))
        let zielY = versatz.height + 40 + min(120, max(-120, fingerTempo.height * 0.08))
        flugJa = ja
        withAnimation(.easeOut(duration: dauer)) {
            wischt = karte.id
            versatz = CGSize(width: zielX, height: zielY)
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + dauer) {
            if wischt == karte.id { flugAbschliessen() }
        }
    }

    private func flugAbschliessen() {
        guard let id = wischt else { return }
        ohneAnimation {
            if let karte = modell.stapel.first, karte.id == id {
                if flugJa { modell.ja(karte) } else { modell.nein(karte) }
            }
            versatz = .zero
            wischt = nil
            knallID = nil
        }
    }

    /// Liegt oben ein noch verpackter Treffer, packt er sich aus (nach Wischen, Laden, Umsortieren).
    private func obenPruefen(verzoegerung: Double) {
        guard let oben = modell.stapel.first, bleibtVerpackt(oben) else { return }
        DispatchQueue.main.asyncAfter(deadline: .now() + verzoegerung) {
            guard auspackID == nil, wischt == nil, versatz == .zero, modell.stapel.first?.id == oben.id,
                  bleibtVerpackt(oben) else { return }
            auspacken(oben)
        }
    }

    private func auspacken(_ karte: StapelKarte) {
        auspackID = karte.id
        auspackFortschritt = 0
        // Kurven wie in der Demo über die volle Dauer, aber ab 0,66 ist das Papier schon hinter
        // dem Kartenrand: dort aufhören statt stillzustehen.
        let dauer = tempo.dauer * Verpackung.ende
        DispatchQueue.main.async {
            withAnimation(.linear(duration: dauer)) { auspackFortschritt = Verpackung.ende }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + dauer + 0.02) {
            if auspackID == karte.id { auspackenBeenden() }
        }
    }

    /// Schnelles Weiterwischen: Auspacken sofort zu Ende bringen statt es abzuwarten.
    private func auspackenBeenden() {
        guard let id = auspackID else { return }
        ohneAnimation {
            ausgepackt.insert(id)
            auspackFortschritt = Verpackung.ende
            auspackID = nil
        }
    }
}

/// „merken“ und „weiter“ erscheinen beim Ziehen, auch auf der Übungskarte der Einführung.
struct WischStempel: View {
    let zug: CGFloat
    let weiterGrund: Color
    let rand: CGFloat

    var body: some View {
        HStack {
            Text("merken").font(.zuhause(.subheadline, .extrafett)).foregroundStyle(Look.aufFokus)
                .padding(.horizontal, 12).padding(.vertical, 4)
                .background(Look.fokus, in: Capsule())
                .opacity(Double(max(0, zug / 90)))
            Spacer()
            Text("weiter").font(.zuhause(.subheadline, .extrafett)).foregroundStyle(Look.text)
                .padding(.horizontal, 12).padding(.vertical, 4)
                .background(weiterGrund, in: Capsule())
                .opacity(Double(max(0, -zug / 90)))
        }
        .padding(rand)
        .allowsHitTesting(false)
    }
}

/// Produktkarte im Zuhause-Stil: Foto auf Creme, Titel, Preis und Shop, darunter warum sie passt.
struct ZuhauseKarte: View {
    let karte: Karte
    let grund: String?
    let istTreffer: Bool
    let name: String
    var fuer: String?

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ZuhauseFoto(karte: karte, ecken: 16)
                .overlay { FotoFach(ecken: 16) }
                .overlay(alignment: .topLeading) {
                    if karte.istIdee { Abzeichen(text: "Idee", gefuellt: true).padding(10) }
                }
                // Partnerlink: als Werbung erkennbar direkt an der Karte (§ 5a Abs. 4 UWG).
                .overlay(alignment: .topTrailing) {
                    if karte.istAnzeige { AnzeigeAufkleber().padding(10) }
                }
                .padding([.horizontal, .top], 12)
                .frame(maxHeight: .infinity)
            VStack(alignment: .leading, spacing: 6) {
                if let fuer { Abzeichen(text: "für \(fuer)", gefuellt: true) }
                Text(karte.titel).font(.zuhause(.headline, .halbfett)).foregroundStyle(Look.text).lineLimit(2)
                HStack(alignment: .firstTextBaseline, spacing: 8) {
                    Text(karte.preisText).font(.zuhause(.subheadline, .extrafett)).foregroundStyle(Look.preis)
                        .padding(.horizontal, 8).padding(.vertical, 2)
                        .dick(Capsule(), farbe: Look.flaeche, kante: Look.flaecheKante, hoehe: 3)
                    if !karte.versandHinweis.isEmpty {
                        Text(karte.versandHinweis).font(.zuhause(.caption)).foregroundStyle(Look.leise).fixedSize()
                    }
                    Text(karte.shop).font(.zuhause(.footnote)).foregroundStyle(Look.leise).lineLimit(1)
                }
                if istTreffer {
                    Text("passt besonders gut zu \(name)").font(.zuhause(.footnote, .fett)).foregroundStyle(Look.fokusText)
                } else if let grund {
                    Text(grund).font(.zuhause(.caption, .halbfett)).foregroundStyle(Look.text)
                        .padding(.horizontal, 10).padding(.vertical, 3)
                        .background(Look.flaeche, in: Capsule())
                        .overlay(Capsule().stroke(Color(hex: Look.palette.hell ? 0xE0D0B5 : 0x7B5930), lineWidth: 1))
                }
            }
            .padding(.horizontal, 16).padding(.vertical, 12)
            .frame(maxWidth: .infinity, alignment: .leading)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        // Kein clipShape danach: es würde Kante und Schatten abschneiden
        .zuhauseKarte(ecken: 24)
    }
}

/// Das Foto liegt in einem Fach: Schatten innen oben, helle Kante unten (Variante D).
struct FotoFach: View {
    let ecken: CGFloat

    var body: some View {
        let form = RoundedRectangle(cornerRadius: ecken)
        ZStack {
            form.stroke(Color(hex: 0x3C230F).opacity(0.42), lineWidth: 10)
                .blur(radius: 5)
                .offset(y: 5)
            form.strokeBorder(Look.fase, lineWidth: 1.5)
                .mask(alignment: .bottom) { Rectangle().frame(height: 6) }
        }
        .clipShape(form)
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }
}

/// Partnerlink-Hinweis als schräger Aufkleber: dunkle Schrift auf hellem Papier, gut lesbar
/// auch auf dem Creme-Foto (§ 5a Abs. 4 UWG).
struct AnzeigeAufkleber: View {
    var body: some View {
        Text("Anzeige")
            .font(.zuhause(.caption, .fett))
            .foregroundStyle(Color(hex: 0x23160C))
            .padding(.horizontal, 9).padding(.vertical, 3)
            .dick(RoundedRectangle(cornerRadius: 5), farbe: Color(hex: Look.palette.hell ? 0xFBF1DE : 0xF6E7C8),
                  kante: Color(hex: 0xB9A27E), hoehe: 2)
            .rotationEffect(.degrees(4))
    }
}

/// Drei verpackte Geschenke schräg hinter der Wischkarte: der Stapel hat sichtbar Tiefe.
struct StapelDeko: View {
    var body: some View {
        let hell = Look.palette.hell
        ZStack {
            paket(farbe: Color(hex: 0x5B7432), kante: Color(hex: 0x3F5222), winkel: -7)
            paket(farbe: Look.akzent, kante: Look.akzentKante, winkel: 8)
            paket(farbe: Color(hex: hell ? 0xBE4A2E : 0xC9573A), kante: Color(hex: 0x8E3B26), winkel: -4.5)
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    private func paket(farbe: Color, kante: Color, winkel: Double) -> some View {
        let form = RoundedRectangle(cornerRadius: 24)
        return form.fill(farbe)
            .overlay {
                // Kreuzband in Creme
                ZStack {
                    Look.creme.frame(width: 22)
                    Look.creme.frame(height: 22)
                }
                .clipShape(form)
            }
            .background(form.fill(kante).offset(y: 7))
            .padding(.horizontal, 14).padding(.vertical, 24)
            .rotationEffect(.degrees(winkel))
    }
}

/// Kurzes Zucken der Karte beim Merken: hin und her, schnell ausklingend, nichts Federndes.
struct Zucken: GeometryEffect {
    var anteil: CGFloat
    var animatableData: CGFloat {
        get { anteil }
        set { anteil = newValue }
    }

    func effectValue(size: CGSize) -> ProjectionTransform {
        let x = sin(anteil * .pi * 4) * 6 * (1 - anteil)
        return ProjectionTransform(CGAffineTransform(translationX: x, y: 0))
    }
}

/// Funken in Limette, Kupfer und Lampengelb beim Merken (fliegen 350 ms nach außen und verblassen).
struct Funken: View {
    let ausloeser: Int
    @State private var fortschritt: CGFloat = 1

    var body: some View {
        let farben = [Look.fokus, Look.akzent, Look.licht]
        ZStack {
            ForEach(0..<14, id: \.self) { nummer in
                let winkel = Double(nummer) / 14 * 2 * .pi
                let weite: CGFloat = nummer.isMultiple(of: 3) ? 110 : 80
                Capsule().fill(farben[nummer % 3])
                    .frame(width: 4, height: 11)
                    .rotationEffect(.radians(winkel + .pi / 2))
                    .offset(x: cos(winkel) * weite * fortschritt, y: sin(winkel) * weite * fortschritt)
            }
        }
        .opacity(Double(1 - fortschritt))
        .allowsHitTesting(false)
        .accessibilityHidden(true)
        .onChange(of: ausloeser) {
            ohneAnimation { fortschritt = 0 }
            DispatchQueue.main.async {
                withAnimation(.easeOut(duration: 0.35)) { fortschritt = 1 }
            }
        }
    }
}
