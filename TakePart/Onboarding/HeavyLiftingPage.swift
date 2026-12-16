import SwiftUI

/// Figma 168:287 — "We’ll do the heavy lifting of....?"
struct HeavyLiftingPage: View {
    @Environment(\.designMetrics) private var m
    @Environment(\.swipeOffset) private var swipe

    var body: some View {
        ZStack(alignment: .topLeading) {
            // catto (Figma layer name)
            ArtworkLayer(name: "Wolf", rect: CGRect(x: -77, y: 0, width: 555.991, height: 988))

            LinearGradient(
                stops: [.init(color: .black.opacity(0.6), location: 0),
                        .init(color: .black.opacity(0), location: 0.99592)],
                startPoint: .top, endPoint: .bottom
            )
            .frame(width: 402 * m.s, height: 618 * m.vy)

            ZStack(alignment: .topLeading) {
                Text("TAKE     PRT")
                    .designText(.compactBold, size: 12, tracking: -0.6)
                    .reveal(delay: 0.2, rise: 6)
                    .place(x: 26, y: 38)
                    .accessibilityLabel("Take Part")

                Text("We’ll do the heavy lifting of....?")
                    .designText(.proBold, size: 52, tracking: -3.64)
                    .textReveal(.glyph, delay: 0.3, duration: 1.2)
                    .place(x: 26, y: 116, width: 350)
                    .accessibilityAddTraits(.isHeader)

                Text("Letting people know yuno BALL and didnt larp ur way in.")
                    .designText(.compactRegular, size: 17, tracking: -0.85)
                    .textReveal(.line, delay: 1.0, duration: 0.9)
                    .place(x: 26, y: 333, width: 315)
            }
            .foregroundStyle(.white)
            .offset(x: swipe)
        }
    }
}

#Preview {
    HeavyLiftingPage()
        .ignoresSafeArea()
}
