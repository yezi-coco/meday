import SwiftUI

struct MetricCellItem: Identifiable {
    var id: String { label }
    var iconName: String?
    var iconColor: Color = Palette.blue
    let value: String
    var valueColor: Color = Palette.textPrimary
    let label: String
}

/// Unified #F3F4F6 rounded 3-col / 4-col metric strip.
struct MetricGridStrip: View {
    let items: [MetricCellItem]

    var body: some View {
        HStack(spacing: 0) {
            ForEach(Array(items.enumerated()), id: \.element.id) { idx, item in
                if idx > 0 {
                    Rectangle()
                        .fill(Color.black.opacity(0.06))
                        .frame(width: 0.7, height: 30)
                }
                VStack(spacing: 3) {
                    if let icon = item.iconName {
                        Image(systemName: icon)
                            .font(.system(size: 11, weight: .semibold))
                            .foregroundColor(item.iconColor)
                    }
                    Text(item.value)
                        .font(.num(13.5, weight: .bold))
                        .monospacedDigit()
                        .foregroundColor(item.valueColor)
                        .lineLimit(1)
                        .minimumScaleFactor(0.8)
                    Text(item.label)
                        .font(.app(10))
                        .foregroundColor(Palette.textSecondary)
                        .lineLimit(1)
                }
                .frame(maxWidth: .infinity)
                .padding(.horizontal, 3)
            }
        }
        .padding(.vertical, 10)
        .padding(.horizontal, 4)
        .background(
            RoundedRectangle(cornerRadius: 14, style: .continuous)
                .fill(Palette.metricBg)
        )
    }
}

/// Left vertical accent bar Hero KPI column.
struct AccentMetricColumn: View {
    let accentColor: Color
    let value: String
    var unit: String = ""
    let label: String
    var valueSize: CGFloat = 23

    var body: some View {
        HStack(spacing: 10) {
            Capsule()
                .fill(accentColor)
                .frame(width: 3.5, height: 38)
            VStack(alignment: .leading, spacing: 2) {
                HStack(alignment: .firstTextBaseline, spacing: 3) {
                    Text(value)
                        .font(.num(valueSize, weight: .bold))
                        .monospacedDigit()
                        .foregroundColor(Palette.textPrimary)
                        .lineLimit(1)
                        .minimumScaleFactor(0.75)
                    if !unit.isEmpty {
                        Text(unit)
                            .font(.app(10.5))
                            .foregroundColor(Palette.textTertiary)
                    }
                }
                Text(label)
                    .font(.app(10.5))
                    .foregroundColor(Palette.textSecondary)
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
    }
}
