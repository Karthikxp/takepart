import SwiftUI

/// One stamp: flip it for the proof, share it, copy the code, re-frame it.
struct StampDetailView: View {
    let stamp: Stamp

    @State private var frame: StampFrame
    @State private var palette: StampPalette = .none
    @State private var images: [String: UIImage] = [:]
    @State private var loadError: String?
    @State private var flipped = false
    @State private var copied = false

    init(stamp: Stamp) {
        self.stamp = stamp
        _frame = State(initialValue: StampFrame(rawValue: stamp.frame) ?? .collector)
    }

    private var key: String { "\(frame.rawValue)-\(palette.rawValue)" }
    private var current: UIImage? { images[key] }

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 20) {
                VStack(spacing: 10) {
                    card
                    Text("Tap to flip · see the proof")
                        .designText(.proMedium, size: 14, tracking: -0.35)
                        .foregroundStyle(.secondary)
                }
                .frame(maxWidth: .infinity)

                VStack(alignment: .leading, spacing: 6) {
                    badges
                    Text(stamp.title)
                        .designText(.proBold, size: 36, tracking: -1.8)
                        .padding(.top, 4)
                    if !stamp.subtitle.isEmpty {
                        Text(stamp.subtitle)
                            .designText(.proMedium, size: 17, tracking: -0.5)
                            .foregroundStyle(.secondary)
                    }
                }

                actions

                reframe
            }
            .padding(.horizontal, 20)
            .padding(.top, 8)
        }
        .scrollIndicators(.hidden)
        .contentMargins(.bottom, GlassTabBar.clearance + 24, for: .scrollContent)
        .background(Color.white)
        .navigationTitle("Stamp")
        .navigationBarTitleDisplayMode(.inline)
        .task(id: key) { await load() }
    }

    // MARK: Card

    private var card: some View {
        let width: CGFloat = frame == .collector ? 190 : 330
        return ZStack {
            front.opacity(flipped ? 0 : 1)
            back.opacity(flipped ? 1 : 0)
                .rotation3DEffect(.degrees(180), axis: (0, 1, 0))
        }
        .frame(width: width, height: width / frame.aspect)
        .clipShape(.rect(cornerRadius: 20))
        .shadow(color: .black.opacity(0.18), radius: 18, y: 10)
        .rotation3DEffect(.degrees(flipped ? 180 : 0), axis: (0, 1, 0), perspective: 0.5)
        .animation(.spring(duration: 0.6, bounce: 0.2), value: flipped)
        .animation(.smooth(duration: 0.35), value: frame)
        .onTapGesture { flipped.toggle() }
        .sensoryFeedback(.impact(weight: .light), trigger: flipped)
        .accessibilityElement()
        .accessibilityLabel(flipped ? "Proof: code \(stamp.code), number \(stamp.serial)" : "\(stamp.title) stamp, \(frame.label) frame")
        .accessibilityHint("Double-tap to flip")
        .accessibilityAddTraits(.isButton)
    }

    private var front: some View {
        ZStack {
            Color(.secondarySystemBackground)
            if let current {
                Image(uiImage: current).resizable().scaledToFit()
                    .transition(.opacity)
            } else if let loadError {
                VStack(spacing: 8) {
                    Image(systemName: "wifi.exclamationmark").font(.title)
                    Text(loadError).font(.footnote).multilineTextAlignment(.center)
                    Button("Try again") { Task { await load() } }.font(.footnote.weight(.semibold))
                }
                .foregroundStyle(.secondary)
                .padding()
            } else {
                VStack(spacing: 8) {
                    ProgressView()
                    Text("Rendering \(frame.label)…").font(.footnote).foregroundStyle(.secondary)
                }
            }
        }
    }

    private var back: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("PROOF OF PRESENCE")
                .designText(.proBold, size: 12, tracking: 1.4)
                .opacity(0.75)
            Spacer(minLength: 0)
            proofRow("Code", stamp.code, mono: true)
            proofRow("No.", String(format: "%03d", stamp.serial))
            proofRow("Minted", stamp.createdDate.formatted(date: .abbreviated, time: .shortened))
            proofRow("Holder", "@\(stamp.handle)")
            Spacer(minLength: 0)
            Text("Test mint · not presence-verified")
                .designText(.proMedium, size: 12, tracking: -0.2)
                .opacity(0.7)
        }
        .foregroundStyle(.white)
        .padding(22)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .leading)
        .background(Color("BrandRed"))
    }

    private func proofRow(_ label: String, _ value: String, mono: Bool = false) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(label.uppercased())
                .designText(.proBold, size: 11, tracking: 1)
                .opacity(0.7)
            Text(value)
                .font(mono ? .system(size: 20, weight: .bold, design: .monospaced) : .system(size: 20, weight: .bold))
                .kerning(mono ? 1 : -0.8)
                .lineLimit(1)
                .minimumScaleFactor(0.6)
        }
    }

    // MARK: Info

    private var badges: some View {
        HStack(spacing: 8) {
            badge("NO. " + String(format: "%03d", stamp.serial), symbol: "number", tint: Color("BrandRed"))
            if stamp.serial == 1 {
                badge("FOUNDER", symbol: "crown", tint: .orange)
            }
            badge("TEST MINT", symbol: "flask", tint: .secondary)
        }
    }

    private func badge(_ text: String, symbol: String, tint: some ShapeStyle) -> some View {
        Label(text, systemImage: symbol)
            .font(.system(size: 13, weight: .bold))
            .kerning(0.6)
            .labelStyle(.titleAndIcon)
            .foregroundStyle(tint)
            .padding(.horizontal, 10)
            .frame(height: 28)
            .background(Color(.secondarySystemBackground), in: .capsule)
    }

    private var actions: some View {
        HStack(spacing: 12) {
            if let current {
                ShareLink(item: Image(uiImage: current),
                          preview: SharePreview("\(stamp.title) · TakePart stamp", image: Image(uiImage: current))) {
                    pill("Share", symbol: "square.and.arrow.up", filled: true)
                }
                .buttonStyle(.plain)
            } else {
                pill("Share", symbol: "square.and.arrow.up", filled: true).opacity(0.4)
            }

            Button {
                UIPasteboard.general.string = stamp.code
                copied = true
                Task { try? await Task.sleep(for: .seconds(1.6)); copied = false }
            } label: {
                pill(copied ? "Copied" : "Copy code", symbol: copied ? "checkmark" : "doc.on.doc", filled: false)
            }
            .buttonStyle(.plain)
            .sensoryFeedback(.success, trigger: copied) { _, new in new }
        }
    }

    private func pill(_ title: String, symbol: String, filled: Bool) -> some View {
        Label(title, systemImage: symbol)
            .font(.system(size: 17, weight: .bold))
            .kerning(-0.6)
            .contentTransition(.symbolEffect(.replace))
            .foregroundStyle(filled ? .white : Color.primary)
            .padding(.horizontal, 22)
            .frame(height: 52)
            .background {
                if filled {
                    Capsule().fill(Color("BrandRed"))
                } else {
                    Capsule().strokeBorder(Color.primary.opacity(0.85), lineWidth: 1.5)
                }
            }
    }

    // MARK: Re-frame

    private var reframe: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("RE-FRAME IT")
                .designText(.proBold, size: 13, tracking: 1.2)
                .foregroundStyle(.secondary)

            ScrollView(.horizontal) {
                HStack(spacing: 10) {
                    ForEach(StampFrame.allCases) { f in
                        frameCard(f)
                    }
                }
                .padding(.vertical, 2)
            }
            .scrollIndicators(.hidden)
            .scrollClipDisabled()

            ScrollView(.horizontal) {
                HStack(spacing: 8) {
                    ForEach(StampPalette.allCases) { p in
                        Button { palette = p } label: {
                            Text(p.label)
                                .font(.system(size: 15, weight: .semibold))
                                .kerning(-0.4)
                                .foregroundStyle(palette == p ? .white : .primary)
                                .padding(.horizontal, 14)
                                .frame(height: 36)
                                .background {
                                    if palette == p {
                                        Capsule().fill(Color("BrandRed"))
                                    } else {
                                        Capsule().strokeBorder(Color.primary.opacity(0.12))
                                    }
                                }
                        }
                        .buttonStyle(.plain)
                        .accessibilityAddTraits(palette == p ? .isSelected : [])
                    }
                }
            }
            .scrollIndicators(.hidden)
            .scrollClipDisabled()
            .sensoryFeedback(.selection, trigger: palette)

            Text("Changing the frame never changes the serial, date or proof code.")
                .font(.system(size: 14, weight: .medium))
                .foregroundStyle(.secondary)
        }
    }

    private func frameCard(_ f: StampFrame) -> some View {
        let selected = f == frame
        return Button {
            frame = f
            flipped = false
        } label: {
            VStack(alignment: .leading, spacing: 10) {
                Image(systemName: f.symbol)
                    .font(.system(size: 17, weight: .semibold))
                    .foregroundStyle(selected ? .white : .primary)
                    .frame(width: 40, height: 40)
                    .background(selected ? Color("BrandRed") : Color(.secondarySystemBackground), in: .rect(cornerRadius: 11))
                VStack(alignment: .leading, spacing: 2) {
                    Text(f.label)
                        .font(.system(size: 17, weight: .bold))
                        .kerning(-0.6)
                    Text(f.blurb)
                        .font(.system(size: 14, weight: .medium))
                        .foregroundStyle(.secondary)
                        .lineLimit(2, reservesSpace: true)
                }
            }
            .padding(14)
            .frame(width: 128, alignment: .leading)
            .background(selected ? Color("BrandRed").opacity(0.06) : .white, in: .rect(cornerRadius: 20))
            .overlay {
                RoundedRectangle(cornerRadius: 20)
                    .strokeBorder(selected ? Color("BrandRed") : Color.primary.opacity(0.12), lineWidth: selected ? 1.5 : 1)
            }
        }
        .buttonStyle(.plain)
        .sensoryFeedback(.selection, trigger: frame)
        .accessibilityAddTraits(selected ? .isSelected : [])
    }

    // MARK: Loading

    private func load() async {
        guard images[key] == nil else { return }
        loadError = nil
        let k = key
        do {
            let img = try await StampAPI.image(for: stamp, frame: frame, palette: palette)
            withAnimation(.smooth) { images[k] = img }
        } catch is CancellationError {
        } catch {
            if (error as? URLError)?.code == .cancelled { return }
            loadError = "Can't reach the stamp server."
        }
    }
}
