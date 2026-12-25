import SwiftUI

struct MainTabView: View {
    @EnvironmentObject var store: SyncStore
    @EnvironmentObject var appState: AppState
    @State private var mountedTabs: Set<MainTab> = [.today]

    var body: some View {
        Group {
            if #available(iOS 26.0, *) {
                TabView(selection: $appState.selectedTab) {
                    Tab(MainTab.today.title, systemImage: "sun.max.fill", value: MainTab.today) {
                        TodayView()
                    }
                    Tab(MainTab.trends.title, systemImage: "chart.xyaxis.line", value: MainTab.trends) {
                        TrendsView()
                    }
                    Tab(MainTab.training.title, systemImage: "figure.run", value: MainTab.training) {
                        TrainingView()
                    }
                    Tab(MainTab.settings.title, systemImage: "gearshape", value: MainTab.settings) {
                        SettingsView()
                    }
                }
                .tint(Palette.blue)
            } else {
                legacyTabView
            }
        }
        .ignoresSafeArea(.keyboard)
        .sheet(isPresented: $appState.showOnboarding) {
            ConnectionSheet(isOnboarding: true)
        }
    }

    private var legacyTabView: some View {
        ZStack(alignment: .bottom) {
            ZStack {
                if mountedTabs.contains(.today) {
                    tabLayer(for: .today) { TodayView() }
                }
                if mountedTabs.contains(.trends) {
                    tabLayer(for: .trends) { TrendsView() }
                }
                if mountedTabs.contains(.training) {
                    tabLayer(for: .training) { TrainingView() }
                }
                if mountedTabs.contains(.settings) {
                    tabLayer(for: .settings) { SettingsView() }
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

            FloatingTabBar(selection: $appState.selectedTab) { tab in
                appState.triggerScrollToTop(tab)
            }
        }
        .onChange(of: appState.selectedTab) { _, newTab in
            if !mountedTabs.contains(newTab) {
                mountedTabs.insert(newTab)
            }
        }
    }

    @ViewBuilder
    private func tabLayer<Content: View>(for tab: MainTab, @ViewBuilder content: () -> Content) -> some View {
        let isActive = appState.selectedTab == tab
        content()
            .opacity(isActive ? 1 : 0)
            .allowsHitTesting(isActive)
            .accessibilityHidden(!isActive)
            .zIndex(isActive ? 1 : 0)
    }
}
