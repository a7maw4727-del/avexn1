import SwiftUI

@main
struct PocketIPAStudioApp: App {
    var body: some Scene {
        WindowGroup {
            HomeView()
        }
    }
}

struct HomeView: View {
    var body: some View {
        NavigationStack {
            List {
                Section("Workspace") {
                    Label("IPA inspection", systemImage: "doc.text.magnifyingglass")
                    Text("Upload and inspect an IPA from the web workspace when the API is configured.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                Section("Builds") {
                    Label("Source project builds", systemImage: "hammer")
                    Text("Cloud builds require a configured macOS workflow. Device installation requires Apple signing.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
                Section("Status") {
                    Label("Starter interface", systemImage: "checkmark.circle")
                    Text("This app is a UI foundation; upload, AI editing, and signing are not yet connected in this client.")
                        .font(.footnote)
                        .foregroundStyle(.secondary)
                }
            }
            .navigationTitle("Pocket IPA Studio")
        }
    }
}
