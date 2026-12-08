import Foundation

enum VBIAPIError: Error, LocalizedError {
    case invalidURL
    case invalidResponse
    case httpError(Int, String)
    case emptyAnswer
    case unreachable(String)

    var errorDescription: String? {
        switch self {
        case .invalidURL: return "Invalid backend URL"
        case .invalidResponse: return "Invalid server response"
        case .httpError(let code, let body): return "Backend error \(code): \(body.prefix(200))"
        case .emptyAnswer: return "Empty response from VBI"
        case .unreachable(let msg): return "VBI backend unreachable: \(msg)"
        }
    }
}

struct QuickAccessOptionsPayload: Encodable {
    let useMemory: Bool
    let useRAG: Bool
    let allowTools: Bool
    let saveToNotes: Bool
    let saveToFile: Bool
}

struct QuickAccessRequestPayload: Encodable {
    let prompt: String
    let mode: String
    let conversationID: String?
    let options: QuickAccessOptionsPayload
}

struct QuickAccessResponse: Decodable {
    let requestId: String
    let status: String
    let title: String
    let answer: String
    let mode: String
    let model: String?
    let startedAt: String
    let finishedAt: String
    let elapsedMs: Int
    let citations: [Citation]?
    let error: String?

    struct Citation: Decodable {
        let filename: String?
        let pageNumber: Int?
        let score: Double?

        enum CodingKeys: String, CodingKey {
            case filename, pageNumber, score
        }

        init(from decoder: Decoder) throws {
            let c = try decoder.container(keyedBy: CodingKeys.self)
            filename = try? c.decode(String.self, forKey: .filename)
            if let i = try? c.decode(Int.self, forKey: .pageNumber) {
                pageNumber = i
            } else if let s = try? c.decode(String.self, forKey: .pageNumber) {
                pageNumber = Int(s)
            } else {
                pageNumber = nil
            }
            score = try? c.decode(Double.self, forKey: .score)
        }
    }
}

struct PowerPointStatus: Decodable {
    let powerpointInstalled: Bool
    let powerpointAppPath: String?
    let pptMcpInstalled: Bool
    let ready: Bool
    let storeUrl: String?
    let setupScript: String?

    enum CodingKeys: String, CodingKey {
        case powerpointInstalled = "powerpoint_installed"
        case powerpointAppPath = "powerpoint_app_path"
        case pptMcpInstalled = "ppt_mcp_installed"
        case ready, storeUrl = "store_url", setupScript = "setup_script"
    }
}

final class VBIAPIClient: @unchecked Sendable {
    private let baseURL: URL
    private let session: URLSession

    init(baseURL: URL) {
        self.baseURL = baseURL
        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 600
        config.timeoutIntervalForResource = 900
        self.session = URLSession(configuration: config)
    }

    static var configuredBaseURL: URL {
        let raw = UserDefaults.standard.string(forKey: "vbi.backendURL") ?? "http://127.0.0.1:8001"
        return URL(string: raw.trimmingCharacters(in: CharacterSet(charactersIn: "/")))
            ?? URL(string: "http://127.0.0.1:8001")!
    }

    func ping() async -> Bool {
        guard let url = URL(string: baseURL.absoluteString + "/api/ping") else { return false }
        var req = URLRequest(url: url)
        req.timeoutInterval = 5
        do {
            let (data, resp) = try await session.data(for: req)
            guard let http = resp as? HTTPURLResponse, http.statusCode == 200 else { return false }
            return (try? JSONSerialization.jsonObject(with: data) as? [String: String])?["status"] == "ok"
        } catch { return false }
    }

    /// GET /api/system/powerpoint — PowerPoint.app + ppt-mcp bridge readiness.
    func powerpointStatus() async -> PowerPointStatus? {
        guard let url = URL(string: baseURL.absoluteString + "/api/system/powerpoint") else { return nil }
        var req = URLRequest(url: url)
        req.timeoutInterval = 5
        do {
            let (data, resp) = try await session.data(for: req)
            guard let http = resp as? HTTPURLResponse, (200...299).contains(http.statusCode) else { return nil }
            return try JSONDecoder().decode(PowerPointStatus.self, from: data)
        } catch { return nil }
    }

    func submit(prompt: String, mode: String) async throws -> QuickAccessResponse {
        let endpoint = baseURL.appending(path: "api/v1/quick-access/run")
        var request = URLRequest(url: endpoint)
        request.httpMethod = "POST"
        request.setValue("application/json", forHTTPHeaderField: "Content-Type")
        request.setValue("application/json", forHTTPHeaderField: "Accept")

        let payload = QuickAccessRequestPayload(
            prompt: prompt,
            mode: mode,
            conversationID: nil,
            options: QuickAccessOptionsPayload(
                useMemory: true,
                useRAG: true,
                allowTools: mode == "agent",
                saveToNotes: true,
                saveToFile: true
            )
        )
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        request.httpBody = try encoder.encode(payload)

        let (data, response): (Data, URLResponse)
        do {
            (data, response) = try await session.data(for: request)
        } catch {
            throw VBIAPIError.unreachable(error.localizedDescription)
        }
        guard let http = response as? HTTPURLResponse else { throw VBIAPIError.invalidResponse }
        guard (200...299).contains(http.statusCode) else {
            throw VBIAPIError.httpError(http.statusCode, String(data: data, encoding: .utf8) ?? "")
        }
        let decoder = JSONDecoder()
        decoder.keyDecodingStrategy = .convertFromSnakeCase
        let result = try decoder.decode(QuickAccessResponse.self, from: data)
        guard !result.answer.isEmpty else { throw VBIAPIError.emptyAnswer }
        return result
    }
}
