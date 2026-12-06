import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
import XCTest
@testable import GeschenkeCore

final class FakeTransport: Transport {
    var antwort: Result<(Data, Int), Error>
    private(set) var anfragen: [URLRequest] = []

    init(json: String = "{}", status: Int = 200) {
        antwort = .success((json.data(using: .utf8)!, status))
    }

    func senden(_ anfrage: URLRequest) async throws -> (Data, Int) {
        anfragen.append(anfrage)
        return try antwort.get()
    }
}

final class GeschenkeAPITests: XCTestCase {
    private func api(_ transport: FakeTransport) -> GeschenkeAPI {
        GeschenkeAPI(basis: URL(string: "https://server.test")!, zugang: FesterZugang(), transport: transport)
    }

    private func body(_ anfrage: URLRequest) throws -> [String: Any] {
        try JSONSerialization.jsonObject(with: anfrage.httpBody!) as! [String: Any]
    }

    func testSetztBearerUndPfad() async throws {
        let t = FakeTransport(json: #"{"fertig":false,"frage":"Für wen?","platzhalter":"z. B."}"#)
        let antwort = try await api(t).naechsteFrage(laenge: "normal", nachrichten: [])
        XCTAssertEqual(antwort.frage, "Für wen?")
        let anfrage = t.anfragen[0]
        XCTAssertEqual(anfrage.url?.absoluteString, "https://server.test/chat/naechste")
        XCTAssertEqual(anfrage.httpMethod, "POST")
        XCTAssertEqual(anfrage.value(forHTTPHeaderField: "Authorization"), "Bearer geheim")
        XCTAssertEqual(anfrage.value(forHTTPHeaderField: "Content-Type"), "application/json")
    }

    func testChatAnfrageSchicktRolleUndText() async throws {
        let t = FakeTransport(json: #"{"fertig":true}"#)
        _ = try await api(t).naechsteFrage(laenge: "schnell",
                                           nachrichten: [ChatNachricht(rolle: "nutzer", text: "Oma")])
        let b = try body(t.anfragen[0])
        XCTAssertEqual(b["laenge"] as? String, "schnell")
        let n = (b["nachrichten"] as! [[String: Any]])[0]
        XCTAssertEqual(n["rolle"] as? String, "nutzer")
        XCTAssertEqual(n["text"] as? String, "Oma")
        XCTAssertNil(n["id"])
    }

    func testKartenAnfrageKodiertSnakeCase() async throws {
        let t = FakeTransport(json: #"{"karten":[],"wird_duenn":false,"tag_labels":{}}"#)
        _ = try await api(t).karten(profil: testProfil(), gesehen: ["a"], anzahl: 10)
        XCTAssertEqual(t.anfragen[0].url?.path, "/karten")
        let b = try body(t.anfragen[0])
        XCTAssertEqual(b["gesehen"] as? [String], ["a"])
        XCTAssertEqual(b["anzahl"] as? Int, 10)
        XCTAssertEqual((b["profil"] as! [String: Any])["budget_max"] as? Double, 50)
    }

    func testProfilPfade() async throws {
        let profilJSON = #"{"zusammenfassung":"Oma","wuensche":[],"ausschluesse":[],"budget_max":null}"#
        let t = FakeTransport(json: profilJSON)
        _ = try await api(t).profilAusGespraech([])
        _ = try await api(t).profilAendern(testProfil(), anweisung: "hat jetzt einen Hund")
        XCTAssertEqual(t.anfragen.map { $0.url?.path }, ["/profil/aus-gespraech", "/profil/aendern"])
        XCTAssertEqual(try body(t.anfragen[1])["anweisung"] as? String, "hat jetzt einen Hund")
    }

    func testProfilMitRueckfrage() async throws {
        let frage = "Kurz nachgefragt: Darf ich auch Geschenke zum Thema Kerzen vorschlagen?"
        let mit = #"{"zusammenfassung":"","wuensche":[],"ausschluesse":[],"budget_max":null,"rueckfrage":"\#(frage)"}"#
        let mitFrage = try await api(FakeTransport(json: mit)).profilAusGespraech([])
        XCTAssertEqual(mitFrage.rueckfrage, frage)
        let ohne = #"{"zusammenfassung":"","wuensche":[],"ausschluesse":[],"budget_max":null}"#
        let ohneFrage = try await api(FakeTransport(json: ohne)).profilAusGespraech([])
        XCTAssertNil(ohneFrage.rueckfrage)
    }

    func testRueckfrageGehtMitDerAntwortRaus() async throws {
        let t = FakeTransport(json: #"{"zusammenfassung":"","wuensche":[],"ausschluesse":[],"budget_max":null}"#)
        _ = try await api(t).profilAendern(testProfil(), anweisung: "Ja, gern", rueckfrage: "Darf ich?")
        XCTAssertEqual(try body(t.anfragen[0])["rueckfrage"] as? String, "Darf ich?")
    }

    func testOhneRueckfrageKeinFeld() async throws {
        let t = FakeTransport(json: #"{"zusammenfassung":"","wuensche":[],"ausschluesse":[],"budget_max":null}"#)
        _ = try await api(t).profilAendern(testProfil(), anweisung: "hat jetzt einen Hund")
        let b = try body(t.anfragen[0])
        XCTAssertNil(b["rueckfrage"])
        XCTAssertNil((b["profil"] as! [String: Any])["rueckfrage"])
    }

    func testTransportFehlerWirdNichtErreichbar() async {
        let t = FakeTransport()
        t.antwort = .failure(URLError(.timedOut))
        await XCTAssertThrowsFehler(.nichtErreichbar) { _ = try await self.api(t).naechsteFrage(laenge: "normal", nachrichten: []) }
    }

    func testStatus503WirdKiUeberlastet() async {
        let t = FakeTransport(json: #"{"fehler":"ki_ueberlastet"}"#, status: 503)
        await XCTAssertThrowsFehler(.kiUeberlastet) { _ = try await self.api(t).profilAusGespraech([]) }
    }

    func testOhneEinwilligungGehtNichtsRaus() async {
        let t = FakeTransport()
        let api = GeschenkeAPI(basis: URL(string: "https://server.test")!, zugang: FesterZugang(), transport: t,
                               darfSenden: { false })
        await XCTAssertThrowsFehler(.keineEinwilligung) { _ = try await api.naechsteFrage(laenge: "normal", nachrichten: []) }
        await XCTAssertThrowsFehler(.keineEinwilligung) { _ = try await api.karten(profil: testProfil(), gesehen: [], anzahl: 5) }
        XCTAssertTrue(t.anfragen.isEmpty)
    }

    func testStatus500WirdServerFehler() async {
        let t = FakeTransport(status: 500)
        await XCTAssertThrowsFehler(.server(500)) { _ = try await self.api(t).profilAusGespraech([]) }
    }

    func testUnlesbaresJSONWirdUnlesbar() async {
        let t = FakeTransport(json: "kein json")
        await XCTAssertThrowsFehler(.unlesbar) { _ = try await self.api(t).naechsteFrage(laenge: "normal", nachrichten: []) }
    }

    func testTimeoutIst90Sekunden() async throws {
        let t = FakeTransport(json: #"{"fertig":true}"#)
        _ = try await api(t).naechsteFrage(laenge: "normal", nachrichten: [])
        XCTAssertEqual(t.anfragen[0].timeoutInterval, 90)
    }
}

func XCTAssertThrowsFehler(_ erwartet: APIFehler, _ block: () async throws -> Void,
                           file: StaticString = #filePath, line: UInt = #line) async {
    do {
        try await block()
        XCTFail("kein Fehler geworfen", file: file, line: line)
    } catch let fehler as APIFehler {
        XCTAssertEqual(fehler, erwartet, file: file, line: line)
    } catch {
        XCTFail("falscher Fehler: \(error)", file: file, line: line)
    }
}
