import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
import XCTest
@testable import GeschenkeCore

struct FesterZugang: Zugang {
    let token: String
    init(_ token: String = "geheim") { self.token = token }
    func sitzung() async throws -> String { token }
    func verwerfen(_ sitzung: String) async {}
}

/// Spielt den Server: Jede Anmeldung liefert eine neue Sitzung s1, s2 …; `gueltig` entscheidet über die KI-Route.
private final class FakeServer: Transport, @unchecked Sendable {
    private let schloss = NSLock()
    private(set) var pfade: [String] = []
    var status: [String: Int] = [:]
    var ausweisGilt = true
    var ungueltigeSitzungen: Set<String> = []
    private var nummer = 0

    func senden(_ anfrage: URLRequest) async throws -> (Data, Int) {
        try await Task.sleep(nanoseconds: 5_000_000)
        return antwort(anfrage)
    }

    private func antwort(_ anfrage: URLRequest) -> (Data, Int) {
        schloss.lock()
        defer { schloss.unlock() }
        let pfad = anfrage.url!.path
        pfade.append(pfad)
        if let fest = status[pfad] { return (Data(), fest) }
        switch pfad {
        case "/anmeldung/aufgabe":
            return (Data(#"{"aufgabe":"frage"}"#.utf8), 200)
        case "/anmeldung/ausweis":
            nummer += 1
            return (Data(#"{"ausweis":"a\#(nummer)","sitzung":"s\#(nummer)"}"#.utf8), 200)
        case "/anmeldung/sitzung":
            guard ausweisGilt else { return (Data(), 401) }
            nummer += 1
            return (Data(#"{"sitzung":"s\#(nummer)"}"#.utf8), 200)
        default:
            let token = anfrage.value(forHTTPHeaderField: "Authorization")!.replacingOccurrences(of: "Bearer ", with: "")
            return ungueltigeSitzungen.contains(token) || ungueltigeSitzungen.contains("alle")
                ? (Data(), 401) : (Data(#"{"fertig":false,"frage":"?","platzhalter":""}"#.utf8), 200)
        }
    }

    func anzahl(_ pfad: String) -> Int { pfade.filter { $0 == pfad }.count }
}

private final class FakeEchtheit: Echtheit, @unchecked Sendable {
    var verfuegbar = true
    var schluessel = 0
    var bestaetigt: [String] = []
    var fehlerBeimBestaetigen: [EchtheitFehler] = []
    var fehlerBeimSignieren: [EchtheitFehler] = []
    func neuerSchluessel() async throws -> String { schluessel += 1; return "k\(schluessel)" }
    func bestaetige(_ schluesselID: String, aufgabe: String) async throws -> Data {
        bestaetigt.append(schluesselID)
        if !fehlerBeimBestaetigen.isEmpty { throw fehlerBeimBestaetigen.removeFirst() }
        return Data("b".utf8)
    }
    func signiere(_ schluesselID: String, aufgabe: String) async throws -> Data {
        if !fehlerBeimSignieren.isEmpty { throw fehlerBeimSignieren.removeFirst() }
        return Data("s".utf8)
    }
}

private final class FakeSpeicher: AusweisSpeicher, @unchecked Sendable {
    var stand: AusweisStand?
    func laden() -> AusweisStand? { stand }
    func sichern(_ stand: AusweisStand) { self.stand = stand }
    func loeschen() { stand = nil }
}

private final class FakeUhr: @unchecked Sendable {
    var jetzt = Date(timeIntervalSince1970: 1_000_000)
}

final class ZugangTests: XCTestCase {
    private let uhr = FakeUhr()
    private let server = FakeServer()
    private let echtheit = FakeEchtheit()
    private let speicher = FakeSpeicher()
    private lazy var zugang = AppZugang(basis: URL(string: "https://server.test")!, transport: server,
                                        echtheit: echtheit, speicher: speicher, uhr: { [uhr] in uhr.jetzt })

    private func api(darf: @escaping @Sendable () -> Bool = { true }) -> GeschenkeAPI {
        GeschenkeAPI(basis: URL(string: "https://server.test")!, zugang: zugang, transport: server, darfSenden: darf)
    }

    private func erwarte<T>(_ fehler: APIFehler, _ tu: () async throws -> T) async {
        do { _ = try await tu(); XCTFail("Fehler erwartet") } catch { XCTAssertEqual(error as? APIFehler, fehler) }
    }

    func testErsteAnmeldungSpeichertAusweis() async throws {
        let sitzung = try await zugang.sitzung()
        XCTAssertEqual(sitzung, "s1")
        XCTAssertEqual(speicher.stand, AusweisStand(schluesselID: "k1", ausweis: "a1"))
    }

    func testGleichzeitigeAnfragenMeldenNurEinmalAn() async throws {
        let z = zugang
        let alle = try await withThrowingTaskGroup(of: String.self) { gruppe in
            for _ in 0..<10 { gruppe.addTask { try await z.sitzung() } }
            return try await gruppe.reduce(into: Set<String>()) { $0.insert($1) }
        }
        XCTAssertEqual(alle, ["s1"])
        XCTAssertEqual(server.anzahl("/anmeldung/ausweis"), 1)
    }

    func testErneuernNutztAusweisOhneApple() async throws {
        speicher.stand = AusweisStand(schluesselID: "k9", ausweis: "a9")
        _ = try await zugang.sitzung()
        XCTAssertEqual(server.anzahl("/anmeldung/sitzung"), 1)
        XCTAssertEqual(echtheit.schluessel, 0)
    }

    func testOhneZustimmungKeineAnmeldung() async {
        await erwarte(.keineEinwilligung) { try await self.api(darf: { false }).naechsteFrage(laenge: "kurz", nachrichten: []) }
        XCTAssertEqual(server.pfade, [])
        XCTAssertEqual(echtheit.schluessel, 0)
    }

    func test401WirdGenauEinmalWiederholt() async throws {
        server.ungueltigeSitzungen = ["s1"]
        _ = try await api().naechsteFrage(laenge: "kurz", nachrichten: [])
        XCTAssertEqual(server.anzahl("/chat/naechste"), 2)

        server.ungueltigeSitzungen = ["alle"]
        await erwarte(.server(401)) { try await self.api().naechsteFrage(laenge: "kurz", nachrichten: []) }
        XCTAssertEqual(server.anzahl("/chat/naechste"), 4)
    }

    func testUngueltigerAusweisFuehrtZuGenauEinerNeuanmeldung() async throws {
        speicher.stand = AusweisStand(schluesselID: "k9", ausweis: "alt")
        server.ausweisGilt = false
        _ = try await zugang.sitzung()
        XCTAssertEqual(speicher.stand?.schluesselID, "k1")
        XCTAssertEqual(server.anzahl("/anmeldung/ausweis"), 1)
    }

    func testVerlorenerSchluesselFuehrtZuNeuanmeldung() async throws {
        speicher.stand = AusweisStand(schluesselID: "k9", ausweis: "a9")
        echtheit.fehlerBeimSignieren = [.ungueltig]
        _ = try await zugang.sitzung()
        XCTAssertEqual(speicher.stand?.schluesselID, "k1")
    }

    func testAppleNichtErreichbarBehaeltSchluessel() async throws {
        echtheit.fehlerBeimBestaetigen = [.spaeter]
        await erwarte(.anmeldungGescheitert) { try await self.zugang.sitzung() }
        XCTAssertEqual(speicher.stand, AusweisStand(schluesselID: "k1", ausweis: nil))
        _ = try await zugang.sitzung()
        XCTAssertEqual(echtheit.bestaetigt, ["k1", "k1"])
    }

    func testAndererAppleFehlerVersuchtEsGenauEinmalNeu() async {
        echtheit.fehlerBeimBestaetigen = [.ungueltig, .ungueltig]
        await erwarte(.anmeldungGescheitert) { try await self.zugang.sitzung() }
        XCTAssertEqual(echtheit.bestaetigt, ["k1", "k2"])
        XCTAssertNil(speicher.stand)
    }

    func testAbgelehnteBestaetigungLoescht() async {
        server.status["/anmeldung/ausweis"] = 401
        await erwarte(.server(401)) { try await self.zugang.sitzung() }
        XCTAssertNil(speicher.stand)
        XCTAssertEqual(server.anzahl("/anmeldung/ausweis"), 1)
    }

    func testServerFehlerBeimErneuernBehaeltAusweis() async {
        speicher.stand = AusweisStand(schluesselID: "k9", ausweis: "a9")
        server.status["/anmeldung/aufgabe"] = 503
        await erwarte(.anmeldungGescheitert) { try await self.zugang.sitzung() }
        server.status["/anmeldung/aufgabe"] = 429
        await erwarte(.server(429)) { try await self.zugang.sitzung() }
        XCTAssertEqual(speicher.stand?.ausweis, "a9")
    }

    func testGeraetOhneAppAttest() async {
        echtheit.verfuegbar = false
        await erwarte(.geraetNichtUnterstuetzt) { try await self.zugang.sitzung() }
        XCTAssertEqual(server.pfade, [])
    }

    func testVergissRaeumtAllesAuchWaehrendEinerAnmeldung() async {
        let z = zugang
        let laeuft = Task { try await z.sitzung() }
        try? await Task.sleep(nanoseconds: 2_000_000)
        await z.vergiss()
        _ = try? await laeuft.value
        XCTAssertNil(speicher.stand)
    }

    func testNachAbgelehnterBestaetigungZehnMinutenRuhe() async throws {
        server.status["/anmeldung/ausweis"] = 401
        await erwarte(.server(401)) { try await self.zugang.sitzung() }
        await erwarte(.anmeldungGescheitert) { try await self.zugang.sitzung() }
        XCTAssertEqual(echtheit.schluessel, 1)
        XCTAssertEqual(server.anzahl("/anmeldung/ausweis"), 1)

        server.status["/anmeldung/ausweis"] = nil
        uhr.jetzt += 601
        _ = try await zugang.sitzung()
        XCTAssertEqual(echtheit.schluessel, 2)
    }

    func testZweimalUngueltigSperrtNeueSchluessel() async {
        echtheit.fehlerBeimBestaetigen = [.ungueltig, .ungueltig]
        await erwarte(.anmeldungGescheitert) { try await self.zugang.sitzung() }
        await erwarte(.anmeldungGescheitert) { try await self.zugang.sitzung() }
        XCTAssertEqual(echtheit.schluessel, 2)
    }

    func testAppleNichtErreichbarSperrtNicht() async throws {
        echtheit.fehlerBeimBestaetigen = [.spaeter]
        await erwarte(.anmeldungGescheitert) { try await self.zugang.sitzung() }
        _ = try await zugang.sitzung()
    }

    func testVergissHebtRuheAuf() async throws {
        server.status["/anmeldung/ausweis"] = 401
        await erwarte(.server(401)) { try await self.zugang.sitzung() }
        server.status["/anmeldung/ausweis"] = nil
        await zugang.vergiss()
        _ = try await zugang.sitzung()
    }

    func testAppleKenntAppAttestNicht() async {
        echtheit.fehlerBeimBestaetigen = [.nichtUnterstuetzt]
        await erwarte(.geraetNichtUnterstuetzt) { try await self.zugang.sitzung() }
        speicher.stand = AusweisStand(schluesselID: "k9", ausweis: "a9")
        uhr.jetzt += 601
        echtheit.fehlerBeimSignieren = [.nichtUnterstuetzt]
        await erwarte(.geraetNichtUnterstuetzt) { try await self.zugang.sitzung() }
    }
}
