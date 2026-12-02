import Foundation
import XCTest
@testable import GeschenkeCore

final class ModelleTests: XCTestCase {
    func testGleicherInhaltIgnoriertLabels() {
        let alt = Profil(zusammenfassung: "Oma", wuensche: [Wunsch(tag: "garten", label: "g", gewicht: 1.2)],
                         ausschluesse: [Ausschluss(schluessel: "farbe:schwarz", label: "s")], budgetMax: 50)
        var neu = alt
        neu.wuensche[0].label = "🌱 Garten"
        neu.ausschluesse[0].label = "Schwarz"
        XCTAssertTrue(neu.gleicherInhalt(wie: alt))
        neu.wuensche[0].gewicht = 1.5
        XCTAssertFalse(neu.gleicherInhalt(wie: alt))
        neu = alt
        neu.budgetMax = 80
        XCTAssertFalse(neu.gleicherInhalt(wie: alt))
    }

    func testKarteDekodiertSnakeCase() throws {
        let json = """
        {"id":"idee:x","art":"idee","titel":"Kniekissen","preis":null,"preis_von":15,"preis_bis":25,
         "bild_url":null,"emoji":"🧤","shop":"Amazon","link":"https://a","tags":["garten"]}
        """.data(using: .utf8)!
        let karte = try JSONDecoder().decode(Karte.self, from: json)
        XCTAssertEqual(karte.preisVon, 15)
        XCTAssertEqual(karte.preisBis, 25)
        XCTAssertNil(karte.bildURL)
        XCTAssertTrue(karte.istIdee)
    }

    func testKartenAntwortDekodiertTagLabels() throws {
        let json = """
        {"karten":[],"wird_duenn":true,"tag_labels":{"garten":"🌱 Garten"}}
        """.data(using: .utf8)!
        let antwort = try JSONDecoder().decode(KartenAntwort.self, from: json)
        XCTAssertTrue(antwort.wirdDuenn)
        XCTAssertEqual(antwort.tagLabels["garten"], "🌱 Garten")
    }

    func testProfilKodiertBudgetMax() throws {
        let daten = try JSONEncoder().encode(testProfil())
        let objekt = try JSONSerialization.jsonObject(with: daten) as! [String: Any]
        XCTAssertEqual(objekt["budget_max"] as? Double, 50)
        XCTAssertNil(objekt["budgetMax"])
    }

    func testPreisText() {
        XCTAssertEqual(testKarte().preisText, "34,90 €")
        let idee = Karte(id: "i", art: "idee", titel: "x", preis: nil, preisVon: 20, preisBis: 30,
                         bildURL: nil, emoji: "🎁", shop: "Amazon", link: "https://a", tags: [])
        XCTAssertEqual(idee.preisText, "ca. 20–30 €")
        let gleich = Karte(id: "g", art: "idee", titel: "x", preis: nil, preisVon: 320, preisBis: 320,
                           bildURL: nil, emoji: "🎁", shop: "Amazon", link: "https://a", tags: [])
        XCTAssertEqual(gleich.preisText, "ca. 320 €")
    }

    func testVersandHinweisNurBeiFestemPreis() {
        XCTAssertEqual(testKarte().versandHinweis, "zzgl. Versand")
        let idee = Karte(id: "i", art: "idee", titel: "x", preis: nil, preisVon: 20, preisBis: 30,
                         bildURL: nil, emoji: "🎁", shop: "Amazon", link: "https://a", tags: [])
        XCTAssertEqual(idee.versandHinweis, "")
    }

    func testPreisHinweisNenntMwStUndVersand() {
        XCTAssertEqual(testKarte().preisHinweis, "inkl. MwSt., zzgl. Versand")
        let idee = Karte(id: "i", art: "idee", titel: "x", preis: nil, preisVon: 20, preisBis: 30,
                         bildURL: nil, emoji: "🎁", shop: "Amazon", link: "https://a", tags: [])
        XCTAssertEqual(idee.preisHinweis, "")
    }

    private func ids(_ anzahl: Int, _ praefix: String = "k") -> [String] {
        (0..<anzahl).map { "\(praefix)\($0)" }
    }

    func testGesehenBleibtUnterDerGrenzeUnveraendert() {
        let listen = [ids(10, "a"), ids(5, "b")]
        XCTAssertEqual(GesehenGrenze.gekuerzt(listen), listen)
    }

    func testGesehenBehaeltDieNeuesten() {
        let gekuerzt = GesehenGrenze.gekuerzt([ids(5_000)])
        XCTAssertEqual(gekuerzt[0].count, GesehenGrenze.maximum)
        XCTAssertEqual(gekuerzt[0].first, "k2000")
        XCTAssertEqual(gekuerzt[0].last, "k4999")
    }

    func testGesehenTeiltGleichmaessigUndGibtUngenutztesWeiter() {
        let gekuerzt = GesehenGrenze.gekuerzt([ids(4_000, "a"), ids(100, "b"), ids(4_000, "c")])
        XCTAssertEqual(gekuerzt.map(\.count), [1_450, 100, 1_450])
        XCTAssertEqual(gekuerzt[0].last, "a3999")
        XCTAssertEqual(gekuerzt[1], ids(100, "b"))
    }

    func testGesehenNieMehrAlsDieGrenzeInsgesamt() {
        let gekuerzt = GesehenGrenze.gekuerzt((0..<7).map { ids(1_000, "p\($0)-") })
        XCTAssertEqual(gekuerzt.map(\.count).reduce(0, +), GesehenGrenze.maximum)
        XCTAssertLessThanOrEqual(gekuerzt.map(\.count).max()! - gekuerzt.map(\.count).min()!, 1)
        XCTAssertEqual(GesehenGrenze.gekuerzt([]), [])
    }
}
