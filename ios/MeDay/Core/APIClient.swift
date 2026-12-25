import Foundation

enum APIFailure: LocalizedError {
    case notConfigured
    case invalidURL
    case unauthorized(String)
    case serverError(code: String, message: String, status: Int)
    case network(String)
    case decoding(String)

    var errorDescription: String? {
        switch self {
        case .notConfigured: return "尚未配置后端服务地址与 Token"
        case .invalidURL: return "服务地址格式不正确，请使用 https://..."
        case .unauthorized(let msg): return msg.isEmpty ? "Token 无效或已失效，请在设置中更新" : msg
        case .serverError(_, let msg, _): return msg
        case .network(let msg): return "网络连接失败：\(msg)"
        case .decoding(let msg): return "数据解析失败：\(msg)"
        }
    }

    var isUnauthorized: Bool {
        if case .unauthorized = self { return true }
        return false
    }
}

actor APIClient {
    private let session: URLSession
    private let decoder: JSONDecoder

    init() {
        let config = URLSessionConfiguration.default
        config.timeoutIntervalForRequest = 20
        config.timeoutIntervalForResource = 45
        config.urlCache = nil
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        self.session = URLSession(configuration: config)
        self.decoder = JSONDecoder()
    }

    func checkHealth(baseURL: String) async throws -> (HealthDTO, Int) {
        let start = Date()
        let dto: HealthDTO = try await request(
            baseURL: baseURL,
            token: "",
            path: "/health",
            method: "GET",
            requiresAuth: false
        )
        let ms = max(1, Int((Date().timeIntervalSince(start) * 1000).rounded()))
        return (dto, ms)
    }

    func fetchDashboard(
        baseURL: String,
        token: String,
        date: String,
        scope: String,
        periodStart: String? = nil,
        month: String? = nil,
        weightDays: Int = 30
    ) async throws -> DashboardDTO {
        var items: [URLQueryItem] = [
            URLQueryItem(name: "date", value: date),
            URLQueryItem(name: "scope", value: scope),
            URLQueryItem(name: "weight_days", value: String(weightDays)),
        ]
        if let periodStart { items.append(URLQueryItem(name: "period_start", value: periodStart)) }
        if let month { items.append(URLQueryItem(name: "month", value: month)) }
        return try await request(baseURL: baseURL, token: token, path: "/api/v1/dashboard", query: items)
    }

    func fetchWorkouts(baseURL: String, token: String, limit: Int = 30) async throws -> WorkoutsResponseDTO {
        try await request(
            baseURL: baseURL,
            token: token,
            path: "/api/v1/workouts",
            query: [URLQueryItem(name: "limit", value: String(limit))]
        )
    }

    func fetchWorkoutDetail(baseURL: String, token: String, id: Int, force: Bool = false) async throws -> WorkoutDetailResponseDTO {
        try await request(
            baseURL: baseURL,
            token: token,
            path: "/api/v1/workouts/\(id)/detail",
            query: [URLQueryItem(name: "force", value: force ? "true" : "false")]
        )
    }

    func fetchProfile(baseURL: String, token: String) async throws -> ProfileDTO {
        try await request(baseURL: baseURL, token: token, path: "/api/v1/profile")
    }

    func triggerGarminSync(baseURL: String, token: String) async throws -> GarminSyncResultDTO {
        try await request(baseURL: baseURL, token: token, path: "/api/v1/garmin/sync", method: "POST")
    }

    private func request<T: Decodable>(
        baseURL: String,
        token: String,
        path: String,
        query: [URLQueryItem] = [],
        method: String = "GET",
        requiresAuth: Bool = true
    ) async throws -> T {
        let trimmed = baseURL.trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        guard !trimmed.isEmpty else { throw APIFailure.notConfigured }
        guard var components = URLComponents(string: trimmed + path) else { throw APIFailure.invalidURL }
        if !query.isEmpty { components.queryItems = query }
        guard let url = components.url else { throw APIFailure.invalidURL }

        var req = URLRequest(url: url)
        req.httpMethod = method
        req.setValue("application/json", forHTTPHeaderField: "Accept")
        if requiresAuth {
            guard !token.isEmpty else { throw APIFailure.notConfigured }
            req.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
        }

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.data(for: req)
        } catch {
            throw APIFailure.network(error.localizedDescription)
        }

        guard let http = response as? HTTPURLResponse else {
            throw APIFailure.network("无效的服务器响应")
        }

        let env: APIEnvelope<T>
        do {
            env = try decoder.decode(APIEnvelope<T>.self, from: data)
        } catch {
            if http.statusCode == 401 {
                throw APIFailure.unauthorized("")
            }
            throw APIFailure.decoding(error.localizedDescription)
        }

        if http.statusCode == 401 || env.code == "UNAUTHORIZED" {
            throw APIFailure.unauthorized(env.error ?? "")
        }

        guard (200..<300).contains(http.statusCode), env.ok, let payload = env.data else {
            throw APIFailure.serverError(
                code: env.code ?? "HTTP_\(http.statusCode)",
                message: env.error ?? "请求失败（HTTP \(http.statusCode)）",
                status: http.statusCode
            )
        }
        return payload
    }
}
