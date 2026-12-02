import GeschenkeCore
import SwiftUI

/// Detailansicht eines gemerkten Produkts: großes Foto, Preis, Shop und Kurzbeschreibung,
/// erst dann der Weg zum Shop (Luka, 01.12.2026: nicht direkt auf den Link schicken).
struct ProduktDetailView: View {
    let eintrag: MerkEintrag
    @Environment(\.openURL) private var oeffnen

    var body: some View {
        let karte = eintrag.karte
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                ZuhauseFoto(karte: karte, ecken: 18)
                    .aspectRatio(1, contentMode: .fit)
                    .overlay { FotoFach(ecken: 18) }
                    .overlay(alignment: .topLeading) {
                        if karte.istIdee { Abzeichen(text: "Idee", gefuellt: true).padding(12) }
                    }
                    // Partnerlink: als Werbung erkennbar (§ 5a Abs. 4 UWG)
                    .overlay(alignment: .topTrailing) {
                        if karte.istAnzeige { AnzeigeAufkleber().padding(12) }
                    }
                    .padding(12)
                    .leicht(RoundedRectangle(cornerRadius: 28), farbe: Look.karte, kante: Look.karteKante)

                VStack(alignment: .leading, spacing: 8) {
                    Abzeichen(text: "für \(eintrag.fuer)", gefuellt: true)
                    Text(karte.titel).font(.titel(.title2)).foregroundStyle(Look.text)
                        .fixedSize(horizontal: false, vertical: true)
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        Text(karte.preisText).font(.zuhause(.title3, .extrafett)).foregroundStyle(Look.preis)
                        Text(karte.shop).font(.zuhause(.subheadline)).foregroundStyle(Look.leise).lineLimit(1)
                    }
                    // Eigene Zeile direkt unter dem Preis: Neben Preis und Shop würde der Hinweis
                    // bei großer Schrift den Shopnamen abschneiden.
                    if !karte.preisHinweis.isEmpty {
                        Text(karte.preisHinweis).font(.zuhause(.footnote)).foregroundStyle(Look.leise)
                    }
                }

                if let text = karte.beschreibung, !text.isEmpty {
                    Text(text).font(.zuhause(.body)).foregroundStyle(Look.text)
                        .fixedSize(horizontal: false, vertical: true)
                }

                if let url = karte.sichererLink {
                    Button { oeffnen(url) } label: {
                        Label(karte.istIdee ? "Bei \(karte.shop) suchen" : "Bei \(karte.shop) ansehen",
                              systemImage: "arrow.up.right")
                            .font(.zuhause(.headline, .fett)).foregroundStyle(Look.aufFokus)
                            .frame(maxWidth: .infinity, minHeight: 50)
                    }
                    .buttonStyle(DruckStil())
                    .padding(.top, 4)
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 8)
            .padding(.bottom, 24)
        }
        .zuhauseHintergrund()
        .navigationBarTitleDisplayMode(.inline)
    }
}
