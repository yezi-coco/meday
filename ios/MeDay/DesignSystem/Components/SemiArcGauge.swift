import SwiftUI

/// Open 240° semicircular energy gauge with 4-state gradient, beaded remaining track,
/// white-centered colored-stroke knob, muted '%' symbol, and pill summary.
struct SemiArcGauge: View {
    let intake: Double
    let target: Double
    let heatState: String // "good" | "warn" | "over" | "missing"

    private let startDeg: Double = 150.0   // SwiftUI 0° = 3 o'clock; 150° = 8 o'clock
    private let sweepDeg: Double = 240.0   // Ends at 390° (30° = 4 o'clock)
    private let radius: CGFloat = 94
    private let lineWidth: CGFloat = 10.5

    private var ratio: Double {
        guard target > 0 else { return 0 }
        return intake / target
    }

    private var clampedProgress: Double {
        min(max(ratio, 0), 1)
    }

    private var pctInt: Int {
        Int((ratio * 100).rounded())
    }

    private var primaryColor: Color {
        Palette.heatDeepColor(for: heatState)
    }

    private var gradientColors: [Color] {
        Palette.heatGradient(for: heatState)
    }

    private var knobPosition: CGPoint {
        let deg = startDeg + sweepDeg * clampedProgress
        let rad = deg * .pi / 180.0
        return CGPoint(x: cos(rad) * radius, y: sin(rad) * radius)
    }

    var body: some View {
        ZStack {
            // Remaining beaded/dotted track
            Canvas { ctx, size in
                let center = CGPoint(x: size.width / 2, y: size.height * 0.62)
                let startDotDeg = startDeg + sweepDeg * clampedProgress + (clampedProgress > 0.02 ? 10.0 : 0.0)
                let endDeg = startDeg + sweepDeg
                var ang = startDotDeg
                while ang <= endDeg + 0.1 {
                    let rad = ang * .pi / 180.0
                    let p = CGPoint(x: center.x + cos(rad) * radius, y: center.y + sin(rad) * radius)
                    let rect = CGRect(x: p.x - 2.2, y: p.y - 2.2, width: 4.4, height: 4.4)
                    ctx.fill(Path(ellipseIn: rect), with: .color(Palette.missing))
                    ang += 5.4
                }
            }

            // Progress gradient arc + knob
            GeometryReader { geo in
                let center = CGPoint(x: geo.size.width / 2, y: geo.size.height * 0.62)
                ZStack {
                    if clampedProgress > 0.005 {
                        Path { p in
                            p.addArc(
                                center: center,
                                radius: radius,
                                startAngle: .degrees(startDeg),
                                endAngle: .degrees(startDeg + sweepDeg * clampedProgress),
                                clockwise: false
                            )
                        }
                        .stroke(
                            AngularGradient(
                                gradient: Gradient(colors: gradientColors),
                                center: UnitPoint(x: center.x / geo.size.width, y: center.y / geo.size.height),
                                startAngle: .degrees(startDeg),
                                endAngle: .degrees(startDeg + sweepDeg)
                            ),
                            style: StrokeStyle(lineWidth: lineWidth, lineCap: .round)
                        )
                    }

                    Circle()
                        .fill(Color.white)
                        .frame(width: 19, height: 19)
                        .overlay(Circle().stroke(primaryColor, lineWidth: 4.2))
                        .position(x: center.x + knobPosition.x, y: center.y + knobPosition.y)
                }
            }

            // Centered text stack
            VStack(spacing: 2) {
                Text("热量进度")
                    .font(.app(11.5, weight: .medium))
                    .foregroundColor(Palette.textSecondary)

                HStack(alignment: .firstTextBaseline, spacing: 2) {
                    Text("\(pctInt)")
                        .font(.num(46, weight: .bold))
                        .monospacedDigit()
                        .foregroundColor(Palette.textPrimary)
                        .tracking(-1.2)
                        .contentTransition(.numericText())
                    Text("%")
                        .font(.num(20, weight: .medium))
                        .foregroundColor(Palette.textTertiary)
                }

                HStack(spacing: 5) {
                    Circle()
                        .fill(primaryColor)
                        .frame(width: 5.5, height: 5.5)
                    Text("\(AppFormatters.int(intake)) / \(AppFormatters.int(target)) kcal")
                        .font(.num(10.5, weight: .medium))
                        .monospacedDigit()
                        .foregroundColor(Color(hex: 0x6B7280))
                        .contentTransition(.numericText())
                }
                .padding(.horizontal, 10)
                .padding(.vertical, 4)
                .background(Capsule().fill(Palette.metricBg))
                .padding(.top, 5)
            }
            .offset(y: 22)
        }
        .frame(width: 264, height: 184)
        .frame(maxWidth: .infinity)
    }
}
