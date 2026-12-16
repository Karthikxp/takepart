import SwiftUI

/// Figma "Group 18": five 11pt dots, the current page stretched into a 30pt pill.
struct PageDots: View {
    var count = 5
    let current: Int
    let inactive: Color
    @Environment(\.designMetrics) private var m

    var body: some View {
        HStack(spacing: 4.25 * m.s) {
            ForEach(0..<count, id: \.self) { i in
                Capsule()
                    .fill(i == current ? Color.black.opacity(0.66) : inactive)
                    .frame(width: (i == current ? 30 : 11) * m.s, height: 11 * m.s)
            }
        }
        .animation(.spring(duration: 0.55, bounce: 0.3), value: current)
        .accessibilityElement()
        .accessibilityLabel("Page \(current + 1) of \(count)")
    }
}
