import SwiftUI

/// Persistent meal slot card implementing Scheme C silky in-place accordion fold/expand.
/// The card container stays mounted across day switches; only inner food details fold smoothly.
struct MealSlotCardView: View {
    let typeCode: String
    let label: String
    let iconName: String
    let meal: MealDTO?

    private var isEmpty: Bool { meal == nil }

    private var iconBg: Color {
        switch typeCode {
        case "breakfast": return Palette.orange
        case "lunch": return Palette.sky
        case "afternoonTea": return Palette.teal
        case "dinner": return Palette.indigo
        default: return Palette.blue
        }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            // Persistent header row (fixed 32pt height for zero jitter)
            HStack(spacing: 10) {
                Image(systemName: iconName)
                    .font(.system(size: isEmpty ? 13.5 : 15, weight: .semibold))
                    .foregroundColor(isEmpty ? Palette.textTertiary : .white)
                    .frame(width: 32, height: 32)
                    .background(
                        RoundedRectangle(cornerRadius: isEmpty ? 9 : 16, style: .continuous)
                            .fill(isEmpty ? Palette.metricBg : iconBg)
                    )

                Text(label)
                    .font(.app(isEmpty ? 14 : 15, weight: isEmpty ? .semibold : .bold))
                    .foregroundColor(isEmpty ? Palette.textTertiary : Palette.textPrimary)

                Spacer()

                ZStack(alignment: .trailing) {
                    if let meal {
                        HStack(alignment: .firstTextBaseline, spacing: 3) {
                            Text(AppFormatters.int(meal.kcal))
                                .font(.num(20, weight: .bold))
                                .monospacedDigit()
                                .foregroundColor(Palette.textPrimary)
                                .contentTransition(.numericText())
                            Text("kcal")
                                .font(.app(11))
                                .foregroundColor(Palette.textTertiary)
                        }
                        .transition(.opacity.combined(with: .scale(scale: 0.94, anchor: .trailing)))
                    } else {
                        Text("尚未记录")
                            .font(.app(11.5))
                            .foregroundColor(Palette.textTertiary)
                            .transition(.opacity)
                    }
                }
            }
            .frame(height: 32)

            // Smoothly folded/expanded meal details
            if let meal {
                VStack(alignment: .leading, spacing: 11) {
                    MacroRatioBar(
                        carbG: meal.carbG,
                        proteinG: meal.proteinG,
                        fatG: meal.fatG,
                        pct: meal.macroPct
                    )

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
                                    .contentTransition(.numericText())
                            }
                        }
                    }
                    .padding(.top, 4)
                }
                .padding(.top, 11)
                .clipped()
                .transition(.opacity.combined(with: .offset(y: -4)))
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, isEmpty ? 13 : 16)
        .background(
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .fill(isEmpty ? Color.white.opacity(0.68) : Palette.card)
                .shadow(color: Color.black.opacity(isEmpty ? 0 : 0.035), radius: 10, x: 0, y: 3)
        )
        .overlay(
            RoundedRectangle(cornerRadius: 20, style: .continuous)
                .stroke(
                    isEmpty ? Color(hex: 0xD1D1D6) : Color.black.opacity(0.025),
                    style: StrokeStyle(lineWidth: isEmpty ? 1 : 0.5, dash: isEmpty ? [4, 3] : [])
                )
        )
        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
    }
}
