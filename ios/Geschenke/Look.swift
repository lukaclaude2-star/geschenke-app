import GeschenkeCore
import SwiftUI

/// Farben der App im Design „Zuhause“ (DESIGN.md 2). Die Werte kommen aus `Designs` im Kern.
enum Look {
    /// Wird von der Wurzel gesetzt; die Wurzel hängt an `.id(...)` und zeichnet beim Wechsel neu.
    static var palette: Palette = Designs.zuhauseAbend

    static var hintergrund: Color { Color(hex: palette.hintergrund) }
    static var karte: Color { Color(hex: palette.karte) }
    static var rand: Color { Color(hex: palette.rand) }
    static var akzent: Color { Color(hex: palette.akzent) }
    /// Akzent als Schrift oder Symbol auf dem Grund: Kupfer erreicht in Hell nur 2,97, dort
    /// deshalb Rotdunkel (5,64). Als Fläche bleibt überall `akzent`.
    static var akzentText: Color { palette.hell ? Color(hex: palette.preis) : akzent }
    static var aufAkzent: Color { Color(hex: palette.aufAkzent) }
    /// Limette fürs Wichtigste auf dem Bildschirm (DESIGN.md 2); Kupfer bleibt für Nebensachen.
    static var fokus: Color { Color(hex: palette.fokus) }
    static var aufFokus: Color { Color(hex: palette.aufFokus) }
    static var fokusText: Color { Color(hex: palette.fokusText) }
    static var preis: Color { Color(hex: palette.preis) }
    static var text: Color { Color(hex: palette.text) }
    /// Zweitrangiger Text: feste Palettenfarbe statt Deckkraft (Kontrast geprüft in palette-zuhause.md)
    static var leise: Color { Color(hex: palette.hell ? 0x7B5930 : 0xC0AE88) }
    /// Feine Linie um Knöpfe und Chips
    static var linie: Color { palette.hell ? Color(hex: 0x23160C).opacity(0.25) : Color(hex: 0x7B5930) }
    /// Fläche für Chips und den Umschalter
    static var flaeche: Color { Color(hex: palette.hell ? 0xE6D9C3 : 0x3A2516) }
    /// Grund der Produktbilder und der Lichtflut
    static var creme: Color { Color(hex: palette.hell ? 0xF6E7C8 : 0xEBD9B4) }
    /// Warmes Lampenlicht der Lichtinsel
    static let licht = Color(hex: 0xEFB249)
    /// Trennlinie zwischen Zeilen
    static var trenner: some View { flaeche.frame(height: 1) }

    // Unterkanten (Variante D, Luka 01.12.2026): Teile wirken dick wie Spielzeug. In Hell ersetzt
    // eine sandbraune Kante den feinen Rand (DESIGN.md 5: nie Rand und Kante zugleich).
    static var karteKante: Color { Color(hex: palette.hell ? 0xCDB892 : 0x2C1B0F) }
    static var flaecheKante: Color { Color(hex: palette.hell ? 0xC4AD86 : 0x22150A) }
    static var fokusKante: Color { Color(hex: palette.hell ? 0x566F2D : 0x7F8F2C) }
    static let akzentKante = Color(hex: 0x8A4E12)
    /// Helle Fase an der Oberkante, wie Licht auf einer Kante
    static var fase: Color { palette.hell ? Color.white.opacity(0.55) : Color(hex: 0xF1E3C6).opacity(0.11) }
    /// Weicher Espresso-Schatten unter großen Flächen (kein farbiger Schatten, DESIGN.md 2)
    static let schatten = Color(hex: 0x0C0602).opacity(0.7)
}

extension View {
    /// Fläche mit Unterkante, Fase oben und optional weichem Schatten (Variante D).
    func dick<S: InsettableShape>(_ form: S, farbe: Color, kante: Color, hoehe: CGFloat,
                                  schatten: Bool = false) -> some View {
        self
            .background(form.fill(farbe))
            .overlay {
                form.strokeBorder(Look.fase, lineWidth: 1.5)
                    .mask(alignment: .top) { Rectangle().frame(height: 6) }
                    .allowsHitTesting(false)
            }
            .background(
                form.fill(kante).offset(y: hoehe)
                    .shadow(color: schatten ? Look.schatten : .clear, radius: schatten ? 16 : 0, y: schatten ? 20 : 0)
            )
    }
}

extension View {
    /// Nicht drückbare Fläche: dünne Kante und weicher Schatten. Dick sind nur Knöpfe, damit man
    /// sieht, was sich drücken lässt (Luka, 01.12.2026). `schatten` ist der Radius, 0 = keiner.
    func leicht<S: InsettableShape>(_ form: S, farbe: Color, kante: Color, schatten: CGFloat = 12) -> some View {
        self
            .background(form.fill(farbe))
            .overlay {
                form.strokeBorder(Look.fase, lineWidth: 1.5)
                    .mask(alignment: .top) { Rectangle().frame(height: 6) }
                    .allowsHitTesting(false)
            }
            .background(
                form.fill(kante).offset(y: 2)
                    .shadow(color: Look.schatten.opacity(Look.palette.hell ? 0.35 : 0.9),
                            radius: schatten, y: schatten * 0.6)
            )
    }
}

/// Antippbares Bild: gibt beim Drücken kurz nach (sinkt 3 pt, wird etwas dunkler), wie ein Knopf.
struct NachgebenStil: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .brightness(configuration.isPressed ? -0.06 : 0)
            .offset(y: configuration.isPressed ? 3 : 0)
            .animation(.easeOut(duration: configuration.isPressed ? 0.05 : 0.14), value: configuration.isPressed)
    }
}

/// Knopffläche, die sich beim Drücken ganz durchdrücken lässt (Luka, 01.12.2026: Variante B):
/// Sie sinkt um die volle Kante, wird etwas dunkler und liegt innen oben im Schatten. Schnell
/// hinunter (50 ms), ruhiger hoch (140 ms), nichts Federndes (DESIGN.md 6).
struct DruckFlaeche: ViewModifier {
    let farbe: Color
    let kante: Color
    let gedrueckt: Bool
    var hoehe: CGFloat = 8

    func body(content: Content) -> some View {
        content
            .background {
                Capsule().fill(farbe)
                    .overlay { Capsule().fill(Color(hex: 0x0C0602).opacity(gedrueckt ? 0.1 : 0)) }
            }
            .overlay {
                ZStack {
                    // Fase im Ruhezustand, innerer Schatten gedrückt
                    Capsule().strokeBorder(Look.fase, lineWidth: 1.5)
                        .mask(alignment: .top) { Rectangle().frame(height: 6) }
                        .opacity(gedrueckt ? 0 : 1)
                    Capsule().stroke(Color(hex: 0x0C0602).opacity(0.35), lineWidth: 3)
                        .blur(radius: 1.5).offset(y: 2)
                        .clipShape(Capsule())
                        .opacity(gedrueckt ? 1 : 0)
                }
                .allowsHitTesting(false)
            }
            .offset(y: gedrueckt ? hoehe : 0)
            .background(Capsule().fill(kante).offset(y: hoehe))
            .padding(.bottom, hoehe)
            .animation(.easeOut(duration: gedrueckt ? 0.05 : 0.14), value: gedrueckt)
    }
}

extension Color {
    init(hex: UInt32) {
        self.init(
            red: Double((hex >> 16) & 0xFF) / 255,
            green: Double((hex >> 8) & 0xFF) / 255,
            blue: Double(hex & 0xFF) / 255
        )
    }
}

/// Hauptknopf eines Bildschirms in Limette, höchstens einer pro Ansicht.
struct FokusKnopf: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.zuhause(.headline, .fett))
            .foregroundStyle(Look.aufFokus)
            .frame(maxWidth: .infinity, minHeight: 50)
            .modifier(DruckFlaeche(farbe: Look.fokus, kante: Look.fokusKante, gedrueckt: configuration.isPressed))
    }
}

struct RandKnopf: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.zuhause(.headline, .fett))
            .foregroundStyle(Look.text)
            .frame(maxWidth: .infinity, minHeight: 50)
            .modifier(DruckFlaeche(farbe: Look.karte, kante: Look.karteKante, gedrueckt: configuration.isPressed))
    }
}

/// Kleiner Knopf beliebiger Breite mit Kante, z. B. „Gespräch starten“ in der Hauptkarte.
struct DruckStil: ButtonStyle {
    var farbe = Look.fokus
    var kante = Look.fokusKante
    var hoehe: CGFloat = 8

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .modifier(DruckFlaeche(farbe: farbe, kante: kante, gedrueckt: configuration.isPressed, hoehe: hoehe))
    }
}

extension View {
    /// Eingeprägte Überschrift: harte dunkle Kante darunter, kein Leuchten (Variante D).
    func gepraegt() -> some View {
        shadow(color: Look.palette.hell ? Look.karteKante : Color(hex: 0x0C0703), radius: 0, y: Look.palette.hell ? 2 : 3)
    }
}

/// Chip für Stichwörter, „Idee“ und „für Mama“.
struct Abzeichen: View {
    let text: String
    var gefuellt = false

    var body: some View {
        Text(text)
            .font(.zuhause(.caption, .halbfett))
            .foregroundStyle(gefuellt ? Look.aufAkzent : Look.text)
            .padding(.horizontal, 10)
            .padding(.vertical, 3)
            .background(gefuellt ? Look.akzent : Look.flaeche, in: Capsule())
            .overlay(Capsule().stroke(gefuellt ? Color.clear : Look.linie, lineWidth: 1))
    }
}

/// Hintergrund mit Lichtinsel: das einzige Leuchten, steht für die Lampe im Raum (DESIGN.md 2).
struct ZuhauseHintergrund: View {
    var body: some View {
        ZStack {
            Look.hintergrund
            GeometryReader { _ in
                RadialGradient(colors: [Look.licht.opacity(Look.palette.hell ? 0.30 : 0.22), .clear],
                               center: .center, startRadius: 0, endRadius: 202)
                    .frame(width: 404, height: 404)
                    // Fest bei 130/100: dorthin zieht sich auch das Licht des Startbildschirms zusammen
                    .position(x: 130, y: 100)
            }
            .allowsHitTesting(false)
        }
    }
}

/// Ändert Zustand ohne Animation, z. B. um eine weggeflogene Karte unsichtbar zurückzusetzen.
func ohneAnimation(_ aenderung: () -> Void) {
    var transaktion = Transaction()
    transaktion.disablesAnimations = true
    withTransaction(transaktion, aenderung)
}

extension View {
    /// Hintergrund und Textfarbe der App.
    func zuhauseHintergrund() -> some View {
        self.foregroundStyle(Look.text)
            .background(ZuhauseHintergrund().ignoresSafeArea())
            .scrollContentBackground(.hidden)
    }

    /// Tastatur beim Scrollen wegziehen. Den Knopf dazu liefert `TastaturZuKnopf` in der Eingabezeile.
    func tastaturSchliessbar() -> some View {
        self.scrollDismissesKeyboard(.interactively)
    }

    /// Listen und Formulare ohne Kachelflächen: Zeilen direkt auf dem Hintergrund, feine Linien
    /// dazwischen (Luka, 05.11.2026: „die Kacheln weglassen“).
    func offeneZeilen() -> some View {
        self.listRowBackground(Color.clear)
            .listRowSeparatorTint(Look.flaeche)
    }
}

/// Schließt die Tastatur; steht links in der Eingabezeile, solange das Feld aktiv ist.
/// Mehrzeilige Felder haben keine Fertig-Taste, und ein Knopf in der Tastatur-Leiste liegt
/// unter iOS 26 genau über dem Senden-Knopf.
struct TastaturZuKnopf: View {
    var fokus: FocusState<Bool>.Binding

    var body: some View {
        if fokus.wrappedValue {
            Button {
                fokus.wrappedValue = false
            } label: {
                Image(systemName: "keyboard.chevron.compact.down").font(.system(size: 22))
            }
            .foregroundStyle(Look.leise)
            .accessibilityLabel("Tastatur schließen")
        }
    }
}

/// Überschrift eines Abschnitts (Fraunces), z. B. „Deine Leute“ auf der Startseite.
struct Abschnittstitel: View {
    let text: String

    var body: some View {
        Text(text).font(.titel(.title3)).foregroundStyle(Look.text)
            .accessibilityAddTraits(.isHeader)
    }
}
