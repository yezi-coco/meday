import SwiftUI

struct SettingsView: View {
    @EnvironmentObject var store: SyncStore
    @EnvironmentObject var appState: AppState
    @State private var showConnectionSheet = false

    var body: some View {
        NavigationStack {
            ZStack(alignment: .top) {
                Palette.canvas.ignoresSafeArea()

                ScrollView(showsIndicators: false) {
                    VStack(spacing: 16) {
                        // Unified centered 18pt top bar matching all 4 tabs
                        FloatingTopBar(title: "设置")

                        // Group 1: 服务与同步
                        settingsGroup(title: "服务与同步") {
                            Button {
                                showConnectionSheet = true
                            } label: {
                                settingsRow(icon: "cloud.fill", color: Palette.cyan, title: "后端服务") {
                                    HStack(spacing: 6) {
                                        Text(connectionBadgeText)
                                            .font(.app(11, weight: .semibold))
                                            .foregroundColor(store.isConnected ? Palette.greenDeep : Palette.redDeep)
                                            .padding(.horizontal, 8)
                                            .padding(.vertical, 3)
                                            .background(Capsule().fill(store.isConnected ? Palette.greenBg : Palette.redBg))
                                        Image(systemName: "chevron.right")
                                            .font(.system(size: 11, weight: .semibold))
                                            .foregroundColor(Palette.missing)
                                    }
                                }
                            }
                            .buttonStyle(.plain)

                            rowDivider

                            settingsRow(icon: "applewatch", color: Palette.blue, title: "Garmin 同步") {
                                Button {
                                    Task { await store.triggerGarminSync() }
                                } label: {
                                    if store.isSyncingGarmin {
                                        ProgressView()
                                            .scaleEffect(0.8)
                                            .padding(.horizontal, 12)
                                    } else {
                                        Text("立即同步")
                                            .font(.app(11, weight: .semibold))
                                            .foregroundColor(Palette.blue)
                                            .padding(.horizontal, 9)
                                            .padding(.vertical, 4)
                                            .background(Capsule().fill(Palette.blueBg))
                                    }
                                }
                                .buttonStyle(.plain)
                                .disabled(store.isSyncingGarmin)
                            }

                            rowDivider

                            settingsRow(icon: "lock.fill", color: Palette.indigo, title: "Token 权限") {
                                Text("只读 + 触发同步")
                                    .font(.app(12.5))
                                    .foregroundColor(Palette.textSecondary)
                            }
                        }

                        // Group 2: 目标 (read-only, clean header without extra caption)
                        settingsGroup(title: "目标") {
                            let t = store.profile?.todayEffective ?? store.dashboard?.target
                            settingsRow(icon: "flame.fill", color: Palette.amber, title: "热量目标") {
                                Text(t.map { "\(AppFormatters.int($0.kcal)) kcal" } ?? "—")
                                    .font(.num(13.5, weight: .semibold))
                                    .foregroundColor(Palette.textSecondary)
                            }
                            rowDivider
                            settingsRow(icon: "chart.bar.fill", color: Palette.green, title: "营养目标") {
                                Text(t.map { "碳\(Int($0.carbG)) · 蛋\(Int($0.proteinG)) · 脂\(Int($0.fatG))g" } ?? "—")
                                    .font(.num(12.5))
                                    .foregroundColor(Palette.textSecondary)
                            }
                            rowDivider
                            settingsRow(icon: "scalemass.fill", color: Palette.teal, title: "目标体重") {
                                let tw = store.profile?.targetWeightKg ?? store.dashboard?.weights.targetKg ?? 60
                                Text(String(format: "%.1f kg", tw))
                                    .font(.num(13))
                                    .foregroundColor(Palette.textSecondary)
                            }
                            rowDivider
                            settingsRow(icon: "target", color: Palette.purple, title: "待生效计划") {
                                if let sched = store.profile?.scheduled {
                                    Text("\(sched.effectiveDate) · \(AppFormatters.int(sched.kcal))")
                                        .font(.num(12))
                                        .foregroundColor(Palette.blue)
                                } else {
                                    Text("无")
                                        .font(.app(13))
                                        .foregroundColor(Palette.textSecondary)
                                }
                            }
                        }

                        // Group 3: 缓存与关于 (clean user-facing version '1.0.0')
                        settingsGroup(title: "缓存与关于") {
                            settingsRow(icon: "trash.fill", color: Palette.red, title: "离线快照缓存") {
                                HStack(spacing: 8) {
                                    Text(store.cacheSizeLabel)
                                        .font(.num(13))
                                        .foregroundColor(Palette.textSecondary)
                                    Button("清除") {
                                        store.clearCache()
                                    }
                                    .font(.app(11, weight: .semibold))
                                    .foregroundColor(Palette.textPrimary)
                                    .padding(.horizontal, 9)
                                    .padding(.vertical, 4)
                                    .background(Capsule().fill(Palette.metricBg))
                                    .buttonStyle(.plain)
                                }
                            }
                            rowDivider
                            settingsRow(icon: "info.circle", color: Palette.textTertiary, title: "客户端版本") {
                                Text("1.0.0")
                                    .font(.num(12.5))
                                    .foregroundColor(Palette.textSecondary)
                            }
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 4)
                    .padding(.bottom, Palette.scrollBottomInset)
                }
                .refreshable {
                    await store.refreshAll()
                }
            }
            .toolbar(.hidden, for: .navigationBar)
        }
        .sheet(isPresented: $showConnectionSheet) {
            ConnectionSheet(isOnboarding: false)
        }
    }

    private var connectionBadgeText: String {
        if !store.isConfigured { return "未配置" }
        if store.isUnauthorized { return "Token 失效" }
        if store.isConnected {
            if let ms = store.latencyMs {
                return "已连接 · \(ms)ms"
            }
            return "已连接"
        }
        return "离线"
    }

    private func settingsGroup<Content: View>(title: String, @ViewBuilder content: () -> Content) -> some View {
        VStack(alignment: .leading, spacing: 7) {
            Text(title)
                .font(.app(12.5, weight: .medium))
                .foregroundColor(Palette.textSecondary)
                .padding(.leading, 12)
            VStack(spacing: 0) {
                content()
            }
            .whiteCard(padding: 0, radius: 20)
        }
    }

    private func settingsRow<Trailing: View>(
        icon: String,
        color: Color,
        title: String,
        @ViewBuilder trailing: () -> Trailing
    ) -> some View {
        HStack(spacing: 12) {
            TintedIconTile(systemName: icon, color: color, size: 30, cornerRadius: 8.5)
            Text(title)
                .font(.app(15, weight: .medium))
                .foregroundColor(Palette.textPrimary)
            Spacer()
            trailing()
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
    }

    private var rowDivider: some View {
        Rectangle()
            .fill(Color.black.opacity(0.06))
            .frame(height: 0.7)
            .padding(.leading, 58)
    }
}
