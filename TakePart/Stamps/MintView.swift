import PhotosUI
import SwiftUI

/// Pick a photo, name it, mint it. Sends the photo to the test stamp server.
struct MintView: View {
    var onMinted: (Stamp) -> Void

    @Environment(\.dismiss) private var dismiss
    @State private var pick: PhotosPickerItem?
    @State private var photo: UIImage?
    @State private var title = ""
    @State private var subtitle = ""
    @State private var caption = ""
    @AppStorage("stampHandle") private var handle = ""
    @State private var busy = false
    @State private var error: String?

    private var canMint: Bool {
        photo != nil && !title.trimmingCharacters(in: .whitespaces).isEmpty && !busy
    }

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    photoPicker
                    VStack(spacing: 12) {
                        field("Where were you?", text: $title, hint: "e.g. Local Kids Coffee")
                        field("Subtitle", text: $subtitle, hint: "Optional, e.g. Tea Garden Drive")
                        field("Your caption", text: $caption, hint: "Optional, scrawled on the sheet")
                        field("Handle", text: $handle, hint: "tester")
                    }
                    if let error {
                        Label(error, systemImage: "exclamationmark.triangle.fill")
                            .font(.subheadline.weight(.medium))
                            .foregroundStyle(Color("BrandRed"))
                    }
                }
                .padding(20)
            }
            .scrollDismissesKeyboard(.interactively)
            .safeAreaInset(edge: .bottom) { mintButton }
            .background(Color.white)
            .navigationTitle("New stamp")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button("Cancel", systemImage: "xmark") { dismiss() }
                }
            }
            .onChange(of: pick) { _, item in load(item) }
            .interactiveDismissDisabled(busy)
        }
    }

    private var photoPicker: some View {
        PhotosPicker(selection: $pick, matching: .images) {
            ZStack {
                if let photo {
                    Image(uiImage: photo)
                        .resizable()
                        .scaledToFill()
                        .overlay(alignment: .bottomTrailing) {
                            Text("Change photo")
                                .designText(.proBold, size: 13, tracking: -0.5)
                                .foregroundStyle(Color("BrandRed"))
                                .padding(.horizontal, 10)
                                .padding(.vertical, 4)
                                .background(.white)
                                .rotationEffect(.degrees(-4))
                                .padding(16)
                        }
                } else {
                    VStack(spacing: 12) {
                        Image(systemName: "photo.badge.plus")
                            .font(.system(size: 40, weight: .medium))
                        Text("Choose a photo")
                            .designText(.proBold, size: 20, tracking: -1)
                        Text("Your shot from the spot. It becomes the stamp.")
                            .designText(.proMedium, size: 14, tracking: -0.35)
                            .foregroundStyle(.secondary)
                    }
                    .foregroundStyle(Color("BrandRed"))
                    .padding()
                }
            }
            .frame(maxWidth: .infinity)
            .aspectRatio(4 / 5, contentMode: .fit)
            .background(Color("BrandRed").opacity(0.06))
            .overlay {
                if photo == nil {
                    RoundedRectangle(cornerRadius: 20)
                        .strokeBorder(Color("BrandRed").opacity(0.35), style: StrokeStyle(lineWidth: 1.5, dash: [6, 5]))
                }
            }
            .clipShape(.rect(cornerRadius: 20))
        }
        .buttonStyle(.plain)
        .accessibilityLabel(photo == nil ? "Choose a photo" : "Change photo")
    }

    private func field(_ label: String, text: Binding<String>, hint: String) -> some View {
        VStack(alignment: .leading, spacing: 6) {
            Text(label)
                .designText(.proBold, size: 13, tracking: -0.3)
                .foregroundStyle(.secondary)
            TextField(hint, text: text)
                .font(.system(size: 17, weight: .medium))
                .padding(.horizontal, 14)
                .frame(height: 48)
                .background(Color(.secondarySystemBackground), in: .rect(cornerRadius: 12))
        }
    }

    private var mintButton: some View {
        Button(action: mint) {
            HStack(spacing: 10) {
                if busy { ProgressView().tint(.white) }
                Text(busy ? "Minting…" : "Mint stamp")
                    .designText(.proBold, size: 18, tracking: -0.9)
            }
            .foregroundStyle(.white)
            .frame(maxWidth: .infinity)
            .frame(height: 56)
            .background(Color("BrandRed").opacity(canMint || busy ? 1 : 0.35), in: .capsule)
        }
        .buttonStyle(.plain)
        .disabled(!canMint)
        .padding(.horizontal, 20)
        .padding(.bottom, 8)
        .background(.white)
        .sensoryFeedback(.success, trigger: busy) { old, new in old && !new && error == nil }
    }

    private func load(_ item: PhotosPickerItem?) {
        guard let item else { return }
        Task {
            if let data = try? await item.loadTransferable(type: Data.self), let img = UIImage(data: data) {
                photo = img
                error = nil
            } else {
                error = "Couldn't open that photo."
            }
        }
    }

    private func mint() {
        guard let photo, let jpeg = photo.preparingForUpload() else { return }
        busy = true
        error = nil
        Task {
            defer { busy = false }
            do {
                let stamp = try await StampAPI.mint(photo: jpeg, title: title, subtitle: subtitle,
                                                    caption: caption, handle: handle)
                onMinted(stamp)
            } catch {
                self.error = error.localizedDescription
            }
        }
    }
}

private extension UIImage {
    /// Long side at most 2000 px (the server keeps no more), as JPEG.
    func preparingForUpload() -> Data? {
        let longest = max(size.width, size.height)
        guard longest > 2000 else { return jpegData(compressionQuality: 0.9) }
        let scale = 2000 / longest
        let target = CGSize(width: size.width * scale, height: size.height * scale)
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1
        return UIGraphicsImageRenderer(size: target, format: format)
            .image { _ in draw(in: CGRect(origin: .zero, size: target)) }
            .jpegData(compressionQuality: 0.9)
    }
}
