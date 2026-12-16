import SwiftUI

/// Figma 220:2153 "redbull A OKK" — the Home / explore feed.
/// Static content for now; the models below are the shape the backend will fill.
struct ExploreView: View {
    /// The Figma frame is 365pt wide (a scaled iPhone 17 frame).
    static let canvasWidth: CGFloat = 365
    static let visitsTop: CGFloat = 665
    static var contentHeight: CGFloat {
        let n = CGFloat(Visit.samples.count)
        return visitsTop + n * Visit.height + (n - 1) * Visit.spacing
    }

    var body: some View {
        GeometryReader { geo in
            let m = DesignMetrics.scrolling(width: geo.size.width, canvasWidth: Self.canvasWidth)

            ScrollView(.vertical) {
                ZStack(alignment: .topLeading) {
                    // friend list — looping strip of friends' latest posts
                    Marquee(period: FriendPost.period, height: 255, speed: 14, startX: -138) {
                        FriendStrip()
                    }
                    .place(x: 0, y: 58)

                    // Group 29 — "Your Friends" tag, drawn over the strip
                    YourFriendsTag()
                        .place(x: -17, y: 60)

                    Text("The contenders are in.")
                        .designText(.proBold, size: 17, tracking: -1.19)
                        .foregroundStyle(Color("BrandRed"))
                        .place(x: 26, y: 317)

                    // contentender — looping carousel of today's hyped spots
                    // Figma 231:2354 — strip now starts 9pt left of the screen edge
                    Marquee(period: Spot.period, height: 328, speed: 20, startX: -9) {
                        SpotStrip()
                    }
                    .place(x: 0, y: 337)

                    // card 1, card 2 … — latest places people visited, 20pt apart
                    ForEach(Array(Visit.samples.enumerated()), id: \.element.id) { i, visit in
                        VisitCard(visit: visit)
                            .place(x: 4, y: Self.visitsTop + CGFloat(i) * (Visit.height + Visit.spacing))
                    }
                }
                .frame(width: geo.size.width, height: Self.contentHeight * m.s, alignment: .topLeading)
                .environment(\.designMetrics, m)
            }
            .scrollIndicators(.hidden)
            .contentMargins(.bottom, GlassTabBar.clearance, for: .scrollContent) // scroll clear of the tab bar
            .ignoresSafeArea(.container, edges: .top) // Figma y is measured from the screen top
        }
        .background(Color.white)
    }
}

// MARK: - Your Friends

private struct YourFriendsTag: View {
    @Environment(\.designMetrics) private var m

    var body: some View {
        ZStack(alignment: .topLeading) {
            Rectangle()
                .fill(Color("BrandRed"))
                .frame(width: 116.847 * m.s, height: 19.4745 * m.s)
            Text("Your Friends")
                .designText(.proBold, size: 13.747, tracking: -0.9623)
                .foregroundStyle(.white)
                .fixedSize()
                .offset(x: 29.785 * m.s, y: 1.1445 * m.s)
        }
    }
}

struct FriendPost: Identifiable {
    let id = UUID()
    let photo: String
    let avatar: String
    /// Rotated photo: bounding box origin (design pts, within one period) and unrotated size.
    let photoOrigin: CGPoint, photoBox: CGSize, photoSize: CGSize
    let avatarOrigin: CGPoint, avatarBox: CGSize, avatarSize: CGSize
    let rotation: Double

    /// One loop of the strip: the four friends sit ~169pt apart.
    static let period: CGFloat = 677

    static let samples: [FriendPost] = [
        FriendPost(photo: "FriendPost4", avatar: "Avatar37",
                   photoOrigin: CGPoint(x: 0, y: 11.57), photoBox: CGSize(width: 171.323, height: 243.43),
                   photoSize: CGSize(width: 155.437, height: 233.156),
                   avatarOrigin: CGPoint(x: 48.92, y: 1.51), avatarBox: CGSize(width: 38.284, height: 39.291),
                   avatarSize: CGSize(width: 35.799, height: 36.884), rotation: -4),
        FriendPost(photo: "FriendMoto", avatar: "AvatarNitro",
                   photoOrigin: CGPoint(x: 159.66, y: 11.57), photoBox: CGSize(width: 186.837, height: 239.821),
                   photoSize: CGSize(width: 171.32, height: 228.427),
                   avatarOrigin: CGPoint(x: 237.78, y: 0), avatarBox: CGSize(width: 39.327, height: 38.802),
                   avatarSize: CGSize(width: 36.884, height: 36.318), rotation: 4),
        FriendPost(photo: "FriendBottles", avatar: "AvatarHero",
                   photoOrigin: CGPoint(x: 338.4, y: 23.47), photoBox: CGSize(width: 169.352, height: 221.408),
                   photoSize: CGSize(width: 161.917, height: 215.889),
                   avatarOrigin: CGPoint(x: 400.66, y: 6.53), avatarBox: CGSize(width: 37.064, height: 38.11),
                   avatarSize: CGSize(width: 35.799, height: 36.884), rotation: -2),
        FriendPost(photo: "FriendPost3", avatar: "Avatar38",
                   photoOrigin: CGPoint(x: 507.73, y: 24.51), photoBox: CGSize(width: 175.38, height: 227.088),
                   photoSize: CGSize(width: 164.154, height: 218.797),
                   avatarOrigin: CGPoint(x: 572.12, y: 9.8), avatarBox: CGSize(width: 37.68, height: 38.707),
                   avatarSize: CGSize(width: 35.799, height: 36.884), rotation: 3),
    ]
}

/// One period of the friend list: polaroid-ish tilted posts with the friend's avatar on top.
private struct FriendStrip: View {
    @Environment(\.designMetrics) private var m

    var body: some View {
        ZStack(alignment: .topLeading) {
            ForEach(FriendPost.samples) { post in
                rotated(post.photo, size: post.photoSize, box: post.photoBox, angle: post.rotation, avatar: false)
                    .offset(x: post.photoOrigin.x * m.s, y: post.photoOrigin.y * m.s)
                rotated(post.avatar, size: post.avatarSize, box: post.avatarBox, angle: post.rotation, avatar: true)
                    .offset(x: post.avatarOrigin.x * m.s, y: post.avatarOrigin.y * m.s)
            }
        }
        .frame(width: FriendPost.period * m.s, height: 255 * m.s, alignment: .topLeading)
    }

    private func rotated(_ name: String, size: CGSize, box: CGSize, angle: Double, avatar: Bool) -> some View {
        Image(name)
            .resizable()
            .scaledToFill()
            .frame(width: size.width * m.s, height: size.height * m.s)
            .clipShape(avatar ? AnyShape(.circle) : AnyShape(.rect))
            .rotationEffect(.degrees(angle))
            .frame(width: box.width * m.s, height: box.height * m.s)
    }
}

// MARK: - Contenders

struct Spot: Identifiable {
    let id = UUID()
    let title: String
    let image: String
    let topStat: String
    let bottomStat: String

    /// Card width 204 + 7pt gap.
    static let period: CGFloat = 2 * 211

    static let samples: [Spot] = [
        Spot(title: "Asal Kolar Concert", image: "SpotConcert", topStat: "1203", bottomStat: "1615"),
        Spot(title: "Misty’s Tattoo class", image: "SpotTattoo", topStat: "1203", bottomStat: "1615"),
    ]
}

private struct SpotStrip: View {
    @Environment(\.designMetrics) private var m

    var body: some View {
        ZStack(alignment: .topLeading) {
            ForEach(Array(Spot.samples.enumerated()), id: \.element.id) { i, spot in
                SpotCard(spot: spot)
                    .offset(x: (8 + CGFloat(i) * 211) * m.s, y: 8 * m.s)
            }
        }
        .frame(width: Spot.period * m.s, height: 328 * m.s, alignment: .topLeading)
    }
}

/// "spot 1" / "spot 2" — 204×305, radius 20.
private struct SpotCard: View {
    let spot: Spot
    @Environment(\.designMetrics) private var m

    var body: some View {
        ZStack(alignment: .topLeading) {
            Image(spot.image)
                .resizable()
                .scaledToFill()
                .frame(width: 204 * m.s, height: 305 * m.s)
                .clipped()

            Text(spot.title)
                .designText(.proBold, size: 17, tracking: -1.19)
                .lineLimit(1)
                .place(x: 8, y: 242)

            Text(spot.topStat)
                .designText(.proDisplayBold, size: 12, tracking: -0.6)
                .place(x: 161, y: 247)

            Text(spot.bottomStat)
                .designText(.proDisplayBold, size: 12, tracking: -0.6)
                .place(x: 162, y: 268)
        }
        .foregroundStyle(.white)
        .frame(width: 204 * m.s, height: 305 * m.s, alignment: .topLeading)
        .clipShape(.rect(cornerRadius: 20 * m.s))
        .accessibilityElement(children: .combine)
    }
}

// MARK: - Latest visits

/// A friend's avatar on a visit card (card-relative design points).
struct VisitAvatar {
    let image: String
    let origin: CGPoint
    let size: CGSize
    /// `nil` = circle.
    var cornerRadius: CGFloat? = nil
    var alignment: Alignment = .center
}

/// A tilted @handle tape on a visit card. `origin` is the tape's unrotated top-left.
struct VisitTag {
    let handle: String
    let origin: CGPoint
    let tape: CGSize
    let angle: Double
    var textOffsetX: CGFloat = 0
}

struct Visit: Identifiable {
    let id = UUID()
    let place: String
    let image: String
    let checkIns: String
    let time: String
    /// Figma x of the two stats (they're hand-placed, not aligned).
    let checkInsX: CGFloat
    let timeX: CGFloat
    /// Drawn in order: later avatars and tags sit on top.
    let avatars: [VisitAvatar]
    let tags: [VisitTag]

    /// Card 359×298.09; cards stack with a 20pt gap.
    static let height: CGFloat = 298.09
    static let spacing: CGFloat = 20

    static let samples: [Visit] = [
        // card 1 (220:2155)
        Visit(place: "Local Kids Coffee", image: "LocalKidsCoffee",
              checkIns: "1203", time: "0945", checkInsX: 292.8, timeX: 292.8,
              avatars: [
                VisitAvatar(image: "AvatarHero", origin: CGPoint(x: 293.03, y: 221.5),
                            size: CGSize(width: 47.324, height: 48.758), cornerRadius: 23.662, alignment: .bottom),
                VisitAvatar(image: "AvatarNitro", origin: CGPoint(x: 275.77, y: 221.5),
                            size: CGSize(width: 49.517, height: 48.758)),
              ],
              tags: [
                VisitTag(handle: "@herostuff", origin: CGPoint(x: 293.62, y: 208.73),
                         tape: CGSize(width: 58.645, height: 11.626), angle: 4),
                VisitTag(handle: "@nitroshit", origin: CGPoint(x: 244.7, y: 201.64),
                         tape: CGSize(width: 61.22, height: 10.93), angle: -4),
              ]),
        // card 2 (220:2032)
        Visit(place: "EZ Go Cart", image: "EZGoCart",
              checkIns: "1215", time: "0630", checkInsX: 300, timeX: 293,
              avatars: [
                VisitAvatar(image: "AvatarSpeed", origin: CGPoint(x: 275.94, y: 221.49),
                            size: CGSize(width: 49.517, height: 48.758)),
              ],
              tags: [
                VisitTag(handle: "@speedspice", origin: CGPoint(x: 263.29, y: 203.77),
                         tape: CGSize(width: 73.982, height: 10.93), angle: -4, textOffsetX: 2),
              ]),
    ]
}

/// "card 1" / "card 2" — 359×298, radius 46.
private struct VisitCard: View {
    let visit: Visit
    @Environment(\.designMetrics) private var m

    var body: some View {
        ZStack(alignment: .topLeading) {
            Image(visit.image)
                .resizable()
                .scaledToFill()
                .frame(width: 359 * m.s, height: Visit.height * m.s)
                .clipped()

            Text(visit.place)
                .designText(.proDisplayBold, size: 17, tracking: -0.85)
                .place(x: 18.43, y: 33.2)
            Text(visit.checkIns)
                .designText(.proDisplayBold, size: 17, tracking: -0.85)
                .place(x: visit.checkInsX, y: 33)
            Text(visit.time)
                .designText(.proDisplayBold, size: 17, tracking: -0.85)
                .place(x: visit.timeX, y: 55.15)

            Text("With ")
                .designText(.proDisplayBold, size: 15.689, tracking: -0.7844)
                .place(x: 228.7, y: 236.3)

            ForEach(Array(visit.avatars.enumerated()), id: \.offset) { _, avatar in
                Image(avatar.image)
                    .resizable()
                    .scaledToFill()
                    .frame(width: avatar.size.width * m.s, height: avatar.size.height * m.s, alignment: avatar.alignment)
                    .clipShape(avatar.cornerRadius.map { AnyShape(.rect(cornerRadius: $0 * m.s)) } ?? AnyShape(.circle))
                    .place(x: avatar.origin.x, y: avatar.origin.y)
            }

            ForEach(Array(visit.tags.enumerated()), id: \.offset) { _, tag in
                HandleTag(handle: tag.handle, tape: tag.tape, angle: tag.angle, textOffsetX: tag.textOffsetX)
                    .place(x: tag.origin.x, y: tag.origin.y)
            }
        }
        .foregroundStyle(.white)
        .frame(width: 359 * m.s, height: Visit.height * m.s, alignment: .topLeading)
        .clipShape(.rect(cornerRadius: 46.144 * m.s))
        .accessibilityElement(children: .combine)
    }
}

/// A tilted white "tape" label carrying a friend's @handle.
private struct HandleTag: View {
    let handle: String
    let tape: CGSize
    let angle: Double
    var textOffsetX: CGFloat = 0
    @Environment(\.designMetrics) private var m

    var body: some View {
        Text(handle)
            .designText(.proDisplayBold, size: 11.075, tracking: -0.5537)
            .foregroundStyle(Color("BrandRed"))
            .fixedSize()
            .offset(x: textOffsetX * m.s)
            .frame(width: tape.width * m.s, height: tape.height * m.s)
            .background(.white)
            .rotationEffect(.degrees(angle))
    }
}

#Preview {
    ExploreView()
}
