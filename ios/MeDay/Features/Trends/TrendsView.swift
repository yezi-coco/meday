import Charts
import SwiftUI
import UIKit

struct TrendsView: View {
    @EnvironmentObject var store: SyncStore
    @EnvironmentObject var appState: AppState

    @State private var selectedBarDate: String?
    @State private var selectedWeightDate: String?
    @State private var sheetDay: DayItemDTO?
    @State private var monthOffset: Int = 0

    private let haptic = UIImpactFeedbackGenerator(style: .light)

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView(showsIndicators: false) {
                    VStack(spacing: 14) {
                        Color.clear.frame(height: 1).id("trendsTop")

                        // Minimal centered header (NO calendar button, NO refresh button)
                        FloatingTopBar(title: "趋势")

                        if let dash = store.dashboard {
                            periodOverviewCard(dash)
                            calendarCard(dash)
                            weightTrendCard(dash)
                        } else {
                            ProgressView()
                                .frame(maxWidth: .infinity)
                                .padding(.vertical, 60)
                                .whiteCard()
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 4)
                    .padding(.bottom, 102)
                }
                .background(Palette.canvas.ignoresSafeArea())
                .refreshable {
                    await store.refreshAll()
                }
                .onChange(of: appState.scrollToTopToken[.trends] ?? 0) { _, _ in
                    withAnimation { proxy.scrollTo("trendsTop", anchor: .top) }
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

    // MARK: - Card 1: 周概览 / 月概览

    private func periodOverviewCard(_ dash: DashboardDTO) -> some View {
        let p = dash.period
        let burnRef = p.avgBurnKcal > 0 ? p.avgBurnKcal : dash.calibratedAvgBurn7d
        let planRef = dash.target.kcal
        let scrubbed = p.days.first { $0.date == selectedBarDate }

        return VStack(spacing: 13) {
            HStack {
                segmentedScope
                Spacer()
                Text(periodLabel(p))
                    .font(.app(11, weight: .semibold))
                    .foregroundColor(Palette.textPrimary)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(Capsule().fill(Palette.metricBg))
            }

            HStack(spacing: 12) {
                AccentMetricColumn(
                    accentColor: Palette.blue,
                    value: AppFormatters.int(p.avgIntakeKcal),
                    unit: "kcal",
                    label: "日均摄入"
                )
                AccentMetricColumn(
                    accentColor: Palette.green,
                    value: AppFormatters.int(p.avgBurnKcal),
                    unit: "kcal",
                    label: "日均消耗"
                )
            }

            // Unified #F3F4F6 3-col strip matching Training page
            MetricGridStrip(items: [
                MetricCellItem(
                    value: "\(AppFormatters.signedInt(p.totalNetKcal)) kcal",
                    valueColor: p.totalNetKcal <= 0 ? Palette.greenDeep : Palette.redDeep,
                    label: p.scope == "month" ? "月盈亏" : "周盈亏"
                ),
                MetricCellItem(
                    value: p.weightDeltaKg.map { String(format: "%+.2f kg", $0) } ?? "—",
                    label: "周期掉秤"
                ),
                MetricCellItem(
                    value: "\(p.completeDays) 天",
                    label: "完整日"
                ),
            ])

            // Fixed reading bar during Drag Scrub (prevents finger occlusion)
            if let s = scrubbed {
                HStack {
                    VStack(alignment: .leading, spacing: 1) {
                        Text(s.date)
                            .font(.app(11, weight: .bold))
                            .foregroundColor(Palette.textPrimary)
                        Text("摄入 \(AppFormatters.int(s.intakeKcal)) · 消耗 \(AppFormatters.int(s.burnRefKcal)) kcal")
                            .font(.num(10.5))
                            .foregroundColor(Palette.textSecondary)
                    }
                    Spacer()
                    if let net = s.netKcal {
                        Text("盈亏 \(AppFormatters.signedInt(net))")
                            .font(.num(10.5, weight: .semibold))
                            .foregroundColor(net <= 0 ? Palette.greenDeep : Palette.redDeep)
                            .padding(.horizontal, 8)
                            .padding(.vertical, 3)
                            .background(Capsule().fill(net <= 0 ? Palette.greenBg : Palette.redBg))
                    }
                }
                .padding(.horizontal, 11)
                .padding(.vertical, 7)
                .background(
                    RoundedRectangle(cornerRadius: 11)
                        .fill(Palette.metricBg)
                        .overlay(RoundedRectangle(cornerRadius: 11).stroke(Palette.blue.opacity(0.22), lineWidth: 0.8))
                )
            }

            // Right-aligned dashed legend above full-width symmetric chart
            HStack(spacing: 12) {
                Spacer()
                legendDash("消耗 \(AppFormatters.int(burnRef))", color: Palette.redDeep)
                legendDash("计划 \(AppFormatters.int(planRef))", color: Palette.blue)
            }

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
                ForEach(p.days) { d in
                    let isSelected = (selectedBarDate == nil || selectedBarDate == d.date)
                    let val = max(d.intakeKcal, d.heatState == "missing" ? 180 : 0)
                    BarMark(
                        x: .value("日期", shortBarLabel(d.date, scope: p.scope)),
                        y: .value("热量", val),
                        width: p.scope == "week" ? .fixed(22) : .automatic
                    )
                    .foregroundStyle(Palette.heatColor(for: d.heatState).opacity(isSelected ? 1.0 : 0.3))
                    .cornerRadius(5)
                }
            }
            .chartYAxis(.hidden)
            .chartXAxis {
                AxisMarks { _ in
                    AxisValueLabel()
                        .font(.app(10))
                        .foregroundStyle(Palette.textTertiary)
                }
            }
            .chartOverlay { proxy in
                GeometryReader { geo in
                    Rectangle()
                        .fill(Color.clear)
                        .contentShape(Rectangle())
                        .gesture(
                            DragGesture(minimumDistance: 0)
                                .onChanged { value in
                                    guard let plotFrame = proxy.plotFrame else { return }
                                    let x = value.location.x - geo[plotFrame].origin.x
                                    guard x >= 0, x <= proxy.plotSize.width else { return }
                                    let idx = min(p.days.count - 1, max(0, Int((x / proxy.plotSize.width) * CGFloat(p.days.count))))
                                    let targetDate = p.days[idx].date
                                    if targetDate != selectedBarDate {
                                        selectedBarDate = targetDate
                                        haptic.impactOccurred()
                                    }
                                }
                                .onEnded { _ in
                                    selectedBarDate = nil
                                }
                        )
                }
            }
            .frame(height: 150)
        }
        .whiteCard(padding: 16, radius: 20)
    }

    private var segmentedScope: some View {
        HStack(spacing: 2) {
            ForEach([("week", "周概览"), ("month", "月概览")], id: \.0) { code, label in
                let act = (store.periodScope == code)
                Button {
                    guard !act else { return }
                    withAnimation(.easeInOut(duration: 0.18)) {
                        store.periodScope = code
                    }
                    Task { await store.refreshDashboard() }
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

    // MARK: - Card 2: 营养日历（左右滑动直接切月，月标题深灰黑）

    private func calendarCard(_ dash: DashboardDTO) -> some View {
        let calData = dash.calendar
        let parts = calData.month.split(separator: "-")
        let year = parts.first.map(String.init) ?? "2026"
        let monthNum = parts.count > 1 ? (Int(parts[1]) ?? 12) : 12

        return VStack(alignment: .leading, spacing: 10) {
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

            // Swipe left/right to switch month (NO clickable month pill!)
            TabView(selection: $monthOffset) {
                ForEach(-6...0, id: \.self) { off in
                    calendarMonthGrid(calData.days, todayISO: dash.today)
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
                    Task { await store.refreshDashboard() }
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

    private func calendarMonthGrid(_ days: [DayItemDTO], todayISO: String) -> some View {
        let firstWeekdayPad: Int = {
            guard let first = days.first, let d = AppFormatters.parseISO(first.date) else { return 0 }
            let wd = Calendar.current.component(.weekday, from: d) // 1=Sun, 2=Mon...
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
                        sheetDay = day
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

    // MARK: - Card 3: 体重趋势 & BMI

    private func weightTrendCard(_ dash: DashboardDTO) -> some View {
        let w = dash.weights
        let scrubbedW = w.series.first { $0.date == selectedWeightDate }

        return VStack(spacing: 10) {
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
                }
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
                                        guard let plotFrame = proxy.plotFrame else { return }
                                        let x = value.location.x - geo[plotFrame].origin.x
                                        guard x >= 0, x <= proxy.plotSize.width else { return }
                                        let idx = min(w.series.count - 1, max(0, Int((x / proxy.plotSize.width) * CGFloat(w.series.count))))
                                        let d = w.series[idx].date
                                        if d != selectedWeightDate {
                                            selectedWeightDate = d
                                            haptic.impactOccurred()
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

    // MARK: - Helpers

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

    private func periodLabel(_ p: PeriodOverviewDTO) -> String {
        guard let d1 = AppFormatters.parseISO(p.start), let d2 = AppFormatters.parseISO(p.end) else {
            return "\(p.start) ~ \(p.end)"
        }
        return "\(AppFormatters.monthDayShort.string(from: d1)) – \(AppFormatters.monthDayShort.string(from: d2))"
    }

    private func shortBarLabel(_ iso: String, scope: String) -> String {
        guard let d = AppFormatters.parseISO(iso) else { return iso }
        if scope == "month" { return "\(Calendar.current.component(.day, from: d))" }
        let names = ["日", "一", "二", "三", "四", "五", "六"]
        let idx = Calendar.current.component(.weekday, from: d) - 1
        return "周\(names[max(0, min(6, idx))])"
    }
}
