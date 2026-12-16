import SwiftUI

/// "Your Trails" tab, test build: make a stamp from a photo and browse the ones you've made.
/// No sign-in and no presence check: it talks straight to the test stamp server.
struct TrailsView: View {
    @State private var store = StampStore()
    @State private var path: [Stamp] = []
    @State private var minting = false
    @AppStorage(StampAPI.serverKey) private var server = ""

    private let columns = [GridItem(.flexible(), spacing: 12), GridItem(.flexible(), spacing: 12)]

    var body: some View {
        NavigationStack(path: $path) {
            ScrollView {
                VStack(alignment: .leading, spacing: 24) {
                    header
                    newStampCard
                    if store.stamps.isEmpty {
                        Text("Nothing here yet. Your stamps will line up here once you mint one.")
                            .designText(.proMedium, size: 15, tracking: -0.4)
                            .foregroundStyle(.secondary)
                    } else {
                        Text("YOUR STAMPS")
                            .designText(.proBold, size: 13, tracking: 1.2)
                            .foregroundStyle(.secondary)
                        LazyVGrid(columns: columns, spacing: 16) {
                            ForEach(store.stamps) { stamp in
                                NavigationLink(value: stamp) { StampTile(stamp: stamp) }
                                    .buttonStyle(.plain)
                                    .contextMenu {
                                        Button("Remove from this phone", systemImage: "trash", role: .destructive) {
                                            store.remove(stamp)
                                        }
                                    }
                            }
                        }
                    }
                    serverField
                }
                .padding(.horizontal, 20)
                .padding(.top, 12)
            }
            .scrollIndicators(.hidden)
            .contentMargins(.bottom, GlassTabBar.clearance + 24, for: .scrollContent)
            .background(Color.white)
            .navigationDestination(for: Stamp.self) { StampDetailView(stamp: $0) }
            .onAppear(perform: openDebugStamp)
            .sheet(isPresented: $minting) {
                MintView { stamp in
                    store.add(stamp)
                    minting = false
                    path = [stamp]
                }
            }
        }
    }

    /// Debug aid: launch with `-openStamp <id>` to open a saved stamp, or `-openMint YES` for the mint sheet.
    private func openDebugStamp() {
        #if DEBUG
        let d = UserDefaults.standard
        if let id = d.string(forKey: "openStamp"), path.isEmpty, let s = store.stamps.first(where: { $0.id == id }) {
            path = [s]
        }
        if d.bool(forKey: "openMint") { minting = true }
        #endif
    }

    private var header: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("Your Trails")
                .designText(.proBold, size: 34, tracking: -1.7)
                .foregroundStyle(Color("BrandRed"))
            Text("Every place you show up becomes a one-of-one stamp.")
                .designText(.proMedium, size: 15, tracking: -0.4)
                .foregroundStyle(.secondary)
        }
    }

    private var newStampCard: some View {
        Button { minting = true } label: {
            HStack(alignment: .center, spacing: 16) {
                VStack(alignment: .leading, spacing: 4) {
                    Text("Make a stamp")
                        .designText(.proBold, size: 22, tracking: -1.1)
                    Text("Upload a photo, mint it, re-frame it.")
                        .designText(.proMedium, size: 14, tracking: -0.35)
                        .opacity(0.8)
                }
                Spacer(minLength: 0)
                Image(systemName: "plus")
                    .font(.system(size: 22, weight: .bold))
                    .frame(width: 52, height: 52)
                    .background(.white.opacity(0.18), in: .circle)
            }
            .foregroundStyle(.white)
            .padding(20)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Color("BrandRed"), in: .rect(cornerRadius: 20))
        }
        .buttonStyle(.plain)
        .accessibilityHint("Pick a photo to turn into a stamp")
    }

    private var serverField: some View {
        VStack(alignment: .leading, spacing: 6) {
            Text("STAMP SERVER")
                .designText(.proBold, size: 13, tracking: 1.2)
                .foregroundStyle(.secondary)
            TextField(StampAPI.defaultServer, text: $server)
                .keyboardType(.URL)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .font(.system(size: 15, weight: .medium, design: .monospaced))
                .padding(.horizontal, 14)
                .frame(height: 44)
                .background(Color(.secondarySystemBackground), in: .rect(cornerRadius: 12))
            Text("Simulator: leave blank. On a phone, use your Mac's Wi-Fi IP, e.g. http://192.168.1.20:8000.")
                .font(.footnote)
                .foregroundStyle(.secondary)
        }
        .padding(.top, 12)
    }
}

/// A minted stamp in the grid: its Collector sheet, title and serial.
private struct StampTile: View {
    let stamp: Stamp

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            AsyncImage(url: StampAPI.imageURL(for: stamp, frame: .collector, palette: .none)) { phase in
                if let image = phase.image {
                    image.resizable().scaledToFill()
                } else if phase.error != nil {
                    Image(systemName: "wifi.exclamationmark").foregroundStyle(.secondary)
                } else {
                    ProgressView()
                }
            }
            .frame(maxWidth: .infinity)
            .aspectRatio(StampFrame.collector.aspect, contentMode: .fit)
            .background(Color(.secondarySystemBackground))
            .clipShape(.rect(cornerRadius: 16))

            HStack(alignment: .firstTextBaseline) {
                Text(stamp.title)
                    .designText(.proBold, size: 15, tracking: -0.75)
                    .lineLimit(1)
                Spacer(minLength: 4)
                Text(String(format: "%03d", stamp.serial))
                    .designText(.proDisplayBold, size: 12, tracking: -0.6)
                    .foregroundStyle(Color("BrandRed"))
            }
        }
        .accessibilityElement(children: .combine)
        .accessibilityLabel("\(stamp.title), stamp number \(stamp.serial)")
    }
}

#Preview {
    TrailsView()
}
