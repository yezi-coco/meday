import Foundation
import SwiftUI

@MainActor
final class SyncStore: ObservableObject {
    @Published var dashboard: DashboardDTO?
    @Published var periodOverview: PeriodOverviewDTO?
    @Published var calendarData: CalendarMonthDTO?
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
    @Published var periodRefDate: Date = Calendar.current.startOfDay(for: Date())
    @Published var calendarMonth: Date = Calendar.current.startOfDay(for: Date())
    @Published var weightDays: Int = 30

    @Published var dashboardByDate: [String: DashboardDTO] = [:]
    @Published var periodCache: [String: PeriodOverviewDTO] = [:]
    @Published var calendarCache: [String: CalendarMonthDTO] = [:]

    private let client = APIClient()
    private var lastLoadedDayKey: String = AppFormatters.isoDate.string(from: Date())
    private var lastFullRefreshAt: Date?
    private var dayCacheOrder: [String] = []
    private var periodCacheOrder: [String] = []
    private var calendarCacheOrder: [String] = []
    private var workoutDetailOrder: [Int] = []
    private var todayTask: Task<Void, Never>?
    private var periodTask: Task<Void, Never>?
    private var calendarTask: Task<Void, Never>?
    private var prefetchDayTask: Task<Void, Never>?
    private var prefetchPeriodTask: Task<Void, Never>?

    private static let maxDayCache = 24
    private static let maxPeriodCache = 16
    private static let maxCalendarCache = 12
    private static let maxWorkoutDetailCache = 10
    private static let foregroundRefreshCooldown: TimeInterval = 30

    var isConfigured: Bool { AuthStore.isConfigured }

    func cachedDashboard(for date: Date) -> DashboardDTO? {
        dashboardByDate[AppFormatters.isoDate.string(from: date)]
    }

    func cachedPeriod(scope: String, refDate: Date) -> PeriodOverviewDTO? {
        periodCache[periodCacheKey(scope: scope, refDate: refDate)]
    }

    private func storeDayCache(_ dto: DashboardDTO) {
        let key = dto.viewedDate
        if dashboardByDate[key] != dto {
            dashboardByDate[key] = dto
        }
        dayCacheOrder.removeAll { $0 == key }
        dayCacheOrder.append(key)
        let keepToday = dto.today
        let keepViewed = AppFormatters.isoDate.string(from: viewedDate)
        while dayCacheOrder.count > Self.maxDayCache {
            guard let evict = dayCacheOrder.first(where: { $0 != keepToday && $0 != keepViewed }) else { break }
            dayCacheOrder.removeAll { $0 == evict }
            dashboardByDate.removeValue(forKey: evict)
        }
    }

    private func storePeriodCache(_ period: PeriodOverviewDTO, key: String) {
        if periodCache[key] != period {
            periodCache[key] = period
        }
        periodCacheOrder.removeAll { $0 == key }
        periodCacheOrder.append(key)
        let keepCurrent = periodCacheKey(scope: periodScope, refDate: periodRefDate)
        while periodCacheOrder.count > Self.maxPeriodCache {
            guard let evict = periodCacheOrder.first(where: { $0 != keepCurrent }) else { break }
            periodCacheOrder.removeAll { $0 == evict }
            periodCache.removeValue(forKey: evict)
        }
    }

    private func storeCalendarCache(_ cal: CalendarMonthDTO) {
        let key = cal.month
        if calendarCache[key] != cal {
            calendarCache[key] = cal
        }
        calendarCacheOrder.removeAll { $0 == key }
        calendarCacheOrder.append(key)
        let keepCurrent = AppFormatters.isoMonth.string(from: calendarMonth)
        while calendarCacheOrder.count > Self.maxCalendarCache {
            guard let evict = calendarCacheOrder.first(where: { $0 != keepCurrent }) else { break }
            calendarCacheOrder.removeAll { $0 == evict }
            calendarCache.removeValue(forKey: evict)
        }
    }

    private func storeWorkoutDetail(_ dto: WorkoutDetailResponseDTO, id: Int) {
        if workoutDetails[id] != dto {
            workoutDetails[id] = dto
        }
        workoutDetailOrder.removeAll { $0 == id }
        workoutDetailOrder.append(id)
        while workoutDetailOrder.count > Self.maxWorkoutDetailCache {
            let evict = workoutDetailOrder.removeFirst()
            workoutDetails.removeValue(forKey: evict)
        }
    }

    func bootstrap() async {
        // 1) Instant SWR load from disk snapshots
        dashboard = SnapshotCache.load(DashboardDTO.self, key: "dashboard")
        if let dash = dashboard {
            periodOverview = dash.period
            calendarData = dash.calendar
            storeDayCache(dash)
            storePeriodCache(dash.period, key: periodCacheKey(scope: dash.period.scope, refDate: AppFormatters.parseISO(dash.period.start) ?? Date()))
            storeCalendarCache(dash.calendar)
        }
        workoutsResponse = SnapshotCache.load(WorkoutsResponseDTO.self, key: "workouts")
        profile = SnapshotCache.load(ProfileDTO.self, key: "profile")
        cacheSizeLabel = await SnapshotCache.sizeLabelAsync()

        guard isConfigured else { return }
        await refreshAll()
    }

    func handleForegroundOrMidnightCheck() async {
        let now = Date()
        let nowKey = AppFormatters.isoDate.string(from: now)
        let dayChanged = (nowKey != lastLoadedDayKey)
        if dayChanged {
            lastLoadedDayKey = nowKey
            viewedDate = Calendar.current.startOfDay(for: now)
            periodRefDate = viewedDate
            calendarMonth = viewedDate
        }
        guard isConfigured else { return }
        if !dayChanged, let last = lastFullRefreshAt, now.timeIntervalSince(last) < Self.foregroundRefreshCooldown {
            return
        }
        await refreshAll()
    }

    func refreshAll() async {
        guard isConfigured else { return }
        isRefreshing = true
        lastFullRefreshAt = Date()
        defer { isRefreshing = false }

        async let dashTask: Void = refreshDashboard()
        async let wkTask: Void = refreshWorkouts()
        async let profTask: Void = refreshProfile()
        async let healthTask: Void = checkHealthOnly()
        _ = await (dashTask, wkTask, profTask, healthTask)
        let size = await SnapshotCache.sizeLabelAsync()
        if cacheSizeLabel != size { cacheSizeLabel = size }
    }

    func checkHealthOnly() async {
        let url = AuthStore.loadServerURL()
        guard !url.isEmpty else {
            if isConnected { isConnected = false }
            if latencyMs != nil { latencyMs = nil }
            return
        }
        do {
            let (health, ms) = try await client.checkHealth(baseURL: url)
            if isConnected != health.dbOk { isConnected = health.dbOk }
            if latencyMs != ms { latencyMs = ms }
        } catch {
            if isConnected { isConnected = false }
            if latencyMs != nil { latencyMs = nil }
        }
    }

    func scheduleRefreshToday() {
        let reqDate = AppFormatters.isoDate.string(from: viewedDate)
        if let cached = dashboardByDate[reqDate], dashboard != cached {
            dashboard = cached
        }
        todayTask?.cancel()
        todayTask = Task {
            try? await Task.sleep(nanoseconds: 60_000_000)
            guard !Task.isCancelled else { return }
            await refreshTodayOnly()
        }
    }

    func scheduleRefreshPeriod() {
        let key = periodCacheKey(scope: periodScope, refDate: periodRefDate)
        if let cached = periodCache[key], periodOverview != cached {
            periodOverview = cached
        }
        periodTask?.cancel()
        periodTask = Task {
            try? await Task.sleep(nanoseconds: 60_000_000)
            guard !Task.isCancelled else { return }
            await refreshPeriodOnly()
        }
    }

    func scheduleRefreshCalendar() {
        let reqMonth = AppFormatters.isoMonth.string(from: calendarMonth)
        if let cached = calendarCache[reqMonth], calendarData != cached {
            calendarData = cached
        }
        calendarTask?.cancel()
        calendarTask = Task {
            try? await Task.sleep(nanoseconds: 60_000_000)
            guard !Task.isCancelled else { return }
            await refreshCalendarOnly()
        }
    }

    func refreshDashboard() async {
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        let reqDate = AppFormatters.isoDate.string(from: viewedDate)
        let reqScope = periodScope
        let reqPeriodStart = AppFormatters.isoDate.string(from: periodRefDate)
        let reqMonth = AppFormatters.isoMonth.string(from: calendarMonth)
        let reqPeriodMonth = AppFormatters.isoMonth.string(from: periodRefDate)
        do {
            let dto = try await client.fetchDashboard(
                baseURL: url,
                token: token,
                date: reqDate,
                scope: reqScope,
                periodStart: reqPeriodStart,
                month: reqMonth,
                weightDays: weightDays
            )
            if dashboard != dto { dashboard = dto }
            storeDayCache(dto)
            if calendarData != dto.calendar { calendarData = dto.calendar }
            storeCalendarCache(dto.calendar)
            if isUnauthorized { isUnauthorized = false }
            if lastError != nil { lastError = nil }
            if !isConnected { isConnected = true }
            // Backend prioritizes `month` over `period_start` when scope == "month".
            if reqScope == "week" || reqPeriodMonth == reqMonth {
                if periodOverview != dto.period { periodOverview = dto.period }
                let pKey = periodCacheKey(scope: dto.period.scope, refDate: periodRefDate)
                storePeriodCache(dto.period, key: pKey)
                prefetchAdjacentPeriods(scope: dto.period.scope, around: periodRefDate)
            } else {
                scheduleRefreshPeriod()
            }
            prefetchAdjacentDays(around: viewedDate)
            // Persist today's snapshot for instant next launch
            if dto.viewedDate == dto.today {
                SnapshotCache.save(dto, key: "dashboard")
            }
        } catch let apiErr as APIFailure {
            handleError(apiErr)
        } catch {
            lastError = error.localizedDescription
        }
    }

    func refreshTodayOnly() async {
        let reqDate = AppFormatters.isoDate.string(from: viewedDate)
        if let cached = dashboardByDate[reqDate], dashboard != cached {
            dashboard = cached
        }
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        do {
            let dto = try await client.fetchDashboard(
                baseURL: url,
                token: token,
                date: reqDate,
                scope: periodScope,
                periodStart: AppFormatters.isoDate.string(from: periodRefDate),
                month: AppFormatters.isoMonth.string(from: calendarMonth),
                weightDays: weightDays
            )
            guard !Task.isCancelled else { return }
            storeDayCache(dto)
            // Only swap dashboard if user is still viewing this date
            if AppFormatters.isoDate.string(from: viewedDate) == dto.viewedDate, dashboard != dto {
                dashboard = dto
            }
            if isUnauthorized { isUnauthorized = false }
            if lastError != nil { lastError = nil }
            if !isConnected { isConnected = true }
            prefetchAdjacentDays(around: viewedDate)
            if dto.viewedDate == dto.today {
                SnapshotCache.save(dto, key: "dashboard")
            }
        } catch is CancellationError {
            return
        } catch let apiErr as APIFailure {
            handleError(apiErr)
        } catch {
            lastError = error.localizedDescription
        }
    }

    func refreshPeriodOnly() async {
        let reqScope = periodScope
        let reqRef = periodRefDate
        let key = periodCacheKey(scope: reqScope, refDate: reqRef)
        if let cached = periodCache[key], periodOverview != cached {
            periodOverview = cached
        }
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        do {
            // Pass month: nil so backend always honors period_start even when scope == "month"
            let dto = try await client.fetchDashboard(
                baseURL: url,
                token: token,
                date: AppFormatters.isoDate.string(from: viewedDate),
                scope: reqScope,
                periodStart: AppFormatters.isoDate.string(from: reqRef),
                month: nil,
                weightDays: weightDays
            )
            guard !Task.isCancelled else { return }
            storePeriodCache(dto.period, key: key)
            if periodScope == reqScope && periodCacheKey(scope: periodScope, refDate: periodRefDate) == key,
               periodOverview != dto.period {
                periodOverview = dto.period
            }
            if isUnauthorized { isUnauthorized = false }
            if lastError != nil { lastError = nil }
            if !isConnected { isConnected = true }
            prefetchAdjacentPeriods(scope: reqScope, around: reqRef)
        } catch is CancellationError {
            return
        } catch let apiErr as APIFailure {
            handleError(apiErr)
        } catch {
            lastError = error.localizedDescription
        }
    }

    func refreshCalendarOnly() async {
        let reqMonth = AppFormatters.isoMonth.string(from: calendarMonth)
        if let cached = calendarCache[reqMonth], calendarData != cached {
            calendarData = cached
        }
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        do {
            let dto = try await client.fetchDashboard(
                baseURL: url,
                token: token,
                date: AppFormatters.isoDate.string(from: viewedDate),
                scope: periodScope,
                periodStart: AppFormatters.isoDate.string(from: periodRefDate),
                month: reqMonth,
                weightDays: weightDays
            )
            guard !Task.isCancelled else { return }
            storeCalendarCache(dto.calendar)
            if AppFormatters.isoMonth.string(from: calendarMonth) == dto.calendar.month,
               calendarData != dto.calendar {
                calendarData = dto.calendar
            }
            if isUnauthorized { isUnauthorized = false }
            if lastError != nil { lastError = nil }
            if !isConnected { isConnected = true }
        } catch is CancellationError {
            return
        } catch let apiErr as APIFailure {
            handleError(apiErr)
        } catch {
            lastError = error.localizedDescription
        }
    }

    func prefetchAdjacentDays(around date: Date) {
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        let cal = Calendar.current
        let today = cal.startOfDay(for: Date())
        let minDay = cal.date(byAdding: .day, value: -60, to: today)!
        let maxDay = cal.date(byAdding: .day, value: 7, to: today)!
        let reqScope = periodScope
        let reqPeriodStart = AppFormatters.isoDate.string(from: periodRefDate)
        let reqMonth = AppFormatters.isoMonth.string(from: calendarMonth)
        let wDays = weightDays

        prefetchDayTask?.cancel()
        prefetchDayTask = Task {
            try? await Task.sleep(nanoseconds: 150_000_000)
            guard !Task.isCancelled else { return }
            for delta in [-1, 1] {
                guard !Task.isCancelled else { return }
                guard let target = cal.date(byAdding: .day, value: delta, to: date),
                      target >= minDay, target <= maxDay else { continue }
                let iso = AppFormatters.isoDate.string(from: target)
                if dashboardByDate[iso] != nil { continue }
                if let dto = try? await client.fetchDashboard(
                    baseURL: url,
                    token: token,
                    date: iso,
                    scope: reqScope,
                    periodStart: reqPeriodStart,
                    month: reqMonth,
                    weightDays: wDays
                ) {
                    guard !Task.isCancelled else { return }
                    storeDayCache(dto)
                }
            }
        }
    }

    func prefetchAdjacentPeriods(scope: String, around refDate: Date) {
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        let cal = Calendar.current
        let today = cal.startOfDay(for: Date())
        let minDate = cal.date(byAdding: .month, value: -12, to: today)!
        let reqDate = AppFormatters.isoDate.string(from: viewedDate)
        let wDays = weightDays

        prefetchPeriodTask?.cancel()
        prefetchPeriodTask = Task {
            try? await Task.sleep(nanoseconds: 150_000_000)
            guard !Task.isCancelled else { return }
            for delta in [-1, 1] {
                guard !Task.isCancelled else { return }
                let target: Date? = scope == "month"
                    ? cal.date(byAdding: .month, value: delta, to: refDate)
                    : cal.date(byAdding: .day, value: delta * 7, to: refDate)
                guard let n = target, n >= minDate else { continue }
                if scope == "month" {
                    let curMonth = AppFormatters.isoMonth.string(from: today)
                    let targetMonth = AppFormatters.isoMonth.string(from: n)
                    if targetMonth > curMonth { continue }
                } else {
                    if mondayOfDate(n) > mondayOfDate(today) { continue }
                }
                let key = periodCacheKey(scope: scope, refDate: n)
                if periodCache[key] != nil { continue }
                if let dto = try? await client.fetchDashboard(
                    baseURL: url,
                    token: token,
                    date: reqDate,
                    scope: scope,
                    periodStart: AppFormatters.isoDate.string(from: n),
                    month: nil,
                    weightDays: wDays
                ) {
                    guard !Task.isCancelled else { return }
                    storePeriodCache(dto.period, key: key)
                }
            }
        }
    }

    private func mondayOfDate(_ date: Date) -> Date {
        let cal = Calendar.current
        let dayStart = cal.startOfDay(for: date)
        let wd = cal.component(.weekday, from: dayStart) // 1=Sun, 2=Mon...
        let daysFromMon = (wd + 5) % 7
        return cal.date(byAdding: .day, value: -daysFromMon, to: dayStart) ?? dayStart
    }

    private func periodCacheKey(scope: String, refDate: Date) -> String {
        if scope == "month" {
            return "month:\(AppFormatters.isoMonth.string(from: refDate))"
        }
        let cal = Calendar.current
        let dayStart = cal.startOfDay(for: refDate)
        let wd = cal.component(.weekday, from: dayStart) // 1=Sun, 2=Mon...
        let daysFromMon = (wd + 5) % 7
        let monday = cal.date(byAdding: .day, value: -daysFromMon, to: dayStart) ?? dayStart
        return "week:\(AppFormatters.isoDate.string(from: monday))"
    }

    func refreshWorkouts() async {
        let url = AuthStore.loadServerURL()
        let token = AuthStore.loadToken()
        guard !url.isEmpty, !token.isEmpty else { return }
        do {
            let dto = try await client.fetchWorkouts(baseURL: url, token: token)
            if workoutsResponse != dto {
                workoutsResponse = dto
                SnapshotCache.save(dto, key: "workouts")
            }
            if isUnauthorized { isUnauthorized = false }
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
            if profile != dto {
                profile = dto
                SnapshotCache.save(dto, key: "profile")
            }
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
            storeWorkoutDetail(dto, id: id)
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
