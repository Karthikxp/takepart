import SwiftUI

/// Figma 159:274 — "WE VALIDATE EVERYTHING!" / "WE BACK YOUR EXPLORATIONS"
struct ValidatePage: View {
    @Environment(\.designMetrics) private var m
    @Environment(\.swipeOffset) private var swipe

    var body: some View {
        ZStack(alignment: .topLeading) {
            // "2 1"
            ArtworkLayer(name: "Cat", rect: CGRect(x: -45, y: 0, width: 491.625, height: 874))

            // 208:106 — bottom scrim (gradient flipped vertically)
            LinearGradient(
                stops: [.init(color: .black.opacity(0), location: 0.00408),
                        .init(color: .black.opacity(0.6), location: 1)],
                startPoint: .top, endPoint: .bottom
            )
            .frame(width: 402 * m.s, height: 618 * m.vy)
            .offset(y: 343 * m.vy)

            ZStack(alignment: .topLeading) {
                Text("TAKE     PRT")
                    .designText(.compactBold, size: 12, tracking: -0.6)
                    .reveal(delay: 0.2, rise: 6)
                    .place(x: 26, y: 38)
                    .accessibilityLabel("Take Part")

                Text("WE VALIDATE EVERYTHING!")
                    .designText(.proBold, size: 52, tracking: -3.64)
                    .multilineTextAlignment(.center)
                    .textReveal(.glyph, delay: 0.3, duration: 1.1)
                    .place(x: 43, y: 88, width: 315, alignment: .top)
                    .accessibilityAddTraits(.isHeader)

                Text("You know ball only if you’ve seen the ball")
                    .designText(.compactSemibold, size: 17, tracking: -0.85)
                    .reveal(delay: 0.85)
                    .place(x: 26, y: 240, width: 280)

                // 168:311 — treasure chest sticker, rotated 9°
                Image("Chest")
                    .resizable()
                    .frame(width: 58.5789 * m.s, height: 60.1955 * m.s)
                    .rotationEffect(.degrees(9))
                    .frame(width: 67.3 * m.s, height: 68.7 * m.s)
                    .popIn(delay: 1.05, twist: -20)
                    .place(x: 321, y: 241)
                    .accessibilityHidden(true)

                Text("Then you")
                    .designText(.compactSemibold, size: 17, tracking: -0.85)
                    .reveal(delay: 1.15)
                    .place(x: 234, y: 289)

                Text("Own the official  braggin rights")
                    .designText(.compactMedium, size: 12, tracking: -0.6)
                    .multilineTextAlignment(.trailing)
                    .fixedSize()
                    .reveal(delay: 1.3)
                    .place(x: 140, y: 320, width: 158, alignment: .trailing)

                Text("WE BACK YOUR EXPLORATIONS")
                    .designText(.proBold, size: 52, tracking: -3.64)
                    .textReveal(.glyph, delay: 1.45, duration: 1.2)
                    .place(x: 26, y: 409, width: 350)
                    .accessibilityAddTraits(.isHeader)

                Text("To make sure you are rewarded for being a loyal supporter and get you them")
                    .designText(.compactMedium, size: 12, tracking: -0.6)
                    .reveal(delay: 2.2)
                    .place(x: 97, y: 564, width: 277)

                // 208:114 — cash sticker
                Image("Cash")
                    .resizable()
                    .frame(width: 49.4276 * m.s, height: 42.9691 * m.s)
                    .popIn(delay: 2.35, twist: 16)
                    .place(x: 181, y: 589)
                    .accessibilityHidden(true)

                Text("sweeeeeeeet incentives from brands")
                    .designText(.compactMedium, size: 22, tracking: -1.1)
                    .multilineTextAlignment(.trailing)
                    .textReveal(.line, delay: 2.45, duration: 0.8)
                    .place(x: 173, y: 602, width: 188, alignment: .trailing)
            }
            .foregroundStyle(.white)
            .offset(x: swipe)
        }
    }
}

#Preview {
    ValidatePage()
        .ignoresSafeArea()
}
