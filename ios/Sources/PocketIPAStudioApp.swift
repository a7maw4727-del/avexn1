import SwiftUI
import UniformTypeIdentifiers

@main
struct PocketIPAStudioApp: App {
    var body: some Scene {
        WindowGroup {
            HomeView()
        }
    }
}

struct HomeView: View {
    @State private var showingImporter = false
    @State private var selectedFile: URL?
    @State private var apiAddress = ""
    @State private var apiToken = ""
    @State private var status = "Choose an IPA file to begin."
    @State private var responseText = ""
    @State private var isUploading = false
    @State private var isTestingConnection = false

    private let maximumUploadBytes: Int64 = 250 * 1024 * 1024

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

                    Text("The API must be deployed and configured before upload. Use an HTTPS address.")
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
                                ProgressView()
                                    .tint(.white)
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
                    Text("This version selects a local IPA and uploads it to your configured inspection API. It does not modify, sign, or rebuild IPA files.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Pocket IPA Studio")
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
                    status = "File selected. Enter your API address and token, then upload."
                case .failure(let error):
                    status = "File selection failed: \(error.localizedDescription)"
                }
            }
        }
    }

    @MainActor
    private func testAPIConnection() async {
        let address = apiAddress.trimmingCharacters(in: .whitespacesAndNewlines)
        guard var components = URLComponents(string: address),
              components.scheme?.lowercased() == "https",
              let host = components.host, !host.isEmpty,
              components.user == nil, components.password == nil,
              components.query == nil, components.fragment == nil else {
            status = "Enter a valid HTTPS API base address."
            return
        }

        isTestingConnection = true
        status = "Checking API health…"
        defer { isTestingConnection = false }

        do {
            components.path = components.path.trimmingCharacters(in: CharacterSet(charactersIn: "/"))
            components.path = "/" + (components.path.isEmpty ? "" : components.path + "/") + "health"
            guard let url = components.url else {
                status = "The API address could not be constructed."
                return
            }
            var request = URLRequest(url: url)
            request.httpMethod = "GET"
            request.timeoutInterval = 20
            let (data, response) = try await URLSession.shared.data(for: request)
            guard let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode) else {
                let code = (response as? HTTPURLResponse)?.statusCode ?? 0
                status = "Server health check failed (HTTP \(code))."
                return
            }
            if let payload = try? JSONSerialization.jsonObject(with: data) as? [String: Any],
               let service = payload["service"] as? String,
               service == "pocket-ipa-studio" {
                status = "Server is reachable. Enter the matching API token to upload."
            } else {
                status = "HTTPS server is reachable, but it did not return the expected Pocket IPA Studio health response."
            }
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

        let address = apiAddress.trimmingCharacters(in: .whitespacesAndNewlines)
        guard var components = URLComponents(string: address),
              components.scheme?.lowercased() == "https",
              let host = components.host, !host.isEmpty,
              components.user == nil, components.password == nil,
              components.query == nil, components.fragment == nil else {
            status = "Enter a valid HTTPS API base address without a query or fragment."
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
        var temporaryUpload: URL?

        defer {
            isUploading = false
            if let temporaryUpload {
                try? FileManager.default.removeItem(at: temporaryUpload)
            }
        }

        do {
            let hasAccess = selectedFile.startAccessingSecurityScopedResource()
            defer {
                if hasAccess {
                    selectedFile.stopAccessingSecurityScopedResource()
                }
            }

            let attributes = try FileManager.default.attributesOfItem(atPath: selectedFile.path)
            let fileSize = (attributes[.size] as? NSNumber)?.int64Value ?? 0
            guard fileSize > 0 else {
                status = "The selected file is empty."
                return
            }
            guard fileSize <= maximumUploadBytes else {
                status = "The IPA is larger than the 250 MB upload limit."
                return
            }

            let boundary = "PocketIPA-\(UUID().uuidString)"
            let uploadURL = FileManager.default.temporaryDirectory
                .appendingPathComponent("pocket-ipa-upload-\(UUID().uuidString).tmp")
            temporaryUpload = uploadURL
            guard FileManager.default.createFile(atPath: uploadURL.path, contents: nil) else {
                throw NSError(domain: "PocketIPAStudio", code: 1, userInfo: [
                    NSLocalizedDescriptionKey: "Could not create the temporary upload file."
                ])
            }

            let safeFilename = "upload.ipa"
            let header = "--\(boundary)\r\nContent-Disposition: form-data; name=\"file\"; filename=\"\(safeFilename)\"\r\nContent-Type: application/octet-stream\r\n\r\n"
            do {
                let output = try FileHandle(forWritingTo: uploadURL)
                let input = try FileHandle(forReadingFrom: selectedFile)
                defer {
                    try? output.close()
                    try? input.close()
                }

                try output.write(contentsOf: Data(header.utf8))
                while let chunk = try input.read(upToCount: 1024 * 1024), !chunk.isEmpty {
                    try output.write(contentsOf: chunk)
                }
                try output.write(contentsOf: Data("\r\n--\(boundary)--\r\n".utf8))
            }

            components.path = components.path
                .trimmingCharacters(in: CharacterSet(charactersIn: "/"))
            components.path = "/" + (components.path.isEmpty ? "" : components.path + "/") + "v1/ipa/inspect"
            guard let endpoint = components.url else {
                status = "The API address could not be constructed."
                return
            }

            var request = URLRequest(url: endpoint)
            request.httpMethod = "POST"
            request.setValue("Bearer \(token)", forHTTPHeaderField: "Authorization")
            request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
            request.timeoutInterval = 600

            status = "Uploading IPA and inspecting metadata…"
            let (data, response) = try await URLSession.shared.upload(for: request, fromFile: uploadURL)
            guard let http = response as? HTTPURLResponse else {
                status = "The server returned an invalid response."
                return
            }

            let body = String(data: data, encoding: .utf8) ?? "The server response could not be displayed."
            guard (200..<300).contains(http.statusCode) else {
                status = "Upload failed (HTTP \(http.statusCode)). Check the API address, token, and server logs."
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
