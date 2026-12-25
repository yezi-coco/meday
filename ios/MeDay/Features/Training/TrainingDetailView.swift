import Charts
import SwiftUI

struct TrainingDetailView: View {
    @EnvironmentObject var store: SyncStore
    @Environment(\.dismiss) private var dismiss
    let workout: WorkoutDTO

    @State private var isLoading = false

    private var detailResp: WorkoutDetailResponseDTO? {
        store.workoutDetails[workout.id]
    }

    private var detail: WorkoutDetailPayloadDTO? {
        detailResp?.detail
    }

    var body: some View {
        ZStack(alignment: .top) {
            Palette.canvas.ignoresSafeArea()

            ScrollView(showsIndicators: false) {
                VStack(spacing: 14) {
                    // Top bar: '<' back + centered title (NO trailing refresh button; pull-to-refresh reloads)
                    FloatingTopBar(
                        title: "训练详情",
                        leadingIcon: "chevron.left",
                        leadingAction: { dismiss() }
                    )

                    headerSummaryCard
                    sideBySideMetricsRow

                    HStack {
                        Text("分析")
                            .font(.app(20, weight: .bold))
                            .foregroundColor(Palette.textPrimary)
                        Spacer()
                    }
                    .padding(.horizontal, 2)
                    .padding(.top, 2)

                    if let hr = detail?.hr, !hr.isEmpty {
                        heartRateChartCard(hr: hr, step: detail?.hrStep ?? 15)
                    }

                    if let splits = detail?.kmSplits, !splits.isEmpty {
                        kmSplitsCard(splits)
                    }

                    if isLoading && detail == nil {
                        ProgressView("正在拉取手表明细…")
                            .font(.app(12))
                            .foregroundColor(Palette.textSecondary)
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 32)
                            .whiteCard()
                    }
                }
                .padding(.horizontal, 16)
                .padding(.top, 4)
                .padding(.bottom, 32)
            }
            .refreshable {
                await store.loadWorkoutDetail(id: workout.id, force: true)
            }
        }
        .toolbar(.hidden, for: .navigationBar)
        .task {
            if store.workoutDetails[workout.id] == nil {
                isLoading = true
                await store.loadWorkoutDetail(id: workout.id, force: false)
                isLoading = false
            }
        }
    }

    private var headerSummaryCard: some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(alignment: .top) {
                VStack(alignment: .leading, spacing: 2) {
                    HStack(alignment: .firstTextBaseline, spacing: 4) {
                        if workout.distanceKm > 0.05 {
                            Text(String(format: "%.2f", workout.distanceKm))
                                .font(.num(32, weight: .bold))
                                .foregroundColor(Palette.textPrimary)
                            Text("km")
                                .font(.app(13))
                                .foregroundColor(Palette.textTertiary)
                        } else {
                            Text(AppFormatters.formatDuration(workout.durationSeconds))
                                .font(.num(32, weight: .bold))
                                .foregroundColor(Palette.textPrimary)
                        }
                    }
                    Text(timeSubtitle)
                        .font(.num(12))
                        .foregroundColor(Palette.textSecondary)
                }
                Spacer()
                Text(workoutTypeLabel)
                    .font(.app(11, weight: .semibold))
                    .foregroundColor(Palette.blue)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 4)
                    .background(Capsule().fill(Palette.blueBg))
            }

            // Monochrome outline icons (color reserved for semantic data)
            VStack(alignment: .leading, spacing: 6) {
                HStack(spacing: 7) {
                    Image(systemName: "mappin.and.ellipse")
                        .font(.system(size: 13))
                        .foregroundColor(Palette.textSecondary)
                    Text(workout.title)
                        .font(.app(12.5, weight: .semibold))
                        .foregroundColor(Palette.textPrimary)
                }
                HStack(spacing: 7) {
                    Image(systemName: "applewatch")
                        .font(.system(size: 13))
                        .foregroundColor(Palette.textSecondary)
                    let temp = detail?.summary.tempC ?? 0
                    Text(temp != 0 ? "Garmin Forerunner 965 · \(Int(temp.rounded()))℃ · 手表实测" : "Garmin Forerunner 965 · 手表实测")
                        .font(.app(12.5))
                        .foregroundColor(Palette.textSecondary)
                }
            }
            .padding(.top, 2)
        }
        .whiteCard(padding: 16, radius: 20)
    }

    private var sideBySideMetricsRow: some View {
        let load = detail?.summary.load ?? workout.trainingLoad
        let recovery = detail?.summary.recoveryScore ?? 78
        let zones = detail?.zones ?? []
        let avgHr = detail?.summary.avgHr ?? workout.avgHr
        let movingS = detail?.summary.movingS ?? workout.movingSeconds
        let fastest = detail?.kmSplits.map(\.seconds).min() ?? 0

        return HStack(spacing: 12) {
            // Left Card: 训练负荷
            VStack(alignment: .leading, spacing: 10) {
                Text("训练负荷")
                    .font(.app(12.5, weight: .semibold))
                    .foregroundColor(Palette.greenDeep)
                HStack(alignment: .firstTextBaseline, spacing: 3) {
                    Text(AppFormatters.int(load))
                        .font(.num(26, weight: .bold))
                        .foregroundColor(Palette.textPrimary)
                    Text("有氧负荷")
                        .font(.app(10.5))
                        .foregroundColor(Palette.textTertiary)
                }
                HStack(spacing: 9) {
                    ZStack {
                        Circle().stroke(Color(hex: 0xEFEFF4), lineWidth: 5.5)
                        Circle()
                            .trim(from: 0, to: CGFloat(min(max(Double(recovery) / 100.0, 0), 1)))
                            .stroke(Palette.teal, style: StrokeStyle(lineWidth: 5.5, lineCap: .round))
                            .rotationEffect(.degrees(-90))
                        Text("\(recovery)")
                            .font(.num(14, weight: .bold))
                            .foregroundColor(Palette.textPrimary)
                    }
                    .frame(width: 52, height: 52)
                    VStack(alignment: .leading, spacing: 1) {
                        Text("恢复分").font(.app(11, weight: .semibold)).foregroundColor(Palette.textPrimary)
                        Text(recovery >= 75 ? "明日可中等" : "建议轻松").font(.app(9.5)).foregroundColor(Palette.textTertiary)
                    }
                }
                Divider().overlay(Palette.divider)
                kvRow("强度等级", String(format: "%.1f / 5.0", detail?.summary.te ?? 0))
                kvRow("ACWR", store.workoutsResponse?.weekSummary.acwr?.value.map { String(format: "%.2f", $0) } ?? "—", valueColor: Palette.blue)
                kvRow("热量消耗", "\(AppFormatters.int(workout.kcal)) kcal", valueColor: Palette.greenDeep)
            }
            .whiteCard(padding: 14, radius: 20)
            .frame(maxWidth: .infinity)

            // Right Card: 平均配速 + Color-matched Z2-Z5 legend dots
            VStack(alignment: .leading, spacing: 10) {
                Text("平均配速")
                    .font(.app(12.5, weight: .semibold))
                    .foregroundColor(Palette.blue)
                HStack(alignment: .firstTextBaseline, spacing: 3) {
                    Text(AppFormatters.formatPace(workout.avgPaceSecKm))
                        .font(.num(26, weight: .bold))
                        .foregroundColor(Palette.textPrimary)
                    Text("/km")
                        .font(.app(10.5))
                        .foregroundColor(Palette.textTertiary)
                }

                // 5-segment HR zone bar
                if !zones.isEmpty {
                    GeometryReader { geo in
                        let gap: CGFloat = 2
                        let usable = max(0, geo.size.width - gap * CGFloat(max(0, zones.count - 1)))
                        let totalPct = max(1, zones.reduce(0) { $0 + $1.pct })
                        HStack(spacing: gap) {
                            ForEach(zones) { z in
                                Capsule()
                                    .fill(Palette.hrZoneColor(zone: z.zone))
                                    .frame(width: max(4, usable * CGFloat(z.pct) / CGFloat(totalPct)))
                            }
                        }
                    }
                    .frame(height: 6)

                    LazyVGrid(columns: [GridItem(.flexible()), GridItem(.flexible())], alignment: .leading, spacing: 4) {
                        ForEach(zones.filter { $0.zone >= 2 }) { z in
                            HStack(spacing: 4) {
                                Circle()
                                    .fill(Palette.hrZoneColor(zone: z.zone))
                                    .frame(width: 5.5, height: 5.5)
                                Text("Z\(z.zone)")
                                    .font(.num(9.5))
                                    .foregroundColor(Palette.textSecondary)
                                Text("\(z.pct)%")
                                    .font(.num(9.5, weight: .bold))
                                    .foregroundColor(Palette.textPrimary)
                            }
                        }
                    }
                } else {
                    Color.clear.frame(height: 44)
                }

                Divider().overlay(Palette.divider)
                kvRow("最快配速", fastest > 0 ? AppFormatters.formatPace(fastest) : "—")
                kvRow("平均心率", avgHr > 0 ? "\(avgHr) bpm" : "—")
                kvRow("移动时长", AppFormatters.formatDuration(movingS))
            }
            .whiteCard(padding: 14, radius: 20)
            .frame(maxWidth: .infinity)
        }
    }

    private func heartRateChartCard(hr: [Int], step: Int) -> some View {
        let peak = hr.max() ?? 0
        let minHr = max(60, (hr.min() ?? 90) - 10)
        let maxHr = max(peak + 8, 175)

        return VStack(alignment: .leading, spacing: 8) {
            HStack {
                AccentBarHeading(title: "心率", color: Palette.blue)
                Spacer()
                Text("峰值 \(peak) bpm")
                    .font(.num(11))
                    .foregroundColor(Palette.textSecondary)
            }

            Chart {
                ForEach(Array(hr.enumerated()), id: \.offset) { idx, bpm in
                    AreaMark(
                        x: .value("时间", idx * step),
                        yStart: .value("底", minHr),
                        yEnd: .value("心率", bpm)
                    )
                    .foregroundStyle(
                        LinearGradient(
                            colors: [Palette.blue.opacity(0.24), Palette.blue.opacity(0.03)],
                            startPoint: .top,
                            endPoint: .bottom
                        )
                    )
                    LineMark(
                        x: .value("时间", idx * step),
                        y: .value("心率", bpm)
                    )
                    .foregroundStyle(Palette.blue)
                    .lineStyle(StrokeStyle(lineWidth: 2.2, lineCap: .round))
                }
            }
            .chartYScale(domain: minHr...maxHr)
            .chartXAxis(.hidden)
            .frame(height: 132)
        }
        .whiteCard(padding: 16, radius: 20)
    }

    private func kmSplitsCard(_ splits: [KmSplitDTO]) -> some View {
        let slowest = splits.map(\.seconds).max() ?? 1
        let fastest = splits.map(\.seconds).min() ?? 1
        let span = max(1, slowest - fastest)

        return VStack(alignment: .leading, spacing: 8) {
            HStack {
                AccentBarHeading(title: "每公里配速", color: Palette.teal)
                Spacer()
                Text("越长越快")
                    .font(.app(10.5))
                    .foregroundColor(Palette.textTertiary)
            }

            ForEach(splits) { sp in
                let isFastest = (sp.seconds == fastest)
                let fraction = 0.34 + 0.66 * Double(slowest - sp.seconds) / Double(span)
                HStack(spacing: 8) {
                    Text("km\(sp.km)")
                        .font(.num(10.5))
                        .foregroundColor(Palette.textTertiary)
                        .frame(width: 32, alignment: .leading)
                    GeometryReader { geo in
                        Capsule()
                            .fill(isFastest ? Palette.blue : Palette.teal.opacity(0.44))
                            .frame(width: geo.size.width * CGFloat(fraction), height: 7.5)
                            .frame(maxHeight: .infinity, alignment: .center)
                    }
                    .frame(height: 10)
                    Text(AppFormatters.formatPace(sp.seconds))
                        .font(.num(11, weight: isFastest ? .bold : .medium))
                        .foregroundColor(isFastest ? Palette.blue : Palette.textPrimary)
                        .frame(width: 40, alignment: .trailing)
                }
            }
        }
        .whiteCard(padding: 16, radius: 20)
    }

    private func kvRow(_ key: String, _ value: String, valueColor: Color = Palette.textPrimary) -> some View {
        HStack {
            Text(key).font(.app(10.5)).foregroundColor(Palette.textSecondary)
            Spacer()
            Text(value).font(.num(10.5, weight: .bold)).foregroundColor(valueColor)
        }
    }

    private var workoutTypeLabel: String {
        switch workout.workoutType {
        case 0: return "跑步"
        case 1: return "力量"
        case 2: return "骑行"
        case 3: return "游泳"
        case 4: return "步行"
        default:
            let trimmed = workout.title.trimmingCharacters(in: .whitespacesAndNewlines)
            return trimmed.isEmpty ? "训练" : trimmed
        }
    }

    private var timeSubtitle: String {
        guard let start = AppFormatters.parseTimestamp(workout.startedAt) else { return String(workout.startedAt.prefix(16)) }
        let end = start.addingTimeInterval(TimeInterval(workout.durationSeconds))
        return "\(AppFormatters.monthDay.string(from: start)) \(AppFormatters.hhmm.string(from: start)) – \(AppFormatters.hhmm.string(from: end)) · \(AppFormatters.formatDuration(workout.durationSeconds))"
    }
}
