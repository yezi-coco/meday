import SwiftUI
import UIKit

/// Native iOS 26+ Liquid Glass surface helpers with iOS 17–25 `.ultraThinMaterial` fallback.
extension View {
    @ViewBuilder
    func liquidGlassCircle(interactive: Bool = true) -> some View {
        if #available(iOS 26.0, *) {
            self.glassEffect(interactive ? .regular.interactive() : .regular, in: .circle)
        } else {
            self
                .background(.ultraThinMaterial, in: Circle())
                .overlay(Circle().stroke(Color.white.opacity(0.85), lineWidth: 1))
                .shadow(color: Color.black.opacity(0.09), radius: 8, x: 0, y: 3)
        }
    }

    @ViewBuilder
    func liquidGlassCapsule(interactive: Bool = true) -> some View {
        if #available(iOS 26.0, *) {
            self.glassEffect(interactive ? .regular.interactive() : .regular, in: .capsule)
        } else {
            self
                .background(.ultraThinMaterial, in: Capsule())
                .overlay(Capsule().stroke(Color.white.opacity(0.85), lineWidth: 1))
                .shadow(color: Color.black.opacity(0.09), radius: 8, x: 0, y: 3)
        }
    }
}

enum MainTab: Int, CaseIterable, Identifiable {
    case today = 0
    case trends = 1
    case training = 2
    case settings = 3

    var id: Int { rawValue }

    var title: String {
        switch self {
        case .today: return "今日"
        case .trends: return "趋势"
        case .training: return "训练"
        case .settings: return "设置"
        }
    }

    func iconName(selected: Bool) -> String {
        switch self {
        case .today: return selected ? "sun.max.fill" : "sun.max"
        case .trends: return "chart.xyaxis.line"
        case .training: return "figure.run"
        case .settings: return selected ? "gearshape.fill" : "gearshape"
        }
    }
}

struct GlassCircleButton: View {
    let systemName: String
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(systemName: systemName)
                .font(.system(size: 16, weight: .semibold))
                .foregroundColor(Palette.textPrimary)
                .frame(width: 40, height: 40)
                .liquidGlassCircle(interactive: true)
        }
        .buttonStyle(.plain)
    }
}

/// Unified centered 18pt top bar across all 4 tabs (zero trailing refresh button).
struct FloatingTopBar: View {
    let title: String
    var leadingIcon: String?
    var leadingAction: (() -> Void)?

    var body: some View {
        ZStack {
            Text(title)
                .font(.app(18, weight: .bold))
                .foregroundColor(Palette.textPrimary)
            HStack {
                if let icon = leadingIcon, let action = leadingAction {
                    GlassCircleButton(systemName: icon, action: action)
                } else {
                    Color.clear.frame(width: 40, height: 40)
                }
                Spacer()
                Color.clear.frame(width: 40, height: 40)
            }
        }
        .frame(height: 44)
    }
}

struct FloatingTabBar: View {
    @Binding var selection: MainTab
    var onReselect: ((MainTab) -> Void)?
    @Namespace private var tabNamespace

    var body: some View {
        HStack(spacing: 4) {
            ForEach(MainTab.allCases) { tab in
                let isSelected = (selection == tab)
                Button {
                    if isSelected {
                        onReselect?(tab)
                    } else {
                        Haptics.select()
                        withAnimation(.spring(response: 0.30, dampingFraction: 0.78)) {
                            selection = tab
                        }
                    }
                } label: {
                    VStack(spacing: 3) {
                        Image(systemName: tab.iconName(selected: isSelected))
                            .font(.system(size: 16, weight: isSelected ? .semibold : .medium))
                            .scaleEffect(isSelected ? 1.05 : 1.0)
                        Text(tab.title)
                            .font(.app(10, weight: isSelected ? .semibold : .medium))
                    }
                    .foregroundColor(isSelected ? Palette.blue : Palette.textPrimary.opacity(0.75))
                    .frame(maxWidth: .infinity)
                    .frame(height: 50)
                    .background(
                        ZStack {
                            if isSelected {
                                Capsule(style: .continuous)
                                    .fill(Color.black.opacity(0.065))
                                    .matchedGeometryEffect(id: "activeTabPill", in: tabNamespace)
                            }
                        }
                    )
                    .contentShape(Capsule())
                }
                .buttonStyle(.plain)
            }
        }
        .padding(.horizontal, 6)
        .padding(.vertical, 5)
        .background(.ultraThinMaterial, in: Capsule())
        .overlay(Capsule().stroke(Color.white.opacity(0.9), lineWidth: 1))
        .shadow(color: Color.black.opacity(0.12), radius: 18, x: 0, y: 8)
        .padding(.horizontal, 20)
        .padding(.bottom, 8)
    }
}

struct TintedIconTile: View {
    let systemName: String
    let color: Color
    var size: CGFloat = 30
    var cornerRadius: CGFloat = 8.5

    var body: some View {
        Image(systemName: systemName)
            .font(.system(size: size * 0.48, weight: .semibold))
            .foregroundColor(color)
            .frame(width: size, height: size)
            .background(
                RoundedRectangle(cornerRadius: cornerRadius, style: .continuous)
                    .fill(color.opacity(0.15))
            )
    }
}

struct AccentBarHeading: View {
    let title: String
    let color: Color

    var body: some View {
        HStack(spacing: 7) {
            Capsule()
                .fill(color)
                .frame(width: 3.5, height: 15)
            Text(title)
                .font(.app(15, weight: .bold))
                .foregroundColor(Palette.textPrimary)
        }
    }
}
