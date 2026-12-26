import SwiftUI
import UIKit

struct TodayView: View {
    @EnvironmentObject var store: SyncStore
    @EnvironmentObject var appState: AppState
    @State private var showDatePicker = false
    @State private var scrolledDayOffset: Int? = 0
    @State private var lastCommittedDayOffset: Int = 0
    @State private var daySettleTask: Task<Void, Never>?

    private let dayOffsets: [Int] = Array(-60...7)

    private let mealOrder: [(code: String, label: String, icon: String)] = [
        ("breakfast", "早餐", "sunrise.fill"),
        ("lunch", "午餐", "sun.max.fill"),
        ("afternoonTea", "下午茶", "cup.and.saucer.fill"),
        ("dinner", "晚餐", "moon.stars.fill"),
    ]

    var body: some View {
        NavigationStack {
            ZStack(alignment: .top) {
                Palette.canvas.ignoresSafeArea()

                ScrollViewReader { proxy in
                    ScrollView(showsIndicators: false) {
                        VStack(spacing: 14) {
                            Color.clear.frame(height: 1).id("todayTop")

                            FloatingTopBar(
                                title: "今日",
                                leadingIcon: "calendar",
                                leadingAction: { showDatePicker = true }
                            )
                            .padding(.horizontal, 16)

                            if store.isUnauthorized {
                                unauthorizedBanner
                                    .padding(.horizontal, 16)
                            }

                            if let dash = store.dashboard {
                                let activeDash = store.cachedDashboard(for: store.viewedDate) ?? dash

                                // Native 120fps horizontal peeking carousel (Scheme B2 - 20%)
                                ScrollView(.horizontal, showsIndicators: false) {
                                    LazyHStack(spacing: 12) {
                                        ForEach(dayOffsets, id: \.self) { off in
                                            let pageDate = dateForOffset(off)
                                            let pageDash = store.cachedDashboard(for: pageDate)
                                            todayGoalCard(date: pageDate, dash: pageDash, fallbackTarget: dash.target)
                                                .containerRelativeFrame(.horizontal)
                                                .focusCarouselTransition()
                                                .id(off)
                                        }
                                    }
                                    .scrollTargetLayout()
                                }
                                .contentMargins(.horizontal, 16, for: .scrollContent)
                                .scrollTargetBehavior(.viewAligned(limitBehavior: .always))
                                .scrollPosition(id: $scrolledDayOffset)
                                .scrollClipDisabled()
                                .onHorizontalScrollIdle {
                                    commitDayOffset()
                                }
                                .onAppear {
                                    let initialOff = offsetForDate(store.viewedDate)
                                    scrolledDayOffset = initialOff
                                    lastCommittedDayOffset = initialOff
                                    store.prefetchAdjacentDays(around: store.viewedDate)
                                }
                                .onChange(of: scrolledDayOffset) { _, _ in
                                    if #unavailable(iOS 18.0) {
                                        daySettleTask?.cancel()
                                        daySettleTask = Task {
                                            try? await Task.sleep(nanoseconds: 180_000_000)
                                            guard !Task.isCancelled else { return }
                                            commitDayOffset()
                                        }
                                    }
                                }
                                .onChange(of: store.viewedDate) { _, newDate in
                                    let targetOff = offsetForDate(newDate)
                                    lastCommittedDayOffset = targetOff
                                    if scrolledDayOffset != targetOff {
                                        withAnimation(.spring(response: 0.36, dampingFraction: 0.86)) {
                                            scrolledDayOffset = targetOff
                                        }
                                    }
                                }

                                // Chronological persistent meal slots (Scheme C smooth in-place accordion fold)
                                let mealAnimKey = activeDash.viewedDate + "|" + mealOrder.map { slot in
                                    if let m = activeDash.meals.first(where: { $0.type == slot.code }) {
                                        return "\(slot.code):\(m.foods.count):\(Int(m.kcal.rounded()))"
                                    }
                                    return "\(slot.code):0"
                                }.joined(separator: ",")

                                VStack(spacing: 14) {
                                    ForEach(mealOrder, id: \.code) { slot in
                                        MealSlotCardView(
                                            typeCode: slot.code,
                                            label: slot.label,
                                            iconName: slot.icon,
                                            meal: activeDash.meals.first(where: { $0.type == slot.code })
                                        )
                                    }
                                }
                                .padding(.horizontal, 16)
                                .animation(.spring(response: 0.38, dampingFraction: 0.86), value: mealAnimKey)
                            } else {
                                emptyPlaceholder
                                    .padding(.horizontal, 16)
                            }
                        }
                        .padding(.top, 4)
                        .padding(.bottom, Palette.scrollBottomInset)
                    }
                    .refreshable {
                        await store.refreshAll()
                    }
                    .onChange(of: appState.scrollToTopToken[.today] ?? 0) { _, _ in
                        withAnimation { proxy.scrollTo("todayTop", anchor: .top) }
                    }
                }
            }
            .toolbar(.hidden, for: .navigationBar)
        }
        .sheet(isPresented: $showDatePicker) {
            datePickerSheet
        }
    }

    private func todayGoalCard(date: Date, dash: DashboardDTO?, fallbackTarget: TargetDTO) -> some View {
        let target = dash?.target ?? fallbackTarget
        let intake = dash?.day.intakeKcal ?? 0
        let heatState = dash?.day.heatState ?? "good"
        let macros = dash?.day.macrosG ?? MacroGramsDTO(carb: 0, protein: 0, fat: 0)
        let meals = dash?.meals ?? []
        let isToday = Calendar.current.isDateInToday(date)

        return VStack(spacing: 12) {
            SemiArcGauge(
                intake: intake,
                target: target.kcal,
                heatState: heatState
            )
            .padding(.top, 14)

            // 3 equal #F3F4F6 macro sub-cards (clean rings, NO redundant micro-bars)
            HStack(spacing: 8) {
                macroSubCard(
                    title: "碳水",
                    actual: macros.carb,
                    target: target.carbG,
                    color: Palette.green,
                    inkColor: Palette.greenDeep,
                    segments: segments(from: meals, keyPath: \.carbG)
                )
                macroSubCard(
                    title: "蛋白质",
                    actual: macros.protein,
                    target: target.proteinG,
                    color: Palette.red,
                    inkColor: Palette.redDeep,
                    segments: segments(from: meals, keyPath: \.proteinG)
                )
                macroSubCard(
                    title: "脂肪",
                    actual: macros.fat,
                    target: target.fatG,
                    color: Palette.amber,
                    inkColor: Palette.amberDeep,
                    segments: segments(from: meals, keyPath: \.fatG)
                )
            }
        }
        .opacity(dash == nil ? 0.55 : 1.0)
        .overlay(alignment: .top) {
            // Fixed overlay header: 0pt height delta between today and non-today
            HStack {
                Text(AppFormatters.monthDayWeekdayShort(date))
                    .font(.app(13.5, weight: .bold))
                    .foregroundColor(Palette.textPrimary)
                Spacer()
                Button {
                    Haptics.impact()
                    withAnimation(.spring(response: 0.36, dampingFraction: 0.86)) {
                        scrolledDayOffset = 0
                    }
                } label: {
                    Text("回到今天")
                        .font(.app(11, weight: .semibold))
                        .foregroundColor(Palette.blue)
                        .padding(.horizontal, 10)
                        .padding(.vertical, 5)
                        .background(Capsule().fill(Palette.blueBg))
                }
                .buttonStyle(.plain)
            }
            .opacity(isToday ? 0 : 1)
            .allowsHitTesting(!isToday)
        }
        .whiteCard(padding: 16, radius: 20)
    }

    private func macroSubCard(
        title: String,
        actual: Double,
        target: Double,
        color: Color,
        inkColor: Color,
        segments: [MealRingSegment]
    ) -> some View {
        let pct = target > 0 ? Int(((actual / target) * 100).rounded()) : 0
        let isOver = target > 0 && actual > target * 1.01

        return VStack(alignment: .leading, spacing: 5) {
            HStack(alignment: .firstTextBaseline) {
                Text(title)
                    .font(.app(11, weight: .semibold))
                    .foregroundColor(Palette.textPrimary)
                Spacer()
                Text("\(pct)%")
                    .font(.num(11, weight: .bold))
                    .foregroundColor(isOver ? Palette.redDeep : inkColor)
            }
            Text("\(Int(actual.rounded())) / \(Int(target.rounded()))g")
                .font(.num(9.8))
                .foregroundColor(isOver ? Palette.redDeep : Palette.textSecondary)
                .lineLimit(1)
                .minimumScaleFactor(0.8)
                .padding(.bottom, 2)

            MacroSegmentRing(
                segments: segments,
                totalGrams: actual,
                color: color,
                inkColor: inkColor,
                size: 74
            )
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 11)
        .frame(maxWidth: .infinity)
        .background(
            RoundedRectangle(cornerRadius: 14, style: .continuous)
                .fill(Palette.metricBg)
        )
    }

    private func segments(from meals: [MealDTO], keyPath: KeyPath<MealDTO, Double>) -> [MealRingSegment] {
        let opacityMap: [String: Double] = [
            "breakfast": 1.0,
            "lunch": 0.72,
            "afternoonTea": 0.28,
            "dinner": 0.46,
        ]
        let shortMap: [String: String] = [
            "breakfast": "早",
            "lunch": "午",
            "afternoonTea": "茶",
            "dinner": "晚",
        ]
        return meals.compactMap { m in
            let g = m[keyPath: keyPath]
            guard g > 0.1 else { return nil }
            return MealRingSegment(
                id: m.type,
                label: shortMap[m.type] ?? m.label,
                grams: g,
                opacity: opacityMap[m.type] ?? 0.6
            )
        }
    }

    private func commitDayOffset() {
        guard let targetOff = scrolledDayOffset else { return }
        guard targetOff != lastCommittedDayOffset else { return }
        lastCommittedDayOffset = targetOff
        let target = dateForOffset(targetOff)
        Haptics.impact()
        store.viewedDate = target
        store.scheduleRefreshToday()
        store.prefetchAdjacentDays(around: target)
    }

    private func dateForOffset(_ off: Int) -> Date {
        let cal = Calendar.current
        let today = cal.startOfDay(for: Date())
        return cal.date(byAdding: .day, value: off, to: today) ?? today
    }

    private func offsetForDate(_ date: Date) -> Int {
        let cal = Calendar.current
        let today = cal.startOfDay(for: Date())
        let target = cal.startOfDay(for: date)
        let days = cal.dateComponents([.day], from: today, to: target).day ?? 0
        return max(-60, min(7, days))
    }

    private var datePickerSheet: some View {
        NavigationStack {
            VStack(spacing: 16) {
                let cal = Calendar.current
                let today = cal.startOfDay(for: Date())
                DatePicker(
                    "选择日期",
                    selection: Binding(
                        get: { store.viewedDate },
                        set: { newVal in
                            let target = cal.startOfDay(for: newVal)
                            showDatePicker = false
                            let off = offsetForDate(target)
                            store.viewedDate = target
                            store.scheduleRefreshToday()
                            store.prefetchAdjacentDays(around: target)
                            withAnimation(.spring(response: 0.36, dampingFraction: 0.86)) {
                                scrolledDayOffset = off
                            }
                        }
                    ),
                    in: cal.date(byAdding: .day, value: -60, to: today)!...cal.date(byAdding: .day, value: 7, to: today)!,
                    displayedComponents: [.date]
                )
                .datePickerStyle(.graphical)
                .padding()

                Button("回到今天") {
                    showDatePicker = false
                    withAnimation(.spring(response: 0.36, dampingFraction: 0.86)) {
                        scrolledDayOffset = 0
                    }
                }
                .font(.app(14, weight: .semibold))
                .foregroundColor(Palette.blue)
                Spacer()
            }
            .navigationTitle("选择日期")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("关闭") { showDatePicker = false }
                }
            }
        }
        .presentationDetents([.medium])
    }

    private var unauthorizedBanner: some View {
        Button {
            appState.selectedTab = .settings
        } label: {
            HStack(spacing: 8) {
                Image(systemName: "exclamationmark.triangle.fill").foregroundColor(Palette.amberDeep)
                Text("Token 已失效，点此前往「设置」更新")
                    .font(.app(12.5, weight: .semibold))
                    .foregroundColor(Palette.textPrimary)
                Spacer()
                Image(systemName: "chevron.right").font(.system(size: 11)).foregroundColor(Palette.textTertiary)
            }
            .padding(12)
            .background(RoundedRectangle(cornerRadius: 14).fill(Palette.amberBg))
        }
        .buttonStyle(.plain)
    }

    private var emptyPlaceholder: some View {
        VStack(spacing: 12) {
            Image(systemName: "tray")
                .font(.system(size: 30))
                .foregroundColor(Palette.textTertiary)
            Text(store.isConfigured ? "暂无数据，下拉刷新试试" : "尚未连接 MeDay 后端")
                .font(.app(14, weight: .medium))
                .foregroundColor(Palette.textSecondary)
            if !store.isConfigured {
                Button("立即配置") { appState.showOnboarding = true }
                    .font(.app(13.5, weight: .semibold))
                    .foregroundColor(.white)
                    .padding(.horizontal, 18)
                    .padding(.vertical, 9)
                    .background(Capsule().fill(Palette.blue))
            }
        }
        .frame(maxWidth: .infinity)
        .padding(.vertical, 48)
        .whiteCard()
    }
}
