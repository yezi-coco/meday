import Charts
import SwiftUI
import UIKit

struct TrendsView: View {
    @EnvironmentObject var store: SyncStore
    @EnvironmentObject var appState: AppState

    @State private var sheetDay: DayItemDTO?

    var body: some View {
        NavigationStack {
            ZStack(alignment: .top) {
                Palette.canvas.ignoresSafeArea()

                ScrollViewReader { proxy in
                    ScrollView(showsIndicators: false) {
                        VStack(spacing: 14) {
                            Color.clear.frame(height: 1).id("trendsTop")

                            // Minimal centered header (NO calendar button, NO refresh button)
                            FloatingTopBar(title: "趋势")
                                .padding(.horizontal, 16)

                            if let dash = store.dashboard {
                                PeriodOverviewCarouselView(
                                    fallbackPeriod: store.periodOverview ?? dash.period,
                                    calibratedAvgBurn7d: dash.calibratedAvgBurn7d,
                                    targetKcal: dash.target.kcal
                                )
                                CalendarCardView(
                                    fallbackCalendar: store.calendarData ?? dash.calendar,
                                    todayISO: dash.today,
                                    onSelectDay: { sheetDay = $0 }
                                )
                                .padding(.horizontal, 16)
                                WeightTrendCardView(weights: dash.weights)
                                    .padding(.horizontal, 16)
                            } else {
                                ProgressView()
                                    .frame(maxWidth: .infinity)
                                    .padding(.vertical, 60)
                                    .whiteCard()
                                    .padding(.horizontal, 16)
                            }
                        }
                        .padding(.top, 4)
                        .padding(.bottom, Palette.scrollBottomInset)
                    }
                    .refreshable {
                        await store.refreshAll()
                    }
                    .onChange(of: appState.scrollToTopToken[.trends] ?? 0) { _, _ in
                        withAnimation { proxy.scrollTo("trendsTop", anchor: .top) }
                    }
                }
            }
            .toolbar(.hidden, for: .navigationBar)
        }
        .sheet(item: $sheetDay) { day in
            if let target = store.dashboard?.target {
                DayDetailSheet(day: day, target: target) {
                    sheetDay = nil
                    if let d = AppFormatters.parseISO(day.date) {
                        appState.jumpToToday(date: d, store: store)
                    }
                }
            }
        }
    }

}

// MARK: - Isolated Card 2: 营养日历

private struct CalendarCardView: View {
    @EnvironmentObject var store: SyncStore
    let fallbackCalendar: CalendarMonthDTO
    let todayISO: String
    let onSelectDay: (DayItemDTO) -> Void

    @State private var monthOffset: Int = 0

    var body: some View {
        let calData = store.calendarData ?? fallbackCalendar
        let parts = calData.month.split(separator: "-")
        let year = parts.first.map(String.init) ?? "2026"
        let monthNum = parts.count > 1 ? (Int(parts[1]) ?? 12) : 12

        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .firstTextBaseline, spacing: 6) {
                Text("\(monthNum)月")
                    .font(.app(20, weight: .bold))
                    .foregroundColor(Palette.textPrimary)
                Text(year)
                    .font(.num(13, weight: .medium))
                    .foregroundColor(Palette.textSecondary)
                Spacer()
            }

            let weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 0), count: 7), spacing: 4) {
                ForEach(weekdays, id: \.self) { wd in
                    Text(wd)
                        .font(.app(11))
                        .foregroundColor(Palette.textTertiary)
                        .padding(.bottom, 2)
                }
            }

            TabView(selection: $monthOffset) {
                ForEach(-6...0, id: \.self) { off in
                    let pageKey = monthKey(offset: off)
                    let pageDays = store.calendarCache[pageKey]?.days
                        ?? (calData.month == pageKey ? calData.days : [])
                    calendarMonthGrid(pageDays)
                        .tag(off)
                }
            }
            .tabViewStyle(.page(indexDisplayMode: .never))
            .frame(height: 270)
            .onChange(of: monthOffset) { _, newOff in
                let cal = Calendar.current
                let base = cal.startOfDay(for: Date())
                if let target = cal.date(byAdding: .month, value: newOff, to: base) {
                    store.calendarMonth = target
                    store.scheduleRefreshCalendar()
                }
            }

            HStack {
                Text("达标 ")
                    .foregroundColor(Palette.textSecondary) +
                Text("\(calData.goodDays)")
                    .fontWeight(.bold)
                    .foregroundColor(Palette.textPrimary) +
                Text(" 天 · 超标 ")
                    .foregroundColor(Palette.textSecondary) +
                Text("\(calData.overDays)")
                    .fontWeight(.bold)
                    .foregroundColor(Palette.textPrimary) +
                Text(" 天")
                    .foregroundColor(Palette.textSecondary)
                Spacer()
                Text("本月达标率 ")
                    .foregroundColor(Palette.textSecondary) +
                Text("\(calData.complianceRatePct)%")
                    .fontWeight(.bold)
                    .foregroundColor(Palette.greenDeep)
            }
            .font(.app(11))
        }
        .whiteCard(padding: 16, radius: 20)
    }

    private func calendarMonthGrid(_ days: [DayItemDTO]) -> some View {
        let firstWeekdayPad: Int = {
            guard let first = days.first, let d = AppFormatters.parseISO(first.date) else { return 0 }
            let wd = Calendar.current.component(.weekday, from: d)
            return (wd + 5) % 7
        }()
        let cells: [DayItemDTO?] = Array(repeating: nil, count: firstWeekdayPad) + days.map { Optional($0) }

        return LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 0), count: 7), spacing: 6) {
            ForEach(Array(cells.enumerated()), id: \.offset) { _, optDay in
                if let day = optDay {
                    let isToday = (day.date == todayISO)
                    let isFuture = (day.heatState == "future")
                    let dayNum = Int(day.date.suffix(2)) ?? 1

                    Button {
                        guard !isFuture && day.intakeKcal > 0 else { return }
                        onSelectDay(day)
                    } label: {
                        VStack(spacing: 2) {
                            if isToday {
                                Text("\(dayNum)")
                                    .font(.num(12.5, weight: .bold))
                                    .foregroundColor(.white)
                                    .frame(width: 24, height: 24)
                                    .background(Circle().fill(Palette.blue))
                            } else {
                                Text("\(dayNum)")
                                    .font(.num(13.5, weight: isFuture || day.heatState == "missing" ? .medium : .bold))
                                    .foregroundColor(isFuture ? Palette.missing : (day.heatState == "missing" ? Palette.textTertiary : Palette.textPrimary))
                                    .frame(height: 24)
                            }

                            if !isFuture && day.intakeKcal > 0 {
                                Text(AppFormatters.int(day.intakeKcal))
                                    .font(.num(8.6))
                                    .foregroundColor(Palette.textSecondary)
                                Capsule()
                                    .fill(isToday ? Palette.blue : Palette.heatColor(for: day.heatState))
                                    .frame(width: 20, height: 3)
                            } else {
                                Text(isFuture ? " " : "—")
                                    .font(.num(9))
                                    .foregroundColor(Palette.missing)
                                Color.clear.frame(height: 3)
                            }
                        }
                        .frame(height: 48)
                    }
                    .buttonStyle(.plain)
                } else {
                    Color.clear.frame(height: 48)
                }
            }
        }
    }

    private func monthKey(offset: Int) -> String {
        let cal = Calendar.current
        let base = cal.startOfDay(for: Date())
        let target = cal.date(byAdding: .month, value: offset, to: base) ?? base
        return AppFormatters.isoMonth.string(from: target)
    }
}

// MARK: - Isolated Card 3: 体重趋势 & BMI

private struct WeightTrendCardView: View {
    @EnvironmentObject var store: SyncStore
    let weights: WeightsSummaryDTO

    @State private var selectedWeightDate: String?

    var body: some View {
        let w = weights
        let scrubbedW = w.series.first { $0.date == selectedWeightDate }

        VStack(spacing: 10) {
            HStack {
                Text("体重趋势")
                    .font(.app(15.5, weight: .bold))
                    .foregroundColor(Palette.textPrimary)
                Spacer()
                HStack(spacing: 2) {
                    ForEach([(30, "1月"), (90, "3月"), (180, "6月"), (365, "1年")], id: \.0) { days, lbl in
                        let act = (store.weightDays == days)
                        Button {
                            guard !act else { return }
                            store.weightDays = days
                            Task { await store.refreshDashboard() }
                        } label: {
                            Text(lbl)
                                .font(.app(10, weight: act ? .semibold : .medium))
                                .foregroundColor(act ? Palette.textPrimary : Palette.textSecondary)
                                .padding(.horizontal, 8)
                                .padding(.vertical, 4)
                                .background(Capsule().fill(act ? Color.white : Color.clear))
                        }
                        .buttonStyle(.plain)
                    }
                }
                .padding(2.5)
                .background(Capsule().fill(Color(hex: 0xEFEFF4)))
            }

            HStack {
                AccentMetricColumn(
                    accentColor: Palette.green,
                    value: scrubbedW.map { String(format: "%.2f", $0.kg) }
                        ?? w.latestKg.map { String(format: "%.2f", $0) } ?? "—",
                    unit: "kg",
                    label: scrubbedW.map { "选中日期 \($0.date)" }
                        ?? w.remainingKg.map { String(format: "距目标 %.1f 剩 %.2f kg", w.targetKg, $0) }
                        ?? "暂无体重记录",
                    valueSize: 25
                )
                if let delta = w.periodDeltaKg {
                    Text(String(format: "%@ %.2f kg", delta <= 0 ? "↓" : "↑", abs(delta)))
                        .font(.num(11.5, weight: .semibold))
                        .foregroundColor(delta <= 0 ? Palette.greenDeep : Palette.redDeep)
                        .padding(.horizontal, 9)
                        .padding(.vertical, 4)
                        .background(Capsule().fill(delta <= 0 ? Palette.greenBg : Palette.redBg))
                }
            }

            if w.series.count >= 2 {
                let minKg = (w.series.map(\.kg).min() ?? 60) - 0.4
                let maxKg = (w.series.map(\.kg).max() ?? 66) + 0.4
                let weightDates = w.series.map(\.date)

                Chart {
                    ForEach(w.series) { pt in
                        AreaMark(
                            x: .value("日期", pt.date),
                            yStart: .value("底", minKg),
                            yEnd: .value("均线", pt.ma7Kg)
                        )
                        .foregroundStyle(
                            LinearGradient(
                                colors: [Palette.green.opacity(0.20), Palette.green.opacity(0.01)],
                                startPoint: .top,
                                endPoint: .bottom
                            )
                        )
                        .interpolationMethod(.catmullRom)

                        LineMark(
                            x: .value("日期", pt.date),
                            y: .value("实测", pt.kg),
                            series: .value("序列", "实测")
                        )
                        .foregroundStyle(Palette.textTertiary.opacity(0.65))
                        .lineStyle(StrokeStyle(lineWidth: 1.2, dash: [3, 3]))

                        LineMark(
                            x: .value("日期", pt.date),
                            y: .value("7日均线", pt.ma7Kg),
                            series: .value("序列", "均线")
                        )
                        .foregroundStyle(Palette.green)
                        .lineStyle(StrokeStyle(lineWidth: 2.4, lineCap: .round))
                        .interpolationMethod(.catmullRom)
                    }

                    if let s = scrubbedW {
                        RuleMark(x: .value("日期", s.date))
                            .foregroundStyle(Palette.textSecondary.opacity(0.45))
                            .lineStyle(StrokeStyle(lineWidth: 1, dash: [3, 3]))
                        RuleMark(y: .value("体重", s.kg))
                            .foregroundStyle(Palette.green.opacity(0.55))
                            .lineStyle(StrokeStyle(lineWidth: 1, dash: [3, 3]))
                        PointMark(
                            x: .value("日期", s.date),
                            y: .value("体重", s.kg)
                        )
                        .symbol {
                            Circle()
                                .fill(Palette.green)
                                .frame(width: 9, height: 9)
                                .overlay(Circle().stroke(Color.white, lineWidth: 2))
                                .shadow(color: Palette.green.opacity(0.35), radius: 3)
                        }
                    }
                }
                .chartXScale(domain: weightDates)
                .chartYScale(domain: minKg...maxKg)
                .chartXAxis(.hidden)
                .chartOverlay { proxy in
                    GeometryReader { geo in
                        Rectangle()
                            .fill(Color.clear)
                            .contentShape(Rectangle())
                            .gesture(
                                DragGesture(minimumDistance: 0)
                                    .onChanged { value in
                                        guard !weightDates.isEmpty, let plotFrame = proxy.plotFrame else { return }
                                        let x = value.location.x - geo[plotFrame].origin.x
                                        guard x >= 0, x <= proxy.plotSize.width else { return }
                                        let d: String = {
                                            if let hit = proxy.value(atX: x, as: String.self), weightDates.contains(hit) {
                                                return hit
                                            }
                                            let idx = min(weightDates.count - 1, max(0, Int((x / proxy.plotSize.width) * CGFloat(weightDates.count))))
                                            return weightDates[idx]
                                        }()
                                        if d != selectedWeightDate {
                                            selectedWeightDate = d
                                            Haptics.impact()
                                        }
                                    }
                                    .onEnded { _ in selectedWeightDate = nil }
                            )
                    }
                }
                .frame(height: 112)
            } else {
                Text("暂无足够体重数据")
                    .font(.app(12))
                    .foregroundColor(Palette.textTertiary)
                    .frame(height: 90)
            }

            Divider().overlay(Palette.divider)
            BmiPinBar(bmi: w.bmi)
        }
        .whiteCard(padding: 16, radius: 20)
    }
}

// MARK: - Native Horizontal Peeking Carousel for 周概览 / 月概览 (Scheme B2 - 20%)

private struct PeriodOverviewCarouselView: View {
    @EnvironmentObject var store: SyncStore
    let fallbackPeriod: PeriodOverviewDTO
    let calibratedAvgBurn7d: Double
    let targetKcal: Double

    private let periodOffsets: [Int] = Array(-12...0)
    @State private var scrolledOffset: Int? = 0

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            LazyHStack(spacing: 12) {
                ForEach(periodOffsets, id: \.self) { off in
                    let refDate = dateForOffset(off, scope: store.periodScope)
                    let cached = store.cachedPeriod(scope: store.periodScope, refDate: refDate)
                        ?? (off == 0 && fallbackPeriod.scope == store.periodScope ? fallbackPeriod : nil)

                    PeriodOverviewCardView(
                        period: cached,
                        refDate: refDate,
                        scope: store.periodScope,
                        isCurrent: off == 0,
                        calibratedAvgBurn7d: calibratedAvgBurn7d,
                        targetKcal: targetKcal,
                        periodScope: $store.periodScope,
                        onReturnCurrent: {
                            Haptics.impact()
                            withAnimation(.spring(response: 0.36, dampingFraction: 0.86)) {
                                scrolledOffset = 0
                            }
                        },
                        onChangeScope: {
                            let today = Calendar.current.startOfDay(for: Date())
                            store.periodRefDate = today
                            scrolledOffset = 0
                            store.scheduleRefreshPeriod()
                            store.prefetchAdjacentPeriods(scope: store.periodScope, around: today)
                        }
                    )
                    .containerRelativeFrame(.horizontal)
                    .focusCarouselTransition()
                    .id(off)
                }
            }
            .scrollTargetLayout()
        }
        .contentMargins(.horizontal, 16, for: .scrollContent)
        .scrollTargetBehavior(.viewAligned)
        .scrollPosition(id: $scrolledOffset)
        .scrollClipDisabled()
        .onAppear {
            let initial = offsetForDate(store.periodRefDate, scope: store.periodScope)
            scrolledOffset = initial
            store.prefetchAdjacentPeriods(scope: store.periodScope, around: store.periodRefDate)
        }
        .onChange(of: scrolledOffset) { _, newOff in
            guard let newOff else { return }
            let curOff = offsetForDate(store.periodRefDate, scope: store.periodScope)
            guard newOff != curOff else { return }
            let ref = dateForOffset(newOff, scope: store.periodScope)
            Haptics.impact()
            store.periodRefDate = ref
            store.scheduleRefreshPeriod()
            store.prefetchAdjacentPeriods(scope: store.periodScope, around: ref)
        }
    }

    private func dateForOffset(_ off: Int, scope: String) -> Date {
        let cal = Calendar.current
        let today = cal.startOfDay(for: Date())
        if scope == "month" {
            return cal.date(byAdding: .month, value: off, to: today) ?? today
        }
        return cal.date(byAdding: .day, value: off * 7, to: today) ?? today
    }

    private func offsetForDate(_ date: Date, scope: String) -> Int {
        let cal = Calendar.current
        let today = cal.startOfDay(for: Date())
        let target = cal.startOfDay(for: date)
        if scope == "month" {
            let tComps = cal.dateComponents([.year, .month], from: target)
            let cComps = cal.dateComponents([.year, .month], from: today)
            let months = (tComps.year! - cComps.year!) * 12 + (tComps.month! - cComps.month!)
            return max(-12, min(0, months))
        }
        let mToday = mondayOf(today)
        let mTarget = mondayOf(target)
        let days = cal.dateComponents([.day], from: mToday, to: mTarget).day ?? 0
        return max(-12, min(0, days / 7))
    }

    private func mondayOf(_ date: Date) -> Date {
        let cal = Calendar.current
        let d = cal.startOfDay(for: date)
        let wd = cal.component(.weekday, from: d)
        let daysFromMon = (wd + 5) % 7
        return cal.date(byAdding: .day, value: -daysFromMon, to: d) ?? d
    }
}

// MARK: - Single Period Card Inside Native Carousel

private struct PeriodOverviewCardView: View {
    let period: PeriodOverviewDTO?
    let refDate: Date
    let scope: String
    let isCurrent: Bool
    let calibratedAvgBurn7d: Double
    let targetKcal: Double
    @Binding var periodScope: String
    let onReturnCurrent: () -> Void
    let onChangeScope: () -> Void

    @State private var selectedBarDate: String?

    var body: some View {
        let burnRef = (period?.avgBurnKcal ?? 0) > 0 ? (period?.avgBurnKcal ?? 0) : calibratedAvgBurn7d
        let planRef = targetKcal
        let days = period?.days ?? []
        let scrubbed = days.first { $0.date == selectedBarDate }
        let orderedDates = days.map(\.date)

        VStack(spacing: 13) {
            HStack(spacing: 8) {
                segmentedScope
                Spacer(minLength: 4)
                if !isCurrent {
                    Button(action: onReturnCurrent) {
                        Text(scope == "month" ? "回到本月" : "回到本周")
                            .font(.app(10.5, weight: .semibold))
                            .foregroundColor(Palette.blue)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 4)
                            .background(Capsule().fill(Palette.blueBg))
                    }
                    .buttonStyle(.plain)
                }
                Text(labelText)
                    .font(.app(11, weight: .semibold))
                    .foregroundColor(Palette.textPrimary)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(Capsule().fill(Palette.metricBg))
                    .lineLimit(1)
            }

            HStack(spacing: 12) {
                AccentMetricColumn(
                    accentColor: Palette.blue,
                    value: period.map { AppFormatters.int($0.avgIntakeKcal) } ?? "—",
                    unit: "kcal",
                    label: "日均摄入"
                )
                AccentMetricColumn(
                    accentColor: Palette.green,
                    value: period.map { AppFormatters.int($0.avgBurnKcal) } ?? "—",
                    unit: "kcal",
                    label: "日均消耗"
                )
            }

            MetricGridStrip(items: [
                MetricCellItem(
                    value: period.map { "\(AppFormatters.signedInt($0.totalNetKcal)) kcal" } ?? "—",
                    valueColor: (period?.totalNetKcal ?? 0) <= 0 ? Palette.greenDeep : Palette.redDeep,
                    label: scope == "month" ? "月盈亏" : "周盈亏"
                ),
                MetricCellItem(
                    value: period?.weightDeltaKg.map { String(format: "%+.2f kg", $0) } ?? "—",
                    label: "周期掉秤"
                ),
                MetricCellItem(
                    value: period.map { "\($0.completeDays) 天" } ?? "—",
                    label: "完整日"
                ),
            ])

            HStack(spacing: 10) {
                if let s = scrubbed {
                    HStack(spacing: 6) {
                        Text(String(s.date.suffix(5)))
                            .font(.num(11, weight: .bold))
                            .foregroundColor(Palette.textPrimary)
                        Text("摄入 \(AppFormatters.int(s.intakeKcal)) / 消耗 \(AppFormatters.int(s.burnRefKcal))")
                            .font(.num(10.5))
                            .foregroundColor(Palette.textSecondary)
                            .lineLimit(1)
                    }
                    Spacer(minLength: 4)
                    if let net = s.netKcal {
                        Text("盈亏 \(AppFormatters.signedInt(net))")
                            .font(.num(10, weight: .semibold))
                            .foregroundColor(net <= 0 ? Palette.greenDeep : Palette.redDeep)
                            .padding(.horizontal, 7)
                            .padding(.vertical, 2.5)
                            .background(Capsule().fill(net <= 0 ? Palette.greenBg : Palette.redBg))
                            .lineLimit(1)
                    }
                } else {
                    Spacer()
                    legendDash("消耗 \(AppFormatters.int(burnRef))", color: Palette.redDeep)
                    legendDash("计划 \(AppFormatters.int(planRef))", color: Palette.blue)
                }
            }
            .frame(height: 26)

            if !orderedDates.isEmpty {
                Chart {
                    if burnRef > 0 {
                        RuleMark(y: .value("消耗", burnRef))
                            .foregroundStyle(Palette.red.opacity(0.58))
                            .lineStyle(StrokeStyle(lineWidth: 1.2, dash: [4, 3]))
                    }
                    if planRef > 0 {
                        RuleMark(y: .value("计划", planRef))
                            .foregroundStyle(Palette.blue.opacity(0.58))
                            .lineStyle(StrokeStyle(lineWidth: 1.2, dash: [4, 3]))
                    }
                    ForEach(days) { d in
                        let isSelected = (selectedBarDate == nil || selectedBarDate == d.date)
                        let val = max(d.intakeKcal, d.heatState == "missing" ? 180 : 0)
                        BarMark(
                            x: .value("日期", d.date),
                            y: .value("热量", val),
                            width: scope == "week" ? .fixed(22) : .automatic
                        )
                        .foregroundStyle(Palette.heatColor(for: d.heatState).opacity(isSelected ? 1.0 : 0.3))
                        .cornerRadius(5)
                    }
                    // Draw RuleMark(x:) AFTER ForEach so Swift Charts never reorders the categorical X-axis
                    if let s = scrubbed {
                        RuleMark(x: .value("日期", s.date))
                            .foregroundStyle(Palette.textSecondary.opacity(0.35))
                            .lineStyle(StrokeStyle(lineWidth: 1, dash: [3, 3]))
                    }
                }
                .chartXScale(domain: orderedDates)
                .chartYAxis(.hidden)
                .chartXAxis {
                    if scope == "month" {
                        let ticks = monthTickDates(days)
                        AxisMarks(values: ticks) { value in
                            AxisValueLabel {
                                if let iso = value.as(String.self) {
                                    Text(shortBarLabel(iso, scope: scope))
                                        .font(.app(10))
                                        .foregroundStyle(Palette.textTertiary)
                                }
                            }
                        }
                    } else {
                        AxisMarks(values: orderedDates) { value in
                            AxisValueLabel {
                                if let iso = value.as(String.self) {
                                    Text(shortBarLabel(iso, scope: scope))
                                        .font(.app(10))
                                        .foregroundStyle(Palette.textTertiary)
                                }
                            }
                        }
                    }
                }
                .chartOverlay { proxy in
                    GeometryReader { geo in
                        Rectangle()
                            .fill(Color.clear)
                            .contentShape(Rectangle())
                            .highPriorityGesture(
                                DragGesture(minimumDistance: 0)
                                    .onChanged { value in
                                        guard !orderedDates.isEmpty, let plotFrame = proxy.plotFrame else { return }
                                        let x = value.location.x - geo[plotFrame].origin.x
                                        guard x >= 0, x <= proxy.plotSize.width else { return }
                                        let targetDate: String = {
                                            if let hit = proxy.value(atX: x, as: String.self), orderedDates.contains(hit) {
                                                return hit
                                            }
                                            let idx = min(orderedDates.count - 1, max(0, Int((x / proxy.plotSize.width) * CGFloat(orderedDates.count))))
                                            return orderedDates[idx]
                                        }()
                                        if targetDate != selectedBarDate {
                                            selectedBarDate = targetDate
                                            Haptics.impact()
                                        }
                                    }
                                    .onEnded { _ in
                                        selectedBarDate = nil
                                    }
                            )
                    }
                }
                .frame(height: 150)
            } else {
                ProgressView()
                    .frame(maxWidth: .infinity)
                    .frame(height: 150)
            }
        }
        .opacity(period == nil ? 0.65 : 1.0)
        .whiteCard(padding: 16, radius: 20)
    }

    private var segmentedScope: some View {
        HStack(spacing: 2) {
            ForEach([("week", "周概览"), ("month", "月概览")], id: \.0) { code, label in
                let act = (periodScope == code)
                Button {
                    guard !act else { return }
                    selectedBarDate = nil
                    withAnimation(.easeInOut(duration: 0.2)) {
                        periodScope = code
                    }
                    onChangeScope()
                } label: {
                    Text(label)
                        .font(.app(11, weight: act ? .semibold : .medium))
                        .foregroundColor(act ? Palette.textPrimary : Palette.textSecondary)
                        .padding(.horizontal, 10)
                        .padding(.vertical, 5)
                        .background(
                            Capsule()
                                .fill(act ? Color.white : Color.clear)
                                .shadow(color: .black.opacity(act ? 0.08 : 0), radius: 3, x: 0, y: 1)
                        )
                }
                .buttonStyle(.plain)
            }
        }
        .padding(3)
        .background(Capsule().fill(Color(hex: 0xEFEFF4)))
    }

    private var labelText: String {
        if let p = period, let d1 = AppFormatters.parseISO(p.start), let d2 = AppFormatters.parseISO(p.end) {
            if scope == "month" {
                return AppFormatters.yearMonthCN.string(from: d1)
            }
            return "\(AppFormatters.monthDayShort.string(from: d1)) – \(AppFormatters.monthDayShort.string(from: d2))"
        }
        if scope == "month" {
            return AppFormatters.yearMonthCN.string(from: refDate)
        }
        let cal = Calendar.current
        let d = cal.startOfDay(for: refDate)
        let wd = cal.component(.weekday, from: d)
        let mon = cal.date(byAdding: .day, value: -((wd + 5) % 7), to: d) ?? d
        let sun = cal.date(byAdding: .day, value: 6, to: mon) ?? mon
        return "\(AppFormatters.monthDayShort.string(from: mon)) – \(AppFormatters.monthDayShort.string(from: sun))"
    }

    private func legendDash(_ text: String, color: Color) -> some View {
        HStack(spacing: 4) {
            Rectangle()
                .stroke(color, style: StrokeStyle(lineWidth: 1.6, dash: [3, 2]))
                .frame(width: 12, height: 1)
            Text(text)
                .font(.num(10, weight: .semibold))
                .foregroundColor(color)
        }
    }

    private func monthTickDates(_ days: [DayItemDTO]) -> [String] {
        guard !days.isEmpty else { return [] }
        let wantedDays: Set<Int> = [1, 5, 10, 15, 20, 25, days.count]
        return days.enumerated().compactMap { idx, item in
            wantedDays.contains(idx + 1) ? item.date : nil
        }
    }

    private func shortBarLabel(_ iso: String, scope: String) -> String {
        guard let d = AppFormatters.parseISO(iso) else { return iso }
        if scope == "month" { return "\(Calendar.current.component(.day, from: d))" }
        let names = ["日", "一", "二", "三", "四", "五", "六"]
        let idx = Calendar.current.component(.weekday, from: d) - 1
        return "周\(names[max(0, min(6, idx))])"
    }
}
