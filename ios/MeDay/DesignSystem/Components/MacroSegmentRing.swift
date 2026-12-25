import SwiftUI
import UIKit

struct MealRingSegment: Identifiable {
    let id: String
    let label: String
    let grams: Double
    let opacity: Double
}

private struct RingSlice: Identifiable {
    let segment: MealRingSegment
    let cwStart: Double
    let cwEnd: Double
    var id: String { segment.id }
    var cwMid: Double { (cwStart + cwEnd) / 2.0 }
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

    private var slices: [RingSlice] {
        let gapDeg: Double = segments.count > 1 ? 18 : 0
        let usableDeg = max(1.0, 360.0 - Double(segments.count) * gapDeg)
        var cursor = 0.0
        return segments.map { seg in
            let start = cursor + gapDeg / 2.0
            let span = max(4.0, (seg.grams / totalForShare) * usableDeg)
            let end = start + span
            cursor += (seg.grams / totalForShare) * usableDeg + gapDeg
            return RingSlice(segment: seg, cwStart: start, cwEnd: end)
        }
    }

    private var segmentsSignature: String {
        segments.map { "\($0.id):\(Int($0.grams.rounded()))" }.joined(separator: ",")
    }

    var body: some View {
        let lineW: CGFloat = 6.4
        let radius = (size - lineW * 2) / 2
        let computedSlices = slices

        ZStack {
            Circle()
                .stroke(Color.white, lineWidth: lineW)
                .frame(width: radius * 2, height: radius * 2)

            ForEach(computedSlices) { slice in
                let seg = slice.segment
                let isActive = (selectedId == seg.id)
                let alpha = isActive ? 1.0 : (selectedId != nil ? 0.18 : seg.opacity)

                Path { p in
                    p.addArc(
                        center: CGPoint(x: size / 2, y: size / 2),
                        radius: radius,
                        startAngle: .degrees(-90.0 + slice.cwStart),
                        endAngle: .degrees(-90.0 + slice.cwEnd),
                        clockwise: false
                    )
                }
                .stroke(
                    color.opacity(alpha),
                    style: StrokeStyle(lineWidth: isActive ? lineW + 1.8 : lineW, lineCap: .round)
                )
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
        .contentShape(Circle())
        .gesture(
            SpatialTapGesture()
                .onEnded { value in
                    handleTap(at: value.location, radius: radius, slices: computedSlices)
                }
        )
        .onChange(of: segmentsSignature) { _, _ in
            selectedId = nil
        }
        .frame(maxWidth: .infinity)
    }

    private func handleTap(at point: CGPoint, radius: CGFloat, slices: [RingSlice]) {
        guard !slices.isEmpty else { return }
        let dx = point.x - size / 2
        let dy = point.y - size / 2
        let dist = hypot(dx, dy)

        Haptics.select()
        withAnimation(.easeInOut(duration: 0.18)) {
            if dist < radius - 10 {
                // Tapping the center cycles: nil -> seg[0] -> seg[1] -> ... -> nil
                guard let current = selectedId,
                      let idx = segments.firstIndex(where: { $0.id == current }) else {
                    selectedId = segments.first?.id
                    return
                }
                if idx + 1 < segments.count {
                    selectedId = segments[idx + 1].id
                } else {
                    selectedId = nil
                }
                return
            }

            // Compute clockwise angle [0, 360) from 12 o'clock
            var cw = (atan2(dy, dx) * 180.0 / .pi + 90.0).truncatingRemainder(dividingBy: 360.0)
            if cw < 0 { cw += 360.0 }

            let hit = slices.first(where: { cw >= $0.cwStart && cw <= $0.cwEnd })
                ?? slices.min(by: {
                    angularDistance(cw, $0.cwMid) < angularDistance(cw, $1.cwMid)
                })
            if let hit {
                selectedId = (selectedId == hit.id) ? nil : hit.id
            }
        }
    }

    private func angularDistance(_ a: Double, _ b: Double) -> Double {
        let diff = abs(a - b)
        return min(diff, 360.0 - diff)
    }
}
