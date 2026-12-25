import SwiftUI

@main
struct MeDayApp: App {
    @StateObject private var store = SyncStore()
    @StateObject private var appState = AppState()
    @Environment(\.scenePhase) private var scenePhase

    init() {
        AppFont.registerBundledFonts()
    }

    var body: some Scene {
        WindowGroup {
            MainTabView()
                .environmentObject(store)
                .environmentObject(appState)
                .preferredColorScheme(.light)
                .task {
                    await store.bootstrap()
                    if !store.isConfigured {
                        appState.showOnboarding = true
                    }
                }
                .onChange(of: scenePhase) { _, phase in
                    if phase == .active {
                        Task { await store.handleForegroundOrMidnightCheck() }
                    }
                }
        }
    }
}
