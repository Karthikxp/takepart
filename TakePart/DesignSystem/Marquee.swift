import SwiftUI

/// An endlessly looping, slowly drifting strip. `content` lays out one period
/// of items in design points (top-leading); copies are tiled so the loop is seamless.
/// Touch-and-drag scrubs it; letting go resumes the drift from where you left it.
struct Marquee<Content: View>: View {
    /// Width of one repeat of `content`, in design points.
    let period: CGFloat
    /// Height of the strip, in design points.
    let height: CGFloat
    /// Drift speed in design points per second (positive = moves left).
    var speed: CGFloat = 16
    /// Design x of the first copy at launch, so frame 0 matches Figma.
    var startX: CGFloat = 0
    @ViewBuilder let content: () -> Content

    @Environment(\.designMetrics) private var m
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    @State private var anchorDate = Date.now
    @State private var anchorShift: CGFloat = 0
    @State private var dragTranslation: CGFloat?

    var body: some View {
        TimelineView(.animation(paused: dragTranslation != nil)) { context in
            let shift = currentShift(at: context.date)
            // Enough copies to cover the screen whichever way it has drifted.
            let copies = Int(ceil((m.size.width / m.s) / period)) + 2
            let phase = shift.truncatingRemainder(dividingBy: period)
            let base = startX - (phase < 0 ? phase + period : phase) - period

            ZStack(alignment: .topLeading) {
                ForEach(0..<copies, id: \.self) { i in
                    content()
                        .offset(x: (base + CGFloat(i) * period) * m.s)
                }
            }
            .frame(width: m.size.width, height: height * m.s, alignment: .topLeading)
        }
        .clipped()
        .contentShape(.rect)
        .simultaneousGesture(scrub)
    }

    private var velocity: CGFloat { reduceMotion ? 0 : speed }

    private func currentShift(at date: Date) -> CGFloat {
        if let dragTranslation { return anchorShift - dragTranslation / m.s }
        return anchorShift + CGFloat(date.timeIntervalSince(anchorDate)) * velocity
    }

    private var scrub: some Gesture {
        DragGesture(minimumDistance: 8)
            .onChanged { value in
                if dragTranslation == nil {
                    anchorShift = currentShift(at: .now) // freeze where it is
                }
                dragTranslation = value.translation.width
            }
            .onEnded { value in
                anchorShift -= value.translation.width / m.s
                anchorDate = .now
                dragTranslation = nil
            }
    }
}
