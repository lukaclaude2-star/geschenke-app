import GeschenkeCore
import SwiftUI

/// Regler mit zwei Griffen (von / bis) auf den Stufen der `BudgetSkala`.
/// Links am Anschlag = keine Untergrenze, rechts am Anschlag = keine Obergrenze.
struct BudgetRegler: View {
    @Binding var von: Double
    @Binding var bis: Double
    private let stufen = BudgetSkala.stufen
    private let griff: CGFloat = 30

    var body: some View {
        VStack(alignment: .leading, spacing: 10) {
            let grenzen = BudgetSkala.grenzen(von: von, bis: bis)
            Text(BudgetSkala.text(von: grenzen.min, bis: grenzen.max).replacingOccurrences(of: "Budget: ", with: ""))
                .font(.zuhause(.title3, .fett))
                .foregroundStyle(Look.preis)
            GeometryReader { geo in
                let breite = max(1, geo.size.width - griff)
                let iv = BudgetSkala.index(nahe: von), ib = BudgetSkala.index(nahe: bis)
                ZStack(alignment: .leading) {
                    // Eingedrückte Rille (Variante D)
                    Capsule().fill(Color(hex: Look.palette.hell ? 0xD9C7A8 : 0x24160B)).frame(height: 10)
                        .overlay {
                            Capsule().stroke(Color(hex: 0x0C0602).opacity(Look.palette.hell ? 0.25 : 0.6), lineWidth: 4)
                                .blur(radius: 2).offset(y: 2)
                                .clipShape(Capsule())
                        }
                        .padding(.horizontal, griff / 2)
                        // mittig zur Griff-Oberfläche, nicht zu Griff plus Kante
                        .offset(y: -2)
                    Capsule().fill(Look.akzent)
                        .frame(width: x(ib, breite) - x(iv, breite), height: 10)
                        .offset(y: -2)
                        .offset(x: griff / 2 + x(iv, breite))
                    knopf.offset(x: x(iv, breite))
                        // Liegen beide Griffe rechts übereinander, muss „von“ oben liegen –
                        // sonst lässt sich keiner mehr nach links ziehen.
                        .zIndex(iv > stufen.count / 2 ? 1 : 0)
                        .gesture(ziehen(breite) { neu in
                            von = stufen[BudgetSkala.vonIndex(gezogen: neu, bisIndex: BudgetSkala.index(nahe: bis))]
                        })
                    knopf.offset(x: x(ib, breite))
                        .gesture(ziehen(breite) { neu in
                            bis = stufen[BudgetSkala.bisIndex(gezogen: neu, vonIndex: BudgetSkala.index(nahe: von))]
                        })
                }
                .coordinateSpace(.named("budget"))
            }
            // Platz für die Kante unter den Griffen
            .frame(height: griff + 4)
            HStack {
                Text("\(Int(BudgetSkala.minimum)) €")
                Spacer()
                Text("\(Int(BudgetSkala.maximum)) €+")
            }
            .font(.zuhause(.caption2))
            .foregroundStyle(Look.leise)
        }
    }

    private var knopf: some View {
        Color.clear
            .frame(width: griff, height: griff)
            .dick(Circle(), farbe: Look.akzent, kante: Look.akzentKante, hoehe: 4)
            .frame(maxHeight: .infinity, alignment: .top)
    }

    private func x(_ i: Int, _ breite: CGFloat) -> CGFloat {
        CGFloat(i) / CGFloat(stufen.count - 1) * breite
    }

    private func ziehen(_ breite: CGFloat, setze: @escaping (Int) -> Void) -> some Gesture {
        DragGesture(minimumDistance: 0, coordinateSpace: .named("budget"))
            .onChanged { wert in
                let anteil = (wert.location.x - griff / 2) / breite
                let i = Int((anteil * CGFloat(stufen.count - 1)).rounded())
                setze(min(stufen.count - 1, max(0, i)))
            }
    }
}
