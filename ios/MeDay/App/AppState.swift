import Foundation
import SwiftUI

@MainActor
final class AppState: ObservableObject {
    @Published var selectedTab: MainTab = .today
    @Published var showOnboarding: Bool = false
    @Published var scrollToTopToken: [MainTab: Int] = [:]

    func triggerScrollToTop(_ tab: MainTab) {
        scrollToTopToken[tab, default: 0] += 1
    }

    func jumpToToday(date: Date, store: SyncStore) {
        store.viewedDate = Calendar.current.startOfDay(for: date)
        withAnimation(.spring(response: 0.28, dampingFraction: 0.85)) {
            selectedTab = .today
        }
        Task {
            await store.refreshDashboard()
        }
    }
}
