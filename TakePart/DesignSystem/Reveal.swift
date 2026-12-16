import SwiftUI

// MARK: - Element reveal (fade + de-blur + rise, staggered by delay)

extension View {
    /// The staggered "focus-in" entrance used across onboarding: each layer
    /// fades up from a soft blur, timed by `delay`.
    func reveal(delay: Double, rise: CGFloat = 14, blur: CGFloat = 10) -> some View {
        modifier(RevealModifier(delay: delay, rise: rise, blur: blur))
    }

    /// Sticker pop: scales in from small with an overshoot and a little twist.
    func popIn(delay: Double, twist: Double = -12) -> some View {
        modifier(PopInModifier(delay: delay, twist: twist))
    }

    /// Draws a horizontal rule in from its leading edge.
    func drawIn(delay: Double) -> some View {
        modifier(DrawInModifier(delay: delay))
    }

    /// Per-line or per-glyph text reveal driven by `BlurRevealRenderer`.
    func textReveal(_ unit: BlurRevealRenderer.Unit, delay: Double, duration: Double) -> some View {
        modifier(TextRevealModifier(unit: unit, delay: delay, duration: duration))
    }
}

private struct RevealModifier: ViewModifier {
    let delay: Double, rise: CGFloat, blur: CGFloat
    @State private var shown = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        let settled = shown || reduceMotion
        content
            .opacity(shown ? 1 : 0)
            .blur(radius: settled ? 0 : blur)
            .offset(y: settled ? 0 : rise)
            .onAppear {
                withAnimation(.spring(duration: 0.9, bounce: 0.12).delay(delay)) { shown = true }
            }
    }
}

private struct PopInModifier: ViewModifier {
    let delay: Double, twist: Double
    @State private var shown = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        let settled = shown || reduceMotion
        content
            .opacity(shown ? 1 : 0)
            .scaleEffect(settled ? 1 : 0.4)
            .rotationEffect(.degrees(settled ? 0 : twist))
            .onAppear {
                withAnimation(.spring(duration: 0.7, bounce: 0.45).delay(delay)) { shown = true }
            }
    }
}

private struct DrawInModifier: ViewModifier {
    let delay: Double
    @State private var shown = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        content
            .scaleEffect(x: shown || reduceMotion ? 1 : 0, anchor: .leading)
            .opacity(shown ? 1 : 0)
            .onAppear {
                withAnimation(.easeOut(duration: 1.1).delay(delay)) { shown = true }
            }
    }
}

private struct TextRevealModifier: ViewModifier {
    let unit: BlurRevealRenderer.Unit
    let delay: Double, duration: Double
    @State private var progress: Double = 0
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    func body(content: Content) -> some View {
        content
            .textRenderer(BlurRevealRenderer(progress: reduceMotion ? 1 : progress, unit: unit))
            .onAppear {
                withAnimation(.linear(duration: duration).delay(delay)) { progress = 1 }
            }
    }
}

// MARK: - Text renderer

/// Reveals text one line (paragraphs) or one glyph (headlines) at a time:
/// each unit eases out of a blur while rising into place.
struct BlurRevealRenderer: TextRenderer, Animatable {
    enum Unit { case line, glyph }

    var progress: Double
    var unit: Unit
    /// Share of the timeline spent staggering the start times.
    var spread: Double = 0.6
    var blur: CGFloat = 8
    var rise: CGFloat = 10

    var animatableData: Double {
        get { progress }
        set { progress = newValue }
    }

    func draw(layout: Text.Layout, in ctx: inout GraphicsContext) {
        switch unit {
        case .line:
            let lines = Array(layout)
            for (i, line) in lines.enumerated() {
                var c = ctx
                apply(&c, t: local(i, of: lines.count))
                c.draw(line)
            }
        case .glyph:
            let glyphs = layout.flatMap { $0 }.flatMap { $0 }
            for (i, glyph) in glyphs.enumerated() {
                var c = ctx
                apply(&c, t: local(i, of: glyphs.count))
                c.draw(glyph)
            }
        }
    }

    private func local(_ i: Int, of n: Int) -> Double {
        let start = n > 1 ? spread * Double(i) / Double(n - 1) : 0
        let t = min(max((progress - start) / (1 - spread), 0), 1)
        return 1 - pow(1 - t, 3) // easeOutCubic
    }

    private func apply(_ c: inout GraphicsContext, t: Double) {
        guard t < 1 else { return }
        c.opacity = t
        c.addFilter(.blur(radius: (1 - t) * blur))
        c.translateBy(x: 0, y: (1 - t) * rise)
    }
}

// MARK: - Page transition

/// Cross-dissolve through a blur with a slight zoom — the new page settles in
/// from 108%, the outgoing one recedes to 97%.
struct OnboardingPageTransition: Transition {
    func body(content: Content, phase: TransitionPhase) -> some View {
        content
            .opacity(phase.isIdentity ? 1 : 0)
            .blur(radius: phase.isIdentity ? 0 : 18)
            .scaleEffect(phase == .willAppear ? 1.08 : phase == .didDisappear ? 0.97 : 1)
    }
}
