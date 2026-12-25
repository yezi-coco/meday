import SwiftUI

/// 4-zone BMI bar with circular white pin & green border matching finalized mockup.
struct BmiPinBar: View {
    let bmi: BmiDTO

    private var positionFraction: CGFloat {
        guard let v = bmi.value else { return 0.36 }
        // Map BMI [14 .. 32] across bar width
        let clamped = min(max(v, 14.0), 32.0)
        return CGFloat((clamped - 14.0) / 18.0)
    }

    private var labelColor: Color {
        switch bmi.zone {
        case "normal": return Palette.greenDeep
        case "over": return Palette.amberDeep
        case "obese": return Palette.redDeep
        default: return Palette.textSecondary
        }
    }

    var body: some View {
        VStack(spacing: 7) {
            HStack {
                Text("BMI 分区")
                    .font(.app(11))
                    .foregroundColor(Palette.textSecondary)
                Spacer()
                if let v = bmi.value {
                    Text(String(format: "%.1f · %@", v, bmi.label))
                        .font(.num(11, weight: .bold))
                        .foregroundColor(labelColor)
                } else {
                    Text("—")
                        .font(.num(11))
                        .foregroundColor(Palette.textTertiary)
                }
            }

            GeometryReader { geo in
                ZStack(alignment: .leading) {
                    HStack(spacing: 2) {
                        Capsule().fill(Palette.missing).frame(width: geo.size.width * 0.25)
                        Capsule().fill(Palette.green).frame(width: geo.size.width * 0.306)
                        Capsule().fill(Palette.amber).frame(width: geo.size.width * 0.222)
                        Capsule().fill(Palette.red).frame(maxWidth: .infinity)
                    }
                    .frame(height: 6)

                    if bmi.value != nil {
                        Circle()
                            .fill(Color.white)
                            .frame(width: 12, height: 12)
                            .overlay(Circle().stroke(labelColor, lineWidth: 2.8))
                            .shadow(color: .black.opacity(0.18), radius: 3, x: 0, y: 1)
                            .offset(x: max(0, min(geo.size.width - 12, geo.size.width * positionFraction - 6)))
                    }
                }
                .frame(height: 14)
            }
            .frame(height: 14)
        }
    }
}
