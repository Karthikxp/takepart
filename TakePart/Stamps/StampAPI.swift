import SwiftUI
import UIKit

/// A stamp minted by the test stamp server (`server/app.py`).
struct Stamp: Codable, Identifiable, Hashable {
    let id: String
    let title: String
    let subtitle: String
    let caption: String
    let handle: String
    let venue: String
    let city: String
    let serial: Int
    let code: String
    let createdAt: String
    let frame: String

    enum CodingKeys: String, CodingKey {
        case id, title, subtitle, caption, handle, venue, city, serial, code, frame
        case createdAt = "created_at"
    }

    var createdDate: Date {
        (try? Date(createdAt, strategy: .iso8601.year().month().day().time(includingFractionalSeconds: true).timeZone(separator: .colon)))
            ?? (try? Date(createdAt, strategy: .iso8601)) ?? .now
    }
}

/// The six re-frame options. Mirrors `frames.py`; the aspect ratios size the card before the image loads.
enum StampFrame: String, CaseIterable, Identifiable {
    case collector, panels, postage, film, polaroid, ticket
    var id: Self { self }

    var label: String { rawValue.capitalized }

    var blurb: String {
        switch self {
        case .collector: "The TakePart sheet"
        case .panels: "Editorial poster"
        case .postage: "Perforated + postmark"
        case .film: "3 shots, 1 strip"
        case .polaroid: "Taped instant print"
        case .ticket: "Admit-one stub"
        }
    }

    var symbol: String {
        switch self {
        case .collector: "eye"
        case .panels: "square.grid.2x2"
        case .postage: "paperplane"
        case .film: "camera"
        case .polaroid: "heart"
        case .ticket: "ticket"
        }
    }

    /// width / height of the rendered stamp.
    var aspect: CGFloat { self == .collector ? 0.46 : 1.0246 }
}

enum StampPalette: String, CaseIterable, Identifiable {
    case none, noir, sunset, matcha, cyanotype
    var id: Self { self }
    var label: String { self == .none ? "Original" : rawValue.capitalized }
}

struct StampAPIError: LocalizedError {
    let message: String
    var errorDescription: String? { message }
}

/// Talks to the test stamp server. No auth: it's a local testing backend.
enum StampAPI {
    /// The simulator reaches the Mac at localhost; a phone needs the Mac's LAN IP (set in the Trails tab).
    static let defaultServer = "http://localhost:8000"
    static let serverKey = "stampServerURL"
    static var serverURL: String {
        let v = UserDefaults.standard.string(forKey: serverKey) ?? ""
        return v.isEmpty ? defaultServer : v
    }

    private static var base: URL {
        URL(string: serverURL.trimmingCharacters(in: .whitespaces)) ?? URL(string: defaultServer)!
    }

    static func imageURL(for stamp: Stamp, frame: StampFrame, palette: StampPalette) -> URL {
        var c = URLComponents(url: base.appending(path: "stamps/\(stamp.id)/image"), resolvingAgainstBaseURL: false)!
        c.queryItems = [URLQueryItem(name: "frame", value: frame.rawValue),
                        URLQueryItem(name: "palette", value: palette.rawValue)]
        return c.url!
    }

    static func mint(photo: Data, title: String, subtitle: String, caption: String, handle: String) async throws -> Stamp {
        let boundary = "TakePart-\(UUID().uuidString)"
        var body = Data()
        func field(_ name: String, _ value: String) {
            body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(name)\"\r\n\r\n\(value)\r\n".data(using: .utf8)!)
        }
        field("title", title)
        field("subtitle", subtitle)
        field("caption", caption)
        field("handle", handle)
        body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"photo.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n".data(using: .utf8)!)
        body.append(photo)
        body.append("\r\n--\(boundary)--\r\n".data(using: .utf8)!)

        var req = URLRequest(url: base.appending(path: "stamps"))
        req.httpMethod = "POST"
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        req.timeoutInterval = 60

        let data: Data, response: URLResponse
        do {
            (data, response) = try await URLSession.shared.upload(for: req, from: body)
        } catch {
            throw StampAPIError(message: "Can't reach the stamp server at \(serverURL). Is it running?")
        }
        guard let http = response as? HTTPURLResponse, http.statusCode == 200 else {
            let detail = (try? JSONDecoder().decode([String: String].self, from: data))?["detail"]
            throw StampAPIError(message: detail ?? "The server couldn't mint that stamp.")
        }
        return try JSONDecoder().decode(Stamp.self, from: data)
    }

    static func image(for stamp: Stamp, frame: StampFrame, palette: StampPalette) async throws -> UIImage {
        let (data, response) = try await URLSession.shared.data(from: imageURL(for: stamp, frame: frame, palette: palette))
        guard (response as? HTTPURLResponse)?.statusCode == 200, let img = UIImage(data: data) else {
            throw StampAPIError(message: "Couldn't render this frame.")
        }
        return img
    }
}

/// The stamps minted on this device, newest first. Kept in UserDefaults; the server holds the images.
@Observable
final class StampStore {
    private(set) var stamps: [Stamp] = []
    private let key = "mintedStamps"

    init() {
        if let data = UserDefaults.standard.data(forKey: key),
           let saved = try? JSONDecoder().decode([Stamp].self, from: data) {
            stamps = saved
        }
    }

    func add(_ stamp: Stamp) {
        stamps.insert(stamp, at: 0)
        save()
    }

    func remove(_ stamp: Stamp) {
        stamps.removeAll { $0.id == stamp.id }
        save()
    }

    private func save() {
        UserDefaults.standard.set(try? JSONEncoder().encode(stamps), forKey: key)
    }
}
