import SwiftUI
import CoreText

/// Every typeface used in the Figma file. Bundled fonts live in `Resources/Fonts`
/// and are registered at launch by `FontRegistrar`.
enum DesignFont {
    /// SF Pro (system) — Figma "SF Pro" with automatic optical size.
    case proBold, proMedium
    /// SF Pro Display — Figma pins the Display cut even at 12pt, so it is bundled.
    case proDisplayLight, proDisplayBold
    /// SF Compact Display — not a system face on iOS, bundled.
    case compactRegular, compactMedium, compactSemibold, compactBold
    case generalSansMedium
    case rockSalt

    func font(size: CGFloat) -> Font {
        switch self {
        case .proBold:   return .system(size: size, weight: .bold)
        case .proMedium: return .system(size: size, weight: .medium)
        case .proDisplayLight:   return .custom("SFProDisplay-Light", fixedSize: size)
        case .proDisplayBold:    return .custom("SFProDisplay-Bold", fixedSize: size)
        case .compactRegular:    return .custom("SFCompactDisplay-Regular", fixedSize: size)
        case .compactMedium:     return .custom("SFCompactDisplay-Medium", fixedSize: size)
        case .compactSemibold:   return .custom("SFCompactDisplay-Semibold", fixedSize: size)
        case .compactBold:       return .custom("SFCompactDisplay-Bold", fixedSize: size)
        case .generalSansMedium: return .custom("GeneralSans-Medium", fixedSize: size)
        case .rockSalt:          return .custom("RockSalt-Regular", fixedSize: size)
        }
    }
}

enum FontRegistrar {
    static func registerBundledFonts() {
        let urls = ["otf", "ttf"].flatMap { Bundle.main.urls(forResourcesWithExtension: $0, subdirectory: nil) ?? [] }
        for url in urls {
            CTFontManagerRegisterFontsForURL(url as CFURL, .process, nil)
        }
    }
}

extension View {
    /// Figma text style: family + size + letter spacing, scaled with the design canvas.
    func designText(_ font: DesignFont, size: CGFloat, tracking: CGFloat = 0) -> some View {
        modifier(DesignTextModifier(font: font, size: size, tracking: tracking))
    }
}

private struct DesignTextModifier: ViewModifier {
    let font: DesignFont
    let size: CGFloat
    let tracking: CGFloat
    @Environment(\.designMetrics) private var m

    func body(content: Content) -> some View {
        content
            .font(font.font(size: size * m.s))
            .kerning(tracking * m.s) // CSS letter-spacing == per-glyph kerning
    }
}
