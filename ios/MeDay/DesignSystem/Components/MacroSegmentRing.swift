import SwiftUI

struct MealRingSegment: Identifiable {
    let id: String
    let label: String
    let grams: Double
    let opacity: Double
}

/// Interactive meal-segmented ring inside #F3F4F6 macro sub-cards (white track).
struct MacroSegmentRing: View {
    let segments: [MealRingSegment]
    let totalGrams: Double
    let color: Color
    let inkColor: Color
    var size: CGFloat = 76

    @State private var selectedId: String?

    private var activeSegment: MealRingSegment? {
        guard let selectedId else { return nil }
        return segments.first { $0.id == selectedId }
    }

    private var totalForShare: Double {
        let sum = segments.reduce(0) { $0 + $1.grams }
        return max(sum, 1)
    }

    var body: some View {
        let lineW: CGFloat = 6.4
        let radius = (size - lineW * 2) / 2
        let gapDeg: Double = segments.count > 1 ? 18 : 0
        let usableDeg = 360.0 - Double(segments.count) * gapDeg

        ZStack {
            Circle()
                .stroke(Color.white, lineWidth: lineW)
                .frame(width: radius * 2, height: radius * 2)

            ForEach(Array(segments.enumerated()), id: \.element.id) { idx, seg in
                let startOffset = segments.prefix(idx).reduce(0.0) { $0 + ($1.grams / totalForShare) * usableDeg + gapDeg }
                let spanDeg = max(4.0, (seg.grams / totalForShare) * usableDeg)
                let startDeg = -90.0 + gapDeg / 2 + startOffset
                let isActive = (selectedId == seg.id)
                let alpha = isActive ? 1.0 : (selectedId != nil ? 0.18 : seg.opacity)

                Path { p in
                    p.addArc(
                        center: CGPoint(x: size / 2, y: size / 2),
                        radius: radius,
                        startAngle: .degrees(startDeg),
                        endAngle: .degrees(startDeg + spanDeg),
                        clockwise: false
                    )
                }
                .stroke(
                    color.opacity(alpha),
                    style: StrokeStyle(lineWidth: isActive ? lineW + 1.8 : lineW, lineCap: .round)
                )
                .contentShape(Rectangle())
                .onTapGesture {
                    withAnimation(.easeInOut(duration: 0.18)) {
                        selectedId = (selectedId == seg.id) ? nil : seg.id
                    }
                }
            }

            VStack(spacing: 1) {
                if let act = activeSegment {
                    let pct = Int(((act.grams / totalForShare) * 100).rounded())
                    Text("\(Int(act.grams.rounded()))g")
                        .font(.num(12, weight: .bold))
                        .foregroundColor(inkColor)
                    Text("\(act.label)·\(pct)%")
                        .font(.app(8.4, weight: .medium))
                        .foregroundColor(inkColor)
                        .lineLimit(1)
                } else {
                    Text("\(Int(totalGrams.rounded()))g")
                        .font(.num(12, weight: .bold))
                        .foregroundColor(Palette.textPrimary)
                    Text("\(segments.count) 餐")
                        .font(.app(8.4, weight: .medium))
                        .foregroundColor(Palette.textTertiary)
                }
            }
        }
        .frame(width: size, height: size)
        .frame(maxWidth: .infinity)
    }
}
