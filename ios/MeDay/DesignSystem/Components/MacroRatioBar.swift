import SwiftUI

/// Thinned 3.2pt proportional 3-color macro bar with inline gram & share legend.
struct MacroRatioBar: View {
    let carbG: Double
    let proteinG: Double
    let fatG: Double
    let pct: MacroPctDTO

    private var totalKcal: Double {
        max(1, carbG * 4 + proteinG * 4 + fatG * 9)
    }

    var body: some View {
        VStack(spacing: 6) {
            GeometryReader { geo in
                let gap: CGFloat = 2.5
                let usable = max(0, geo.size.width - gap * 2)
                let cw = usable * CGFloat((carbG * 4) / totalKcal)
                let pw = usable * CGFloat((proteinG * 4) / totalKcal)
                let fw = max(0, usable - cw - pw)

                HStack(spacing: gap) {
                    Capsule().fill(Palette.green).frame(width: max(cw > 0 ? 3 : 0, cw))
                    Capsule().fill(Palette.red).frame(width: max(pw > 0 ? 3 : 0, pw))
                    Capsule().fill(Palette.amber).frame(width: max(fw > 0 ? 3 : 0, fw))
                }
            }
            .frame(height: 3.2)

            HStack {
                legendItem("碳水", grams: carbG, share: pct.carb, color: Palette.green)
                Spacer()
                legendItem("蛋白", grams: proteinG, share: pct.protein, color: Palette.red)
                Spacer()
                legendItem("脂肪", grams: fatG, share: pct.fat, color: Palette.amber)
            }
        }
    }

    private func legendItem(_ label: String, grams: Double, share: Int, color: Color) -> some View {
        HStack(spacing: 4) {
            Circle().fill(color).frame(width: 5.5, height: 5.5)
            Text(label)
                .font(.app(10.5))
                .foregroundColor(Palette.textSecondary)
            Text("\(Int(grams.rounded()))g")
                .font(.num(10.5, weight: .bold))
                .foregroundColor(Palette.textPrimary)
            Text("\(share)%")
                .font(.num(10.5))
                .foregroundColor(Palette.textTertiary)
        }
    }
}
