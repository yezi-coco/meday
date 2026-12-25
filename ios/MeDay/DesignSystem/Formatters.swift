import Foundation

enum AppFormatters {
    private static let zhCN = Locale(identifier: "zh_CN")

    static let decimal: NumberFormatter = {
        let f = NumberFormatter()
        f.numberStyle = .decimal
        return f
    }()

    static let isoDate: DateFormatter = makeDate("yyyy-MM-dd", locale: Locale(identifier: "en_US_POSIX"))
    static let isoMonth: DateFormatter = makeDate("yyyy-MM", locale: Locale(identifier: "en_US_POSIX"))
    static let yearMonthCN: DateFormatter = makeDate("yyyy年M月", locale: zhCN)
    static let monthDay: DateFormatter = makeDate("M月d日", locale: zhCN)
    static let monthDayWeekday: DateFormatter = makeDate("M月d日 · EEEE", locale: zhCN)
    static let monthDayShort: DateFormatter = makeDate("M/d", locale: zhCN)
    static let hhmm: DateFormatter = makeDate("HH:mm", locale: zhCN)
    static let isoTimestamp: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return f
    }()
    static let isoTimestampPlain: ISO8601DateFormatter = {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime]
        return f
    }()

    private static func makeDate(_ format: String, locale: Locale) -> DateFormatter {
        let f = DateFormatter()
        f.locale = locale
        f.dateFormat = format
        f.timeZone = TimeZone(identifier: "Asia/Shanghai") ?? .current
        return f
    }

    static func int(_ v: Double) -> String {
        int(Int(v.rounded()))
    }

    static func int(_ n: Int) -> String {
        decimal.string(from: NSNumber(value: n)) ?? "\(n)"
    }

    static func signedInt(_ v: Double) -> String {
        let n = Int(v.rounded())
        let body = int(abs(n))
        if n > 0 { return "+\(body)" }
        if n < 0 { return "-\(body)" }
        return "0"
    }

    static func parseISO(_ s: String) -> Date? {
        isoDate.date(from: String(s.prefix(10)))
    }

    static func parseTimestamp(_ s: String) -> Date? {
        isoTimestamp.date(from: s) ?? isoTimestampPlain.date(from: s)
    }

    static func formatDuration(_ seconds: Int) -> String {
        let h = seconds / 3600
        let m = (seconds % 3600) / 60
        let s = seconds % 60
        if h > 0 { return "\(h)h \(m)m" }
        return String(format: "%d:%02d", m, s)
    }

    static func formatPace(_ secPerKm: Int) -> String {
        guard secPerKm > 0 else { return "—" }
        return String(format: "%d'%02d\"", secPerKm / 60, secPerKm % 60)
    }

    static func relativeDateBadge(_ date: Date) -> String {
        let cal = Calendar.current
        let d = monthDay.string(from: date)
        if cal.isDateInToday(date) { return "\(d) · 今天" }
        if cal.isDateInYesterday(date) { return "\(d) · 昨天" }
        if cal.isDateInTomorrow(date) { return "\(d) · 明天" }
        let weekday = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"]
        let idx = cal.component(.weekday, from: date) - 1
        return "\(d) · \(weekday[max(0, min(6, idx))])"
    }

    static func monthDayWeekdayShort(_ date: Date) -> String {
        let cal = Calendar.current
        let d = monthDay.string(from: date)
        let weekday = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"]
        let idx = cal.component(.weekday, from: date) - 1
        return "\(d) · \(weekday[max(0, min(6, idx))])"
    }
}
