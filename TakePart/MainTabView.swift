import SwiftUI

enum AppTab: Hashable, CaseIterable, Identifiable {
    case home, recent, trails, settings
    var id: Self { self }

    var title: String {
        switch self {
        case .home: "Home"
        case .recent: "Recent"
        case .trails: "Your Trails"
        case .settings: "Settings"
        }
    }

    /// Symbols from the Figma "Tab Bar - iPhone" instance (outline for the
    /// unselected kit tabs, exactly as the kit specifies).
    var symbol: String {
        switch self {
        case .home: "house.fill"
        case .recent: "clock"
        case .trails: "map"
        case .settings: "gear"
        }
    }
}

/// Figma "Tab Bar - iPhone" (Apple iOS 27 kit, 4 tabs, Light).
///
/// Navigation is the native `TabView`. Its bar is hidden and redrawn by
/// `GlassTabBar` only because the system bar's glass can't be restyled: the
/// replica uses `.clear` Liquid Glass so it reads glassier and less frosted.
struct MainTabView: View {
    @State private var selection: AppTab = Self.startTab

    /// Debug aid: launch with `-startTab trails` to open on a given tab.
    private static var startTab: AppTab {
        #if DEBUG
        switch UserDefaults.standard.string(forKey: "startTab") {
        case "recent": return .recent
        case "trails": return .trails
        case "settings": return .settings
        default: return .home
        }
        #else
        return .home
        #endif
    }

    var body: some View {
        TabView(selection: $selection) {
            Tab(AppTab.home.title, systemImage: AppTab.home.symbol, value: .home) {
                ExploreView()
                    .toolbarVisibility(.hidden, for: .tabBar)
            }
            Tab(AppTab.recent.title, systemImage: AppTab.recent.symbol, value: .recent) {
                ContentUnavailableView("Recent", systemImage: "clock", description: Text("Your latest verified check-ins will show up here."))
                    .toolbarVisibility(.hidden, for: .tabBar)
            }
            Tab(AppTab.trails.title, systemImage: AppTab.trails.symbol, value: .trails) {
                TrailsView()
                    .toolbarVisibility(.hidden, for: .tabBar)
            }
            Tab(AppTab.settings.title, systemImage: AppTab.settings.symbol, value: .settings) {
                ContentUnavailableView("Settings", systemImage: "gear")
                    .toolbarVisibility(.hidden, for: .tabBar)
            }
        }
        .overlay(alignment: .bottom) {
            GlassTabBar(selection: $selection)
        }
        .tint(Color("BrandRed"))
        .preferredColorScheme(.light)
    }
}

/// Replica of the iOS 26/27 floating tab bar, measured from the system bar on
/// iPhone 17: 360×62 capsule, 21pt side inset, 22pt off the bottom edge,
/// items 86pt apart, 95×54 selection capsule.
struct GlassTabBar: View {
    @Binding var selection: AppTab
    @Namespace private var selectionNS

    static let height: CGFloat = 62
    static let bottomGap: CGFloat = 22
    /// Space scroll content needs to clear the bar.
    static let clearance: CGFloat = height + bottomGap - 18

    var body: some View {
        HStack(spacing: 0) {
            ForEach(AppTab.allCases) { tab in
                item(tab)
            }
        }
        .padding(.horizontal, 8)
        .frame(height: Self.height)
        // Faint white tint: still clear glass, but labels hold up over dark/red art.
        .glassEffect(.clear.tint(.white.opacity(0.12)).interactive(), in: .capsule)
        .padding(.horizontal, 21)
        .padding(.bottom, Self.bottomGap)
        .ignoresSafeArea(.container, edges: .bottom)
        .sensoryFeedback(.selection, trigger: selection)
    }

    private func item(_ tab: AppTab) -> some View {
        let selected = tab == selection
        return Button {
            withAnimation(.spring(duration: 0.4, bounce: 0.25)) { selection = tab }
        } label: {
            VStack(spacing: 2) {
                Image(systemName: tab.symbol)
                    .font(.system(size: 20, weight: .medium))
                    .frame(height: 26)
                Text(tab.title)
                    .font(.system(size: 10, weight: .semibold))
            }
            .foregroundStyle(selected ? Color("BrandRed") : Color.primary)
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background {
                if selected {
                    Capsule()
                        .fill(.white.opacity(0.45))
                        .frame(width: 95, height: 54)
                        .matchedGeometryEffect(id: "selection", in: selectionNS)
                }
            }
            .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityLabel(tab.title)
        .accessibilityAddTraits(selected ? [.isButton, .isSelected] : .isButton)
    }
}

#Preview {
    MainTabView()
}
