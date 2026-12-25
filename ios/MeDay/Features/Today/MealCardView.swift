import SwiftUI

struct MealCardView: View {
    let meal: MealDTO

    private var iconMeta: (systemName: String, bg: Color) {
        switch meal.type {
        case "breakfast": return ("sunrise.fill", Palette.orange)
        case "lunch": return ("sun.max.fill", Palette.sky)
        case "afternoonTea": return ("cup.and.saucer.fill", Palette.teal)
        case "dinner": return ("moon.stars.fill", Palette.indigo)
        default: return ("fork.knife", Palette.blue)
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 11) {
            // Header: Time-of-day circular icon + meal name (NO timestamp) + kcal
            HStack(spacing: 10) {
                Image(systemName: iconMeta.systemName)
                    .font(.system(size: 15, weight: .semibold))
                    .foregroundColor(.white)
                    .frame(width: 32, height: 32)
                    .background(Circle().fill(iconMeta.bg))

                Text(meal.label)
                    .font(.app(15, weight: .bold))
                    .foregroundColor(Palette.textPrimary)

                Spacer()

                HStack(alignment: .firstTextBaseline, spacing: 3) {
                    Text(AppFormatters.int(meal.kcal))
                        .font(.num(20, weight: .bold))
                        .monospacedDigit()
                        .foregroundColor(Palette.textPrimary)
                    Text("kcal")
                        .font(.app(11))
                        .foregroundColor(Palette.textTertiary)
                }
            }

            // Signature 3.2pt proportional bar acts as visual divider (NO hard gray line below!)
            MacroRatioBar(
                carbG: meal.carbG,
                proteinG: meal.proteinG,
                fatG: meal.fatG,
                pct: meal.macroPct
            )

            // Sorted food rows (staple -> oil -> sides already guaranteed by backend)
            VStack(spacing: 10) {
                ForEach(meal.foods) { food in
                    HStack(alignment: .firstTextBaseline) {
                        HStack(alignment: .firstTextBaseline, spacing: 6) {
                            Text(food.name)
                                .font(.app(12.5))
                                .foregroundColor(Palette.textPrimary)
                                .lineLimit(1)
                            Text("\(Int(food.grams.rounded()))g")
                                .font(.num(10.5))
                                .foregroundColor(Palette.textTertiary)
                        }
                        Spacer()
                        Text(AppFormatters.int(food.kcal))
                            .font(.num(12.5, weight: .semibold))
                            .monospacedDigit()
                            .foregroundColor(Palette.textPrimary)
                    }
                }
            }
            .padding(.top, 6)
        }
        .whiteCard(padding: 16, radius: 20)
    }
}

struct EmptyMealSlotCard: View {
    let label: String
    let iconName: String

    var body: some View {
        HStack {
            HStack(spacing: 9) {
                TintedIconTile(systemName: iconName, color: Palette.textTertiary, size: 28, cornerRadius: 8)
                Text(label)
                    .font(.app(13.5, weight: .semibold))
                    .foregroundColor(Palette.textTertiary)
            }
            Spacer()
            Text("尚未记录")
                .font(.app(11))
                .foregroundColor(Palette.textTertiary)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 13)
        .background(
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .fill(Color.white.opacity(0.68))
        )
        .overlay(
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .stroke(Color(hex: 0xD1D1D6), style: StrokeStyle(lineWidth: 1, dash: [4, 3]))
        )
    }
}
