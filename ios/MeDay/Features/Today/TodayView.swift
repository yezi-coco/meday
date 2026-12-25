import SwiftUI

struct TodayView: View {
    @EnvironmentObject var store: SyncStore
    @EnvironmentObject var appState: AppState
    @State private var showDatePicker = false

    private let mealOrder: [(code: String, label: String, icon: String)] = [
        ("breakfast", "早餐", "sunrise.fill"),
        ("lunch", "午餐", "sun.max.fill"),
        ("afternoonTea", "下午茶", "cup.and.saucer.fill"),
        ("dinner", "晚餐", "moon.stars.fill"),
    ]

    var body: some View {
        NavigationStack {
            ScrollViewReader { proxy in
                ScrollView(showsIndicators: false) {
                    VStack(spacing: 14) {
                        Color.clear.frame(height: 1).id("todayTop")

                        FloatingTopBar(
                            title: "今日",
                            leadingIcon: "calendar",
                            leadingAction: { showDatePicker = true }
                        )

                        if store.isUnauthorized {
                            unauthorizedBanner
                        }

                        if let dash = store.dashboard {
                            todayGoalCard(dash)

                            HStack(alignment: .firstTextBaseline) {
                                Text("今日餐食")
                                    .font(.app(20, weight: .bold))
                                    .foregroundColor(Palette.textPrimary)
                                Spacer()
                                Text("已记 \(dash.meals.count) 餐")
                                    .font(.app(12))
                                    .foregroundColor(Palette.textTertiary)
                            }
                            .padding(.horizontal, 2)
                            .padding(.top, 4)

                            // Chronological order: 早餐 → 午餐 → 下午茶 → 晚餐
                            ForEach(mealOrder, id: \.code) { slot in
                                if let meal = dash.meals.first(where: { $0.type == slot.code }) {
                                    MealCardView(meal: meal)
                                } else {
                                    EmptyMealSlotCard(label: slot.label, iconName: slot.icon)
                                }
                            }
                        } else {
                            emptyPlaceholder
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
                .onChange(of: appState.scrollToTopToken[.today] ?? 0) { _, _ in
                    withAnimation { proxy.scrollTo("todayTop", anchor: .top) }
                }
            }
            .toolbar(.hidden, for: .navigationBar)
        }
        .sheet(isPresented: $showDatePicker) {
            datePickerSheet
        }
    }

    private func todayGoalCard(_ dash: DashboardDTO) -> some View {
        let target = dash.target
        let macros = dash.day.macrosG

        return VStack(spacing: 12) {
            HStack {
                Text("今日目标")
                    .font(.app(15.5, weight: .bold))
                    .foregroundColor(Palette.textPrimary)
                Spacer()
                HStack(spacing: 8) {
                    Button { stepDay(-1) } label: {
                        Image(systemName: "chevron.left").font(.system(size: 10, weight: .bold))
                    }
                    Text(AppFormatters.relativeDateBadge(store.viewedDate))
                        .font(.app(11, weight: .semibold))
                        .foregroundColor(Palette.textPrimary)
                    Button { stepDay(1) } label: {
                        Image(systemName: "chevron.right").font(.system(size: 10, weight: .bold))
                    }
                }
                .foregroundColor(Palette.textSecondary)
                .padding(.horizontal, 9)
                .padding(.vertical, 4)
                .background(Capsule().fill(Palette.metricBg))
            }

            SemiArcGauge(
                intake: dash.day.intakeKcal,
                target: target.kcal,
                heatState: dash.day.heatState
            )

            // 3 equal #F3F4F6 macro sub-cards (clean rings, NO redundant micro-bars)
            HStack(spacing: 8) {
                macroSubCard(
                    title: "碳水",
                    actual: macros.carb,
                    target: target.carbG,
                    color: Palette.green,
                    inkColor: Palette.greenDeep,
                    segments: segments(from: dash.meals, keyPath: \.carbG)
                )
                macroSubCard(
                    title: "蛋白质",
                    actual: macros.protein,
                    target: target.proteinG,
                    color: Palette.red,
                    inkColor: Palette.redDeep,
                    segments: segments(from: dash.meals, keyPath: \.proteinG)
                )
                macroSubCard(
                    title: "脂肪",
                    actual: macros.fat,
                    target: target.fatG,
                    color: Palette.amber,
                    inkColor: Palette.amberDeep,
                    segments: segments(from: dash.meals, keyPath: \.fatG)
                )
            }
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

    private func stepDay(_ delta: Int) {
        let cal = Calendar.current
        guard let next = cal.date(byAdding: .day, value: delta, to: store.viewedDate) else { return }
        let today = cal.startOfDay(for: Date())
        let minDay = cal.date(byAdding: .day, value: -60, to: today)!
        let maxDay = cal.date(byAdding: .day, value: 7, to: today)!
        guard next >= minDay && next <= maxDay else { return }
        store.viewedDate = next
        Task { await store.refreshDashboard() }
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
                            store.viewedDate = cal.startOfDay(for: newVal)
                            showDatePicker = false
                            Task { await store.refreshDashboard() }
                        }
                    ),
                    in: cal.date(byAdding: .day, value: -60, to: today)!...cal.date(byAdding: .day, value: 7, to: today)!,
                    displayedComponents: [.date]
                )
                .datePickerStyle(.graphical)
                .padding()

                Button("回到今天") {
                    store.viewedDate = today
                    showDatePicker = false
                    Task { await store.refreshDashboard() }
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
