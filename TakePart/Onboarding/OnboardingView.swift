import SwiftUI

enum OnboardingPage: Int, CaseIterable {
    case manifesto, heavyLifting, validate

    /// Lets go → 168:287 → How? → 159:274 → Why? → Home (onboarding finishes).
    var next: OnboardingPage? { OnboardingPage(rawValue: rawValue + 1) }

    var previous: OnboardingPage? { OnboardingPage(rawValue: rawValue - 1) }

    var ctaTitle: String {
        switch self {
        case .manifesto: "Lets go"
        case .heavyLifting: "How?"
        case .validate: "Why?"
        }
    }

    /// Top-leading corner of the 105×53 glass pill in Figma.
    var ctaOrigin: CGPoint {
        switch self {
        case .manifesto: CGPoint(x: 149, y: 581)
        case .heavyLifting, .validate: CGPoint(x: 271, y: 758)
        }
    }

    var showsDots: Bool { self != .manifesto }
    var dotsX: CGFloat { self == .validate ? 27 : 26 }
    var dotInactive: Color {
        self == .validate
            ? Color(red: 217 / 255, green: 217 / 255, blue: 217 / 255).opacity(0.2)
            : Color.black.opacity(0.2)
    }
}

struct OnboardingView: View {
    /// Called when "Why?" is tapped on the last page.
    var onFinish: () -> Void = {}

    @State private var page: OnboardingPage = Self.initialPage
    @State private var ctaVisible = false
    @State private var drag: CGFloat = 0
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    /// How long the manifesto is left to breathe before the CTA rises in.
    private let manifestoCTADelay: Duration = .seconds(5)

    /// Debug aid: launch with `-onboardingStartPage 1` to open a specific page.
    private static var initialPage: OnboardingPage {
        #if DEBUG
        OnboardingPage(rawValue: UserDefaults.standard.integer(forKey: "onboardingStartPage")) ?? .manifesto
        #else
        .manifesto
        #endif
    }

    var body: some View {
        GeometryReader { geo in
            let m = DesignMetrics(size: geo.size)

            ZStack(alignment: .topLeading) {
                // Explicit zIndex: without it SwiftUI re-inserts the outgoing
                // page at the bottom of the stack and it vanishes mid-transition.
                pageContent
                    .id(page)
                    .transition(OnboardingPageTransition())
                    .zIndex(Double(page.rawValue))

                if page.showsDots {
                    PageDots(current: page.rawValue, inactive: page.dotInactive)
                        .offset(x: drag * 0.6)
                        .place(x: page.dotsX, y: 779)
                        .transition(.opacity.combined(with: .offset(y: 12)))
                        .zIndex(10)
                }

                ctaButton(m)
                    .zIndex(11)
            }
            .frame(width: geo.size.width, height: geo.size.height, alignment: .topLeading)
            .background(.black)
            .clipped()
            .environment(\.designMetrics, m)
            .environment(\.swipeOffset, drag)
            .contentShape(.rect)
            .gesture(swipe)
        }
        .ignoresSafeArea()
        .statusBarHidden()
        .preferredColorScheme(.dark)
        .sensoryFeedback(.impact(flexibility: .soft, intensity: 0.8), trigger: page)
        .sensoryFeedback(.impact(weight: .light), trigger: ctaVisible) { _, visible in visible }
        .task(id: page) { await scheduleCTA() }    }

    @ViewBuilder
    private var pageContent: some View {
        switch page {
        case .manifesto: ManifestoPage()
        case .heavyLifting: HeavyLiftingPage()
        case .validate: ValidatePage()
        }
    }

    // MARK: CTA — one Liquid Glass pill that persists across pages

    private func ctaButton(_ m: DesignMetrics) -> some View {
        let origin = page.ctaOrigin
        // Parked fully below the bottom edge until it is time to show.
        let parked = m.size.height - origin.y * m.vy + 24

        return Button(action: advance) {
            ZStack {
                ctaLabel
                    .id(page)
                    .transition(.blurReplace)
            }
            .frame(width: 105 * m.s, height: 53 * m.s)
            .contentShape(.capsule)
        }
        .buttonStyle(.plain)
        // `.clear` glass: less blur/frost than `.regular`, so the artwork reads
        // through with stronger refraction at the edges. A faint #D9D9D9 tint
        // (Figma's fill, at half strength) keeps the label legible.
        .glassEffect(
            .clear
                .tint(Color(red: 217 / 255, green: 217 / 255, blue: 217 / 255).opacity(0.1))
                .interactive(),
            in: .capsule
        )
        .offset(y: ctaVisible ? 0 : parked)
        .offset(x: drag * 0.6)
        .place(x: origin.x, y: origin.y)
        .disabled(!ctaVisible)
        .accessibilityHidden(!ctaVisible)
    }

    @ViewBuilder
    private var ctaLabel: some View {
        switch page {
        case .manifesto:
            Text(page.ctaTitle)
                .designText(.proDisplayBold, size: 12)
                .foregroundStyle(.white)
        case .heavyLifting:
            Text(page.ctaTitle)
                .designText(.proMedium, size: 17, tracking: -1.19)
                .foregroundStyle(.black)
        case .validate:
            Text(page.ctaTitle)
                .designText(.proMedium, size: 17, tracking: -1.19)
                .foregroundStyle(.white)
        }
    }

    private func scheduleCTA() async {
        guard page == .manifesto else {
            if !ctaVisible { withAnimation(.spring(duration: 0.7, bounce: 0.25)) { ctaVisible = true } }
            return
        }
        if ctaVisible {
            withAnimation(.smooth(duration: 0.4)) { ctaVisible = false }
        }
        try? await Task.sleep(for: manifestoCTADelay)
        guard !Task.isCancelled, page == .manifesto else { return }
        // The rise: a soft, slightly bouncy spring from below the screen edge.
        withAnimation(reduceMotion ? .easeOut(duration: 0.3) : .spring(duration: 0.85, bounce: 0.28)) {
            ctaVisible = true
        }
    }

    // MARK: Navigation

    private func advance() {
        if let next = page.next { go(to: next) } else { onFinish() }
    }

    private func go(to target: OnboardingPage) {
        guard target != page else { return }
        withAnimation(.smooth(duration: 0.75)) { page = target }
    }

    private var swipe: some Gesture {
        DragGesture(minimumDistance: 14)
            .onChanged { value in
                let dx = value.translation.width
                guard abs(dx) > abs(value.translation.height) else { return }
                let canMove = dx < 0 || page.previous != nil
                // Rubber-band: content follows the finger with resistance.
                drag = dx * (canMove ? 0.35 : 0.12)
            }
            .onEnded { value in
                let dx = value.predictedEndTranslation.width
                if dx < -140 {
                    advance() // swiping forward on the last page finishes, like "Why?"
                } else if dx > 140, let previous = page.previous {
                    go(to: previous)
                }
                withAnimation(.spring(duration: 0.5, bounce: 0.3)) { drag = 0 }
            }
    }
}

#Preview {
    OnboardingView()
}
