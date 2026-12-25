import SwiftUI

struct DayDetailSheet: View {
    let day: DayItemDTO
    let target: TargetDTO
    let onJumpToToday: () -> Void

    private var pct: Int {
        guard target.kcal > 0 else { return 0 }
        return Int(((day.intakeKcal / target.kcal) * 100).rounded())
    }

    private var ringColor: Color {
        Palette.heatColor(for: day.heatState)
    }

    private var badgeBg: Color {
        switch day.heatState {
        case "good": return Palette.greenBg
        case "warn": return Palette.amberBg
        case "over": return Palette.redBg
        default: return Palette.metricBg
        }
    }

    var body: some View {
        VStack(spacing: 16) {
            HStack {
                VStack(alignment: .leading, spacing: 3) {
                    Text(formattedDateTitle)
                        .font(.app(17, weight: .bold))
                        .foregroundColor(Palette.textPrimary)
                    Text("\(day.isUnusable ? "未齐三餐" : "完整日（三餐齐全）") · 消耗 \(AppFormatters.int(day.burnRefKcal)) kcal")
                        .font(.app(11.5))
                        .foregroundColor(Palette.textSecondary)
                }
                Spacer()
                Text("摄入 \(pct)%")
                    .font(.app(11.5, weight: .semibold))
                    .foregroundColor(Palette.heatDeepColor(for: day.heatState))
                    .padding(.horizontal, 10)
                    .padding(.vertical, 5)
                    .background(Capsule().fill(badgeBg))
            }

            HStack(spacing: 18) {
                ZStack {
                    Circle().stroke(Color(hex: 0xEFEFF4), lineWidth: 9)
                    Circle()
                        .trim(from: 0, to: min(1, target.kcal > 0 ? day.intakeKcal / target.kcal : 0))
                        .stroke(ringColor, style: StrokeStyle(lineWidth: 9, lineCap: .round))
                        .rotationEffect(.degrees(-90))
                    VStack(spacing: 1) {
                        Text(AppFormatters.int(day.intakeKcal))
                            .font(.num(20, weight: .bold))
                            .foregroundColor(Palette.textPrimary)
                        Text("/ \(AppFormatters.int(target.kcal))")
                            .font(.num(10))
                            .foregroundColor(Palette.textTertiary)
                    }
                }
                .frame(width: 94, height: 94)

                VStack(spacing: 10) {
                    macroRow("碳水", actual: day.macrosG.carb, target: target.carbG, color: Palette.green)
                    macroRow("蛋白质", actual: day.macrosG.protein, target: target.proteinG, color: Palette.red)
                    macroRow("脂肪", actual: day.macrosG.fat, target: target.fatG, color: Palette.amber)
                }
                .frame(maxWidth: .infinity)
            }

            Text(summaryAdvice)
                .font(.app(12))
                .foregroundColor(Palette.textSecondary)
                .frame(maxWidth: .infinity, alignment: .leading)
                .padding(12)
                .background(RoundedRectangle(cornerRadius: 13).fill(Palette.metricBg))

            Button(action: onJumpToToday) {
                HStack(spacing: 6) {
                    Text("跳转「今日」查看当日餐食")
                        .font(.app(14, weight: .semibold))
                    Image(systemName: "arrow.right")
                        .font(.system(size: 13, weight: .semibold))
                }
                .foregroundColor(.white)
                .frame(maxWidth: .infinity)
                .frame(height: 46)
                .background(RoundedRectangle(cornerRadius: 14, style: .continuous).fill(Palette.blue))
                .shadow(color: Palette.blue.opacity(0.25), radius: 10, x: 0, y: 5)
            }
            .buttonStyle(.plain)
        }
        .padding(.horizontal, 20)
        .padding(.top, 16)
        .padding(.bottom, 12)
        .presentationDetents([.height(360)])
        .presentationDragIndicator(.visible)
        .presentationCornerRadius(26)
    }

    private func macroRow(_ title: String, actual: Double, target: Double, color: Color) -> some View {
        let ratio = target > 0 ? actual / target : 0
        return VStack(spacing: 3) {
            HStack {
                Text(title).font(.app(11.5)).foregroundColor(Palette.textSecondary)
                Spacer()
                Text("\(Int(actual.rounded())) / \(Int(target.rounded()))g")
                    .font(.num(11.5, weight: .semibold))
                    .foregroundColor(ratio > 1.02 ? Palette.redDeep : Palette.textPrimary)
            }
            GeometryReader { geo in
                ZStack(alignment: .leading) {
                    Capsule().fill(Color(hex: 0xEFEFF4))
                    Capsule().fill(color).frame(width: geo.size.width * CGFloat(min(1, max(0, ratio))))
                }
            }
            .frame(height: 6)
        }
    }

    private var formattedDateTitle: String {
        if let d = AppFormatters.parseISO(day.date) {
            return AppFormatters.monthDayWeekday.string(from: d)
        }
        return day.date
    }

    private var summaryAdvice: String {
        let diff = day.intakeKcal - target.kcal
        if day.isUnusable {
            return "当日未齐早/中/晚三餐，统计口径已自动排除。"
        }
        if diff <= 0 {
            return "当日热量低于计划 \(AppFormatters.int(abs(diff))) kcal，达成控卡目标。"
        }
        if day.burnRefKcal > 0 && day.intakeKcal <= day.burnRefKcal {
            return "热量超出计划 \(AppFormatters.int(diff)) kcal，但仍低于折算消耗 \(AppFormatters.int(day.burnRefKcal)) kcal。"
        }
        return "热量超出计划 \(AppFormatters.int(diff)) kcal，高于参考消耗。"
    }
}
