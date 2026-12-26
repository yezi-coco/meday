import SwiftUI
import UIKit

@MainActor
enum Haptics {
    private static let light = UIImpactFeedbackGenerator(style: .light)
    private static let selection = UISelectionFeedbackGenerator()

    static func impact() {
        light.impactOccurred()
    }

    static func select() {
        selection.selectionChanged()
    }
}

enum Palette {
    // Crisp Light Canvas & Surfaces (matched 1:1 with finalized mockups)
    static let canvas = Color(hex: 0xF2F2F7)
    static let card = Color.white
    static let metricBg = Color(hex: 0xF3F4F6)
    static let divider = Color(hex: 0xE5E5EA)
    static let cardBorder = Color.black.opacity(0.028)

    // Typography Ink
    static let textPrimary = Color(hex: 0x1C1C1E)
    static let textSecondary = Color(hex: 0x8E8E93)
    static let textTertiary = Color(hex: 0xAEAEB2)

    static let tabBarBottomInset: CGFloat = 96
    static var scrollBottomInset: CGFloat {
        if #available(iOS 26.0, *) {
            return 24
        }
        return tabBarBottomInset
    }

    // Semantic 4-State + Accent Palette
    static let blue = Color(hex: 0x007AFF)
    static let blueBg = Color(hex: 0x007AFF).opacity(0.11)

    static let green = Color(hex: 0x34C759)
    static let greenDeep = Color(hex: 0x16A34A)
    static let greenStart = Color(hex: 0x0E9F6E)
    static let greenEnd = Color(hex: 0x6EE7A0)
    static let greenBg = Color(hex: 0x34C759).opacity(0.15)

    static let amber = Color(hex: 0xF59E0B)
    static let amberDeep = Color(hex: 0xD97706)
    static let amberBg = Color(hex: 0xF59E0B).opacity(0.18)

    static let red = Color(hex: 0xFF3B30)
    static let redDeep = Color(hex: 0xDC2626)
    static let redBg = Color(hex: 0xFF3B30).opacity(0.14)

    static let missing = Color(hex: 0xD1D5DB)
    static let teal = Color(hex: 0x14B8A6)
    static let indigo = Color(hex: 0x4F46E5)
    static let orange = Color(hex: 0xFF9500)
    static let purple = Color(hex: 0xAF52DE)
    static let sky = Color(hex: 0x0EA5E9)
    static let cyan = Color(hex: 0x06B6D4)

    static func heatColor(for state: String) -> Color {
        switch state {
        case "good": return green
        case "warn": return amber
        case "over": return red
        default: return missing
        }
    }

    static func heatDeepColor(for state: String) -> Color {
        switch state {
        case "good": return greenDeep
        case "warn": return amberDeep
        case "over": return redDeep
        default: return textTertiary
        }
    }

    static func heatGradient(for state: String) -> [Color] {
        switch state {
        case "warn": return [amberDeep, amber, Color(hex: 0xFCD34D)]
        case "over": return [redDeep, red, Color(hex: 0xFCA5A5)]
        case "missing": return [Color(hex: 0x9CA3AF), missing]
        default: return [greenStart, green, greenEnd]
        }
    }

    static func hrZoneColor(zone: Int) -> Color {
        switch zone {
        case 1: return missing
        case 2: return sky
        case 3: return blue
        case 4: return amber
        case 5: return red
        default: return missing
        }
    }
}

extension Color {
    init(hex: UInt32, alpha: Double = 1.0) {
        let r = Double((hex >> 16) & 0xFF) / 255.0
        let g = Double((hex >> 8) & 0xFF) / 255.0
        let b = Double(hex & 0xFF) / 255.0
        self.init(.sRGB, red: r, green: g, blue: b, opacity: alpha)
    }
}

struct WhiteCardModifier: ViewModifier {
    var padding: CGFloat = 16
    var radius: CGFloat = 20

    func body(content: Content) -> some View {
        content
            .padding(padding)
            .background(Palette.card)
            .clipShape(RoundedRectangle(cornerRadius: radius, style: .continuous))
            .shadow(color: Color.black.opacity(0.035), radius: 10, x: 0, y: 3)
            .overlay(
                RoundedRectangle(cornerRadius: radius, style: .continuous)
                    .stroke(Color.black.opacity(0.025), lineWidth: 0.5)
            )
    }
}

extension View {
    func whiteCard(padding: CGFloat = 16, radius: CGFloat = 20) -> some View {
        modifier(WhiteCardModifier(padding: padding, radius: radius))
    }

    /// Scheme B2 weakened 20%: crisp full-width card at rest, adjacent cards glide in
    /// with blur(7.2pt -> 0), opacity(0.48 -> 1.0), and scale(0.936 -> 1.0).
    func focusCarouselTransition() -> some View {
        self.scrollTransition(.interactive, axis: .horizontal) { content, phase in
            let d = min(1.0, abs(phase.value))
            let focusT = pow(d, 0.85)
            return content
                .scaleEffect(1.0 - 0.064 * focusT)
                .opacity(1.0 - 0.52 * focusT)
                .blur(radius: focusT < 0.01 ? 0 : 7.2 * focusT)
        }
    }

    /// Fires once horizontal scrolling returns to idle (iOS 18+ native phase tracking).
    @ViewBuilder
    func onHorizontalScrollIdle(_ action: @escaping () -> Void) -> some View {
        if #available(iOS 18.0, *) {
            self.onScrollPhaseChange { oldPhase, newPhase in
                if oldPhase != .idle && newPhase == .idle {
                    action()
                }
            }
        } else {
            self
        }
    }
}
