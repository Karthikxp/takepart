import SwiftUI

/// Onboarding → app. Not persisted yet, so onboarding shows on every launch
/// while it's being designed; swap `@State` for `@AppStorage("hasOnboarded")` to ship.
struct RootView: View {
    @State private var hasOnboarded = Self.skipOnboarding

    var body: some View {
        ZStack {
            if hasOnboarded {
                MainTabView()
                    .transition(OnboardingPageTransition())
                    .zIndex(1)
            } else {
                OnboardingView {
                    withAnimation(.smooth(duration: 0.85)) { hasOnboarded = true }
                }
                .transition(OnboardingPageTransition())
                .zIndex(0)
            }
        }
        .background(.black)
    }

    /// Debug aid: launch with `-skipOnboarding YES` to open straight on Home.
    private static var skipOnboarding: Bool {
        #if DEBUG
        UserDefaults.standard.bool(forKey: "skipOnboarding")
        #else
        false
        #endif
    }
}
