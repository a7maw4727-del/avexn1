import SwiftUI
import UniformTypeIdentifiers
import Security

@main
struct PocketIPAStudioApp: App {
    var body: some Scene {
        WindowGroup { HomeView() }
    }
}

private enum TokenVault {
    private static let service = "com.avexn.pocketipastudio"
    private static let account = "api-bearer-token"

    static func load() -> String {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne
        ]
        var result: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess,
              let data = result as? Data,
              let value = String(data: data, encoding: .utf8) else { return "" }
        return value
    }

    static func save(_ token: String) {
        let query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: account
        ]
        SecItemDelete(query as CFDictionary)
        guard !token.isEmpty, let data = token.data(using: .utf8) else { return }
        var item = query
        item[kSecValueData as String] = data
        item[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        SecItemAdd(item as CFDictionary, nil)
    }
}

struct HomeView: View {
    @AppStorage("pocketIPA.apiAddress") private var apiAddress = ""
    @State private var apiToken = ""
    @State private var showingImporter = false
    @State private var selectedFile: URL?
    @State private var status = "Choose an IPA file to begin."
    @State private var responseText = ""
    @State private var isUploading = false
    @State private var isTestingConnection = false

    private let maximumUploadBytes: Int64 = 500 * 1024 * 1024

    var body: some View {
        NavigationStack {
            Form {
                Section("Select IPA") {
                    Button {
                        showingImporter = true
                    } label: {
                        Label("Choose IPA file", systemImage: "folder")
                    }
                    .disabled(isUploading || isTestingConnection)

                    if let selectedFile {
                        Label(selectedFile.lastPathComponent, systemImage: "doc.zipper")
                            .font(.footnote)
                            .textSelection(.enabled)
                    } else {
                        Text("No file selected")
                            .font(.footnote)
                            .foregroundStyle(.secondary)
                    }
                    Text("Maximum file size: 500 MB")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }

                Section("API connection") {
                    TextField("https://your-api.example.com", text: $apiAddress)
                        .textInputAutocapitalization(.never)
                        .keyboardType(.URL)
                        .autocorrectionDisabled()
                    SecureField("API bearer token", text: $apiToken)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                    Button {
                        Task { await testAPIConnection() }
                    } label: {
                        Label(isTestingConnection ? "Testing connection…" : "Test server connection", systemImage: "network")
                    }
                    .disabled(isUploading || isTestingConnection)
                    Text("The API address is saved on this device. The bearer token is stored in the iOS Keychain. Use HTTPS.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }

                Section {
                    Button {
                        Task { await uploadSelectedIPA() }
                    } label: {
                        HStack {
                            Spacer()
                            if isUploading {
                                ProgressView().tint(.white)
                                Text("Uploading…")
                            } else {
                                Label("Upload and inspect IPA", systemImage: "arrow.up.doc")
                            }
                            Spacer()
                        }
                    }
                    .disabled(isUploading || isTestingConnection || selectedFile == nil)

                    Text(status)
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }

                if !responseText.isEmpty {
                    Section("Inspection result") {
                        Text(responseText)
                            .font(.system(.footnote, design: .monospaced))
                            .textSelection(.enabled)
                    }
                }

                Section("About") {
                    Label("IPA metadata inspection", systemImage: "doc.text.magnifyingglass")
                    Text("Uploads files up to 500 MB to your configured inspection API. It does not modify, sign, or rebuild IPA files.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Pocket IPA Studio")
            .onAppear { apiToken = TokenVault.load() }
            .onChange(of: apiToken) { newValue in TokenVault.save(newValue) }
            .fileImporter(
                isPresented: $showingImporter,
                allowedContentTypes: [.data],
                allowsMultipleSelection: false
            ) { result in
                switch result {
                case .success(let urls):
                    guard let url = urls.first else {
                        status = "No file was selected."
                        return
                    }
                    guard url.pathExtension.lowercased() == "ipa" else {
                        selectedFile = nil
                        status = "Please choose a file ending in .ipa."
                        return
                    }
                    selectedFile = url
                    responseText = ""
                    status = "File selected. Enter your API address and token, then test the connection."
                case .failure(let error):
                    status = "File selection failed: \(error.localizedDescription)"
                }
            }
        }
    }

    private func apiURL(path: String) -> URL? {
        let address = apiAddress.trimmingCharacters(in: .whitespacesAndNewlines)
        guard var components = URLComponents(string: address),
              components.scheme?.lowercased() == "https",
              let host = components.host, !host.isEmpty,
              components.user == nil, components.password == nil,
              components.query == nil, components.fragment == nil else { return nil }
        let prefix = components.path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
        components.path = "/" + (prefix.isEmpty ? "" : prefix + "/") + path
        return components.url
    }

    @MainActor
    private func testAPIConnection() async {
        guard let url = apiURL(path: "v1/auth/check") else {
            status = "Enter a valid HTTPS API base address."
            return
        }
        let token = apiToken.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !token.isEmpty else {
            status = "Enter your API bearer token before testing the connection."
            return
        }

        isTestingConnection = true
        status = "Checking HTTPS connection and bearer token…"
        defer { isTestingConnection = false }

        do {
            var request = URLRequest(url: url)
            request.httpMethod = "GET"
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
            request.timeoutInterval = 25
            let (data, response) = try await URLSession.shared.data(for: request)
            let code = (response as? HTTPURLResponse)?.statusCode ?? 0
            guard (200..<300).contains(code) else {
                let detail = String(data: data, encoding: .utf8) ?? ""
                status = "API connection failed (HTTP \(code)). \(detail)"
                return
            }
            status = "Connected: HTTPS server and bearer token are both valid."
        } catch {
            status = "Connection test failed: \(error.localizedDescription)"
        }
    }

    @MainActor
    private func uploadSelectedIPA() async {
        guard let selectedFile else {
            status = "Choose an IPA file first."
            return
        }
        guard let endpoint = apiURL(path: "v1/ipa/inspect-raw") else {
            status = "Enter a valid HTTPS API base address."
            return
        }
        let token = apiToken.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !token.isEmpty else {
            status = "Enter your API bearer token."
            return
        }

        isUploading = true
        responseText = ""
        status = "Preparing secure upload…"
        defer { isUploading = false }

        do {
            let hasAccess = selectedFile.startAccessingSecurityScopedResource()
            defer {
                if hasAccess { selectedFile.stopAccessingSecurityScopedResource() }
            }

            let attributes = try FileManager.default.attributesOfItem(atPath: selectedFile.path)
            let fileSize = (attributes[.size] as? NSNumber)?.int64Value ?? 0
            guard fileSize > 0 else {
                status = "The selected file is empty."
                return
            }
            guard fileSize <= maximumUploadBytes else {
                status = "The IPA is larger than the 500 MB upload limit."
                return
            }

            var request = URLRequest(url: endpoint)
            request.httpMethod = "POST"
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
            request.setValue("application/octet-stream", forHTTPHeaderField: "Content-Type")
            request.setValue("upload.ipa", forHTTPHeaderField: "X-Filename")
            request.timeoutInterval = 1800

            status = "Uploading \(Int((Double(fileSize) / 1_048_576).rounded())) MB directly to the server…"
            let (data, response) = try await URLSession.shared.upload(for: request, fromFile: selectedFile)
            guard let http = response as? HTTPURLResponse else {
                status = "The server returned an invalid response."
                return
            }

            let body = String(data: data, encoding: .utf8) ?? "The server response could not be displayed."
            guard (200..<300).contains(http.statusCode) else {
                status = "Upload failed (HTTP \(http.statusCode)). Check the API configuration and server limits."
                responseText = body
                return
            }

            if let json = try? JSONSerialization.jsonObject(with: data),
               let pretty = try? JSONSerialization.data(withJSONObject: json, options: [.prettyPrinted, .sortedKeys]),
               let formatted = String(data: pretty, encoding: .utf8) {
                responseText = formatted
            } else {
                responseText = body
            }
            status = "Upload and inspection completed."
        } catch {
            status = "Upload failed: \(error.localizedDescription)"
        }
    }
}
