import SwiftUI

/// Maps a Figma frame onto the real screen. Onboarding frames are 402×874
/// (iPhone 17, 1:1 on that device); other frames pass their own canvas size.
struct DesignMetrics {
    static let reference = CGSize(width: 402, height: 874)

    var size: CGSize = DesignMetrics.reference
    /// The Figma frame size the design values are expressed in.
    var canvas: CGSize = DesignMetrics.reference

    /// Horizontal / typographic scale.
    var s: CGFloat { size.width / canvas.width }
    /// Vertical position scale (Figma uses %-of-height constraints for most layers).
    var vy: CGFloat { size.height / canvas.height }

    /// Metrics for a vertically scrolling page: y scales with width, like x.
    static func scrolling(width: CGFloat, canvasWidth: CGFloat) -> DesignMetrics {
        let s = width / canvasWidth
        return DesignMetrics(size: CGSize(width: width, height: 1000 * s),
                             canvas: CGSize(width: canvasWidth, height: 1000))
    }
}

extension EnvironmentValues {
    @Entry var designMetrics = DesignMetrics()
    /// Live horizontal drag of the onboarding pager, already rubber-banded.
    @Entry var swipeOffset: CGFloat = 0
}

extension View {
    /// Places a layer at its Figma (x, y) inside a top-leading `ZStack`.
    /// - width: Figma fixed text-box width; `nil` means auto-width (no wrapping).
    func place(x: CGFloat, y: CGFloat, width: CGFloat? = nil, alignment: Alignment = .topLeading) -> some View {
        modifier(PlaceModifier(x: x, y: y, width: width, alignment: alignment))
    }
}

private struct PlaceModifier: ViewModifier {
    let x: CGFloat, y: CGFloat
    let width: CGFloat?
    let alignment: Alignment
    @Environment(\.designMetrics) private var m

    func body(content: Content) -> some View {
        Group {
            if let width {
                content
                    .fixedSize(horizontal: false, vertical: true)
                    .frame(width: width * m.s, alignment: alignment)
            } else {
                content.fixedSize()
            }
        }
        .offset(x: x * m.s, y: y * m.vy)
    }
}

/// A full-bleed artwork layer positioned with its Figma rect, plus a slow
/// Ken Burns drift and a parallax response to the pager drag.
struct ArtworkLayer: View {
    let name: String
    let rect: CGRect
    @Environment(\.designMetrics) private var m
    @Environment(\.swipeOffset) private var swipe
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var drift = false

    var body: some View {
        Image(name)
            .resizable()
            .scaledToFill()
            .frame(width: rect.width * m.s, height: rect.height * m.vy)
            .clipped()
            .scaleEffect(drift ? 1.06 : 1.0)
            .offset(x: rect.minX * m.s + max(-36, min(36, swipe * 0.3)), y: rect.minY * m.vy)
            .accessibilityHidden(true)
            .onAppear {
                guard !reduceMotion else { return }
                withAnimation(.easeInOut(duration: 18).repeatForever(autoreverses: true)) { drift = true }
            }
    }
}
