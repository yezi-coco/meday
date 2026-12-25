import Foundation
import SwiftUI

@MainActor
final class SyncStore: ObservableObject {
    @Published var dashboard: DashboardDTO?
    @Published var workoutsResponse: WorkoutsResponseDTO?
    @Published var profile: ProfileDTO?
    @Published var workoutDetails: [Int: WorkoutDetailResponseDTO] = [:]

    @Published var isConnected: Bool = false
    @Published var latencyMs: Int?
    @Published var isUnauthorized: Bool = false
    @Published var isSyncingGarmin: Bool = false
    @Published var isRefreshing: Bool = false
    @Published var lastError: String?
    @Published var cacheSizeLabel: String = "0 KB"

    @Published var viewedDate: Date = Calendar.current.startOfDay(for: Date())
    @Published var periodScope: String = "week" // "week" | "month"
    @Published var calendarMonth: Date = Calendar.current.startOfDay(for: Date())
    @Published var weightDays: Int = 30

    private let client = APIClient()
    private var lastLoadedDayKey: String = AppFormatters.isoDate.string(from: Date())

    var isConfigured: Bool { AuthStore.isConfigured }

    func bootstrap() async {
        // 1) Instant SWR load from disk snapshots
        dashboard = SnapshotCache.load(DashboardDTO.self, key: "dashboard")
        workoutsResponse = SnapshotCache.load(WorkoutsResponseDTO.self, key: "workouts")
        profile = SnapshotCache.load(ProfileDTO.self, key: "profile")
        cacheSizeLabel = SnapshotCache.sizeLabel()

        guard isConfigured else { return }
        await refreshAll()
    }

    func handleForegroundOrMidnightCheck() async {
        let nowKey = AppFormatters.isoDate.string(from: Date())
        if nowKey != lastLoadedDayKey {
            lastLoadedDayKey = nowKey
            viewedDate = Calendar.current.startOfDay(for: Date())
            calendarMonth = viewedDate
        }
        guard isConfigured else { return }
        await refreshAll()
    }

    func refreshAll() async {
        guard isConfigured else { return }
        isRefreshing = true
        defer { isRefreshing = false }

        async let dashTask: Void = refreshDashboard()
        async let wkTask: Void = refreshWorkouts()
        async let profTask: Void = refreshProfile()
        async let healthTask: Void = checkHealthOnly()
        _ = await (dashTask, wkTask, profTask, healthTask)
        cacheSizeLabel = SnapshotCache.sizeLabel()
    }

    func checkHealthOnly() async {
        let url = AuthStore.loadServerURL()
        guard !url.isEmpty else {
            isConnected = false
            latencyMs = nil
            return
        }
        do {
            let (health, ms) = try await client.checkHealth(baseURL: url)
            isConnected = health.dbOk
            latencyMs = ms
        } catch {
            isConnected = false
            latencyMs = nil
        }
    }

    func refreshDashboard() async {
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        do {
            let dto = try await client.fetchDashboard(
                baseURL: url,
                token: token,
                date: AppFormatters.isoDate.string(from: viewedDate),
                scope: periodScope,
                month: AppFormatters.isoMonth.string(from: calendarMonth),
                weightDays: weightDays
            )
            dashboard = dto
            isUnauthorized = false
            lastError = nil
            isConnected = true
            // Persist today's snapshot for instant next launch
            if AppFormatters.isoDate.string(from: viewedDate) == dto.today {
                SnapshotCache.save(dto, key: "dashboard")
            }
        } catch let apiErr as APIFailure {
            handleError(apiErr)
        } catch {
            lastError = error.localizedDescription
        }
    }

    func refreshWorkouts() async {
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        do {
            let dto = try await client.fetchWorkouts(baseURL: url, token: token)
            workoutsResponse = dto
            SnapshotCache.save(dto, key: "workouts")
            isUnauthorized = false
        } catch let apiErr as APIFailure {
            handleError(apiErr)
        } catch {
            lastError = error.localizedDescription
        }
    }

    func refreshProfile() async {
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        do {
            let dto = try await client.fetchProfile(baseURL: url, token: token)
            profile = dto
            SnapshotCache.save(dto, key: "profile")
        } catch {
            // Non-fatal; dashboard carries target summary
        }
    }

    func loadWorkoutDetail(id: Int, force: Bool = false) async {
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        do {
            let dto = try await client.fetchWorkoutDetail(baseURL: url, token: token, id: id, force: force)
            workoutDetails[id] = dto
        } catch let apiErr as APIFailure {
            handleError(apiErr)
        } catch {
            lastError = error.localizedDescription
        }
    }

    func triggerGarminSync() async {
        guard !isSyncingGarmin else { return }
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        isSyncingGarmin = true
        defer { isSyncingGarmin = false }
        do {
            _ = try await client.triggerGarminSync(baseURL: url, token: token)
            await refreshAll()
        } catch let apiErr as APIFailure {
            handleError(apiErr)
        } catch {
            lastError = error.localizedDescription
        }
    }

    func testAndSaveConnection(serverURL: String, token: String) async throws -> Int {
        let cleanURL = serverURL.trimmingCharacters(in: .whitespacesAndNewlines)
            .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        let cleanToken = token.trimmingCharacters(in: .whitespacesAndNewlines)
        let (_, ms) = try await client.checkHealth(baseURL: cleanURL)
        // Verify auth token against read endpoint before saving
        _ = try await client.fetchProfile(baseURL: cleanURL, token: cleanToken)
        AuthStore.save(serverURL: cleanURL, token: cleanToken)
        isConnected = true
        latencyMs = ms
        isUnauthorized = false
        lastError = nil
        await refreshAll()
        return ms
    }

    func clearCache() {
        SnapshotCache.clearAll()
        cacheSizeLabel = SnapshotCache.sizeLabel()
    }

    private func handleError(_ err: APIFailure) {
        if err.isUnauthorized {
            isUnauthorized = true
        }
        lastError = err.errorDescription
        if case .network = err {
            isConnected = false
            latencyMs = nil
        }
    }
}
