import SwiftUI

/// Figma 196:2 "iPhone 17 - 20" — the manifesto. Its "Lets go" glass pill is
/// owned by `OnboardingView` so it can rise in after 5s and glide to the next page.
struct ManifestoPage: View {
    @Environment(\.designMetrics) private var m
    @Environment(\.swipeOffset) private var swipe
    @Environment(\.displayScale) private var displayScale

    private let manifesto = """
    Step into a world of verified experiences that unlocks the physical realm without cluttering your digital footprint with performative noise.
    In an age where online clout is easily fabricated and every social platform rewards passive scrolling, TakePart offers a different path. Rather than asking users to prove their lives through endless photo dumps, public check-ins, and algorithm-driven status updates, it creates a grounded ecosystem where real-world presence speaks for itself.\u{0020}

    Every interaction,cryptographic verification, and spatial trigger is intentionally designed to honor authenticity and reward true exploration,allowing users to live in the moment rather than broadcast it.

    The platform serves as an encrypted passport of tangible milestones, secret locations, and earned privileges that invite deeper connection with the physical world. Rather than reducing life’s best moments to disposable social feeds, TakePart emphasizes genuine presence and access, from verified concert attendance to off-the-grid trailheads, encouraging users to actually be there, rather than just appear to be.
    """

    var body: some View {
        ZStack(alignment: .topLeading) {
            // image 45
            ArtworkLayer(name: "Helmet", rect: CGRect(x: -191, y: 0, width: 743.384, height: 874))

            // Rectangle 33 — darkening scrim
            LinearGradient(colors: [.black.opacity(0), .black.opacity(0.45)], startPoint: .top, endPoint: .bottom)
                .frame(width: 402 * m.s, height: 649 * m.vy)

            ZStack(alignment: .topLeading) {
                // Group 2 — eye mark, breathing gently once it lands
                Image("EyeMark")
                    .resizable()
                    .frame(width: 46.1865 * m.s, height: 52.6563 * m.s)
                    .phaseAnimator([0.0, 1.0]) { mark, phase in
                        mark.offset(y: -3 * phase * m.s)
                    } animation: { _ in .easeInOut(duration: 2.6) }
                    .reveal(delay: 0.15, rise: 10)
                    .place(x: 178, y: 51)
                    .accessibilityHidden(true)

                Text("TAKE     PRT")
                    .designText(.compactBold, size: 27, tracking: -1.35)
                    .textReveal(.glyph, delay: 0.35, duration: 0.9)
                    .place(x: 140, y: 148)
                    .accessibilityLabel("Take Part")

                Text(manifesto)
                    .designText(.proDisplayLight, size: 12)
                    .textReveal(.line, delay: 0.7, duration: 1.8)
                    .place(x: 26, y: 210, width: 349)

                // sign-off
                Image("SignoffDash")
                    .resizable()
                    .frame(width: 4.09369 * m.s, height: 0.941187 * m.s)
                    .reveal(delay: 2.3, rise: 0)
                    .place(x: 297, y: 550.15)
                Text("developers")
                    .designText(.rockSalt, size: 12, tracking: -0.84)
                    .foregroundStyle(.white.opacity(201.0 / 255.0))
                    .reveal(delay: 2.3, rise: 6)
                    .place(x: 305.278, y: 536)

                // Line 1 + Studio / Intentional / Architecture
                // Figma: 0.2pt white stroke. A 0.2pt vector rasterises to nothing,
                // so draw one device pixel at the equivalent coverage instead.
                Rectangle()
                    .fill(.white.opacity(min(1, 0.2 * displayScale)))
                    .frame(width: 352.013 * m.s, height: 1 / displayScale)
                    .drawIn(delay: 1.0)
                    .place(x: 25, y: 648.9)
                Text("Studio")
                    .designText(.generalSansMedium, size: 12, tracking: -0.84)
                    .reveal(delay: 1.25)
                    .place(x: 26, y: 655)
                Text("Intentional")
                    .designText(.generalSansMedium, size: 12, tracking: -0.84)
                    .reveal(delay: 1.35)
                    .place(x: 175, y: 690)
                Text("Architecture")
                    .designText(.generalSansMedium, size: 12, tracking: -0.84)
                    .reveal(delay: 1.45)
                    .place(x: 314, y: 690)

                Text("Grid")
                    .designText(.generalSansMedium, size: 205.005, tracking: -14.3504)
                    .reveal(delay: 1.1, rise: 120, blur: 16)
                    // Figma y 641.6; +10 compensates for General Sans' taller
                    // line box on iOS so the glyphs land where Figma draws them.
                    .place(x: 15, y: 651.6)
            }
            .foregroundStyle(.white)
            .offset(x: swipe)
        }
    }
}

#Preview {
    ManifestoPage()
        .ignoresSafeArea()
}
