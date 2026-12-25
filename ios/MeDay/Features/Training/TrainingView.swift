import Charts
import SwiftUI

struct TrainingView: View {
    @EnvironmentObject var store: SyncStore
    @EnvironmentObject var appState: AppState
    @State private var selectedWorkoutId: Int?

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView(showsIndicators: false) {
                    VStack(spacing: 14) {
                        Color.clear.frame(height: 1).id("trainingTop")

                        // Minimal centered header (NO refresh button)
                        FloatingTopBar(title: "训练")

                        if let resp = store.workoutsResponse {
                            weekSummaryCard(resp.weekSummary, lastSync: store.dashboard?.garmin.lastSyncAt)

                            if !resp.items.isEmpty {
                                workoutBarChartCard(Array(resp.items.prefix(8).reversed()))

                                HStack {
                                    Text("最近训练")
                                        .font(.app(20, weight: .bold))
                                        .foregroundColor(Palette.textPrimary)
                                    Spacer()
                                }
                                .padding(.horizontal, 2)
                                .padding(.top, 4)

                                ForEach(resp.items) { workout in
                                    NavigationLink {
                                        TrainingDetailView(workout: workout)
                                    } label: {
                                        workoutCard(workout)
                                    }
                                    .buttonStyle(.plain)
                                }
                            } else {
                                emptyCard("暂无训练记录，完成 Garmin 同步后展示")
                            }
                        } else {
                            emptyCard(store.isConfigured ? "加载中，下拉可刷新" : "请先在「设置」中连接后端")
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 4)
                    .padding(.bottom, 102)
                }
                .background(Palette.canvas.ignoresSafeArea())
                .refreshable {
                    await store.refreshWorkouts()
                }
                .onChange(of: appState.scrollToTopToken[.training] ?? 0) { _, _ in
                    withAnimation { proxy.scrollTo("trainingTop", anchor: .top) }
                }
            }
            .toolbar(.hidden, for: .navigationBar)
        }
    }

    private func weekSummaryCard(_ s: WorkoutWeekSummaryDTO, lastSync: String?) -> some View {
        VStack(spacing: 14) {
            HStack {
                Text("本周训练")
                    .font(.app(15.5, weight: .bold))
                    .foregroundColor(Palette.textPrimary)
                Spacer()
                if let lastSync, let dt = AppFormatters.parseTimestamp(lastSync) {
                    Text("Garmin · \(AppFormatters.hhmm.string(from: dt))")
                        .font(.app(11))
                        .foregroundColor(Palette.textTertiary)
                } else {
                    Text("Garmin")
                        .font(.app(11))
                        .foregroundColor(Palette.textTertiary)
                }
            }

            HStack(spacing: 12) {
                AccentMetricColumn(
                    accentColor: Palette.orange,
                    value: AppFormatters.int(s.totalKcal),
                    unit: "kcal",
                    label: "总消耗"
                )
                AccentMetricColumn(
                    accentColor: Palette.blue,
                    value: AppFormatters.formatDuration(s.totalDurationSeconds),
                    label: "总时长"
                )
            }

            MetricGridStrip(items: [
                MetricCellItem(iconName: "figure.run", iconColor: Palette.blue, value: "\(s.count) 次", label: "训练数"),
                MetricCellItem(iconName: "point.topleft.down.curvedto.point.bottomright.up", iconColor: Palette.teal, value: String(format: "%.1f km", s.totalDistanceKm), label: "跑量"),
                MetricCellItem(iconName: "heart.fill", iconColor: Palette.red, value: s.avgHr > 0 ? "\(s.avgHr)" : "—", label: "均心率"),
                MetricCellItem(
                    iconName: "bolt.fill",
                    iconColor: Palette.green,
                    value: s.acwr?.value.map { String(format: "%.2f", $0) } ?? "—",
                    label: "ACWR"
                ),
            ])
        }
        .whiteCard(padding: 16, radius: 20)
    }

    private func workoutBarChartCard(_ recent: [WorkoutDTO]) -> some View {
        let highlighted = recent.first(where: { $0.id == selectedWorkoutId }) ?? recent.max(by: { $0.kcal < $1.kcal })

        return VStack(spacing: 10) {
            HStack {
                AccentBarHeading(title: "各类训练消耗", color: Palette.blue)
                Spacer()
                if let h = highlighted {
                    Text("\(h.title) · \(AppFormatters.int(h.kcal)) kcal")
                        .font(.app(10.5, weight: .semibold))
                        .foregroundColor(Palette.blue)
                        .padding(.horizontal, 8)
                        .padding(.vertical, 3)
                        .background(Capsule().fill(Palette.blueBg))
                        .lineLimit(1)
                }
            }

            Chart(recent) { w in
                let isAct = (w.id == highlighted?.id)
                BarMark(
                    x: .value("日期", shortDate(w.startedAt)),
                    y: .value("消耗", w.kcal),
                    width: .fixed(22)
                )
                .foregroundStyle(isAct ? Palette.blue : Palette.blue.opacity(0.32))
                .cornerRadius(5)
                .annotation(position: .top) {
                    Text(AppFormatters.int(w.kcal))
                        .font(.num(9, weight: .semibold))
                        .foregroundColor(isAct ? Palette.blue : Palette.textTertiary)
                }
            }
            .chartYAxis(.hidden)
            .chartXAxis {
                AxisMarks { _ in
                    AxisValueLabel()
                        .font(.num(9.2))
                        .foregroundStyle(Palette.textTertiary)
                }
            }
            .frame(height: 150)
        }
        .whiteCard(padding: 16, radius: 20)
    }

    private func workoutCard(_ w: WorkoutDTO) -> some View {
        let meta = workoutStyle(w)
        // Adaptive metrics: non-distance workouts (e.g. strength) show duration/avgHR/load/kcal (NO dead '—'!)
        let cells: [MetricCellItem] = w.distanceKm > 0.05
            ? [
                MetricCellItem(iconName: "point.topleft.down.curvedto.point.bottomright.up", iconColor: Palette.blue, value: String(format: "%.2f km", w.distanceKm), label: "距离"),
                MetricCellItem(iconName: "clock.fill", iconColor: Palette.teal, value: AppFormatters.formatDuration(w.durationSeconds), label: "时长"),
                MetricCellItem(iconName: "speedometer", iconColor: Palette.indigo, value: AppFormatters.formatPace(w.avgPaceSecKm), label: "配速"),
                MetricCellItem(iconName: "flame.fill", iconColor: Palette.amber, value: "\(AppFormatters.int(w.kcal)) kcal", label: "消耗"),
            ]
            : [
                MetricCellItem(iconName: "clock.fill", iconColor: Palette.teal, value: AppFormatters.formatDuration(w.durationSeconds), label: "时长"),
                MetricCellItem(iconName: "heart.fill", iconColor: Palette.red, value: w.avgHr > 0 ? "\(w.avgHr) bpm" : "—", label: "均心率"),
                MetricCellItem(iconName: "bolt.fill", iconColor: Palette.indigo, value: w.trainingLoad > 0 ? AppFormatters.int(w.trainingLoad) : "—", label: "负荷"),
                MetricCellItem(iconName: "flame.fill", iconColor: Palette.amber, value: "\(AppFormatters.int(w.kcal)) kcal", label: "消耗"),
            ]

        return VStack(spacing: 11) {
            HStack {
                HStack(spacing: 10) {
                    Image(systemName: meta.icon)
                        .font(.system(size: 14, weight: .semibold))
                        .foregroundColor(.white)
                        .frame(width: 32, height: 32)
                        .background(Circle().fill(meta.color))

                    VStack(alignment: .leading, spacing: 2) {
                        HStack(spacing: 6) {
                            Text(w.title)
                                .font(.app(14.5, weight: .bold))
                                .foregroundColor(Palette.textPrimary)
                            Text(meta.badge)
                                .font(.app(9.5, weight: .semibold))
                                .foregroundColor(meta.badgeFg)
                                .padding(.horizontal, 7)
                                .padding(.vertical, 2)
                                .background(Capsule().fill(meta.badgeBg))
                        }
                        Text(formatTimeRange(w))
                            .font(.num(10.5))
                            .foregroundColor(Palette.textTertiary)
                    }
                }
                Spacer()
                Image(systemName: "chevron.right")
                    .font(.system(size: 12, weight: .semibold))
                    .foregroundColor(Palette.missing)
            }

            MetricGridStrip(items: cells)
        }
        .whiteCard(padding: 16, radius: 20)
    }

    private func workoutStyle(_ w: WorkoutDTO) -> (icon: String, color: Color, badge: String, badgeBg: Color, badgeFg: Color) {
        switch w.workoutType {
        case 0:
            if w.teLabel.contains("RECOVERY") {
                return ("figure.run", Palette.blue, "恢复跑", Palette.amberBg, Palette.amberDeep)
            }
            return ("figure.run", Palette.teal, "有氧优质", Palette.greenBg, Palette.greenDeep)
        case 1:
            return ("dumbbell.fill", Palette.indigo, "力量训练", Palette.blueBg, Palette.blue)
        case 2:
            return ("figure.outdoor.cycle", Palette.sky, "骑行", Palette.blueBg, Palette.blue)
        case 3:
            return ("figure.pool.swim", Palette.cyan, "游泳", Palette.blueBg, Palette.blue)
        case 4:
            return ("figure.walk", Palette.green, "步行", Palette.greenBg, Palette.greenDeep)
        default:
            return ("flame.fill", Palette.orange, "训练", Palette.amberBg, Palette.amberDeep)
        }
    }

    private func shortDate(_ iso: String) -> String {
        if let d = AppFormatters.parseISO(iso) {
            return AppFormatters.monthDayShort.string(from: d)
        }
        return String(iso.prefix(10))
    }

    private func formatTimeRange(_ w: WorkoutDTO) -> String {
        guard let start = AppFormatters.parseTimestamp(w.startedAt) else { return String(w.startedAt.prefix(16)) }
        let end = start.addingTimeInterval(TimeInterval(w.durationSeconds))
        return "\(AppFormatters.monthDay.string(from: start)) · \(AppFormatters.hhmm.string(from: start)) – \(AppFormatters.hhmm.string(from: end))"
    }

    private func emptyCard(_ message: String) -> some View {
        VStack(spacing: 10) {
            Image(systemName: "figure.run")
                .font(.system(size: 28))
                .foregroundColor(Palette.textTertiary)
            Text(message)
                .font(.app(13.5))
                .foregroundColor(Palette.textSecondary)
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 48)
        .whiteCard()
    }
}
