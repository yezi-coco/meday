import SwiftUI

struct MainTabView: View {
    @EnvironmentObject var store: SyncStore
    @EnvironmentObject var appState: AppState

    var body: some View {
        ZStack(alignment: .bottom) {
            Group {
                switch appState.selectedTab {
                case .today:
                    TodayView()
                case .trends:
                    TrendsView()
                case .training:
                    TrainingView()
                case .settings:
                    SettingsView()
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)

            VStack(spacing: 0) {
                LinearGradient(
                    colors: [Palette.canvas.opacity(0), Palette.canvas.opacity(0.86), Palette.canvas.opacity(0.98)],
                    startPoint: .top,
                    endPoint: .bottom
                )
                .frame(height: 20)
                .allowsHitTesting(false)

                FloatingTabBar(selection: $appState.selectedTab) { tab in
                    appState.triggerScrollToTop(tab)
                }
                .background(Palette.canvas.opacity(0.95).ignoresSafeArea(edges: .bottom))
            }
        }
        .ignoresSafeArea(.keyboard)
        .sheet(isPresented: $appState.showOnboarding) {
            ConnectionSheet(isOnboarding: true)
        }
    }
}
