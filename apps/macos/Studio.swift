import AppKit
import UniformTypeIdentifiers
import WebKit

@MainActor
final class Studio: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKDownloadDelegate, WKUIDelegate {
    private let window = NSWindow(
        contentRect: NSRect(x: 0, y: 0, width: 1180, height: 850),
        styleMask: [.titled, .closable, .miniaturizable, .resizable],
        backing: .buffered,
        defer: false
    )
    private let webView = WKWebView()
    private let backend = Process()
    private let lifetime = Pipe()
    private var port: Int?
    private var quitting = false
    private var startupFailed = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        installMenu()
        window.appearance = NSAppearance(named: .darkAqua)
        window.title = "Studio"
        window.minSize = NSSize(width: 420, height: 480)
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        showStatus("Starting Studio…")
        startBackend()
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard backend.isRunning else { return .terminateNow }
        quitting = true
        try? lifetime.fileHandleForWriting.close()
        DispatchQueue.main.asyncAfter(deadline: .now() + 5) { [weak self] in
            if let self, self.backend.isRunning { self.backend.terminate() }
        }
        return .terminateLater
    }

    private func startBackend() {
        guard
            let project = Bundle.main.object(forInfoDictionaryKey: "StudioProjectDirectory") as? String,
            let uv = Bundle.main.object(forInfoDictionaryKey: "StudioUVPath") as? String,
            let assets = Bundle.main.resourceURL?.appendingPathComponent("Web"),
            FileManager.default.isExecutableFile(atPath: uv),
            FileManager.default.isReadableFile(atPath: "\(project)/.env.r2")
        else {
            failStartup("Studio needs the original project folder, uv, and a readable .env.r2 file.")
            return
        }

        let ready = Pipe()
        backend.executableURL = URL(fileURLWithPath: uv)
        backend.currentDirectoryURL = URL(fileURLWithPath: project, isDirectory: true)
        backend.arguments = [
            "run", "--offline", "--no-sync", "--env-file", ".env.r2", "--",
            "python", "-m", "apps.api.desktop", assets.path,
        ]
        backend.standardInput = lifetime
        backend.standardOutput = ready
        backend.terminationHandler = { [weak self] _ in
            Task { @MainActor in
                guard let self else { return }
                if self.quitting {
                    NSApp.reply(toApplicationShouldTerminate: true)
                } else if self.port == nil {
                    self.failStartup("Studio could not start FastAPI. Check .env.r2 and rebuild the app.")
                } else {
                    self.showStatus("The local backend stopped. Quit and reopen Studio to restart it.")
                }
            }
        }

        do {
            try backend.run()
        } catch {
            failStartup("Studio could not launch uv. Rebuild the app from the project folder.")
            return
        }

        DispatchQueue.global(qos: .userInitiated).async { [weak self, handle = ready.fileHandleForReading] in
            var line = Data()
            for _ in 0..<6 {
                guard let byte = try? handle.read(upToCount: 1), !byte.isEmpty else { break }
                if byte.first == 10 { break }
                line.append(byte)
            }
            let port = String(data: line, encoding: .utf8).flatMap(Int.init)
            Task { @MainActor in
                guard let self, let port, (1...65535).contains(port), !self.quitting, !self.startupFailed else { return }
                guard let url = URL(string: "http://127.0.0.1:\(port)/") else { return }
                self.port = port
                self.webView.navigationDelegate = self
                self.webView.uiDelegate = self
                self.window.contentView = self.webView
                self.webView.load(URLRequest(url: url))
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) { [weak self] in
            guard let self, self.port == nil, !self.quitting, !self.startupFailed else { return }
            try? self.lifetime.fileHandleForWriting.close()
            self.failStartup("FastAPI took too long to start. Check the local database and reopen Studio.")
        }
    }

    private func failStartup(_ message: String) {
        guard !startupFailed else { return }
        startupFailed = true
        showStatus(message)
    }

    private func showStatus(_ message: String) {
        let view = NSView()
        let label = NSTextField(wrappingLabelWithString: message)
        label.alignment = .center
        label.translatesAutoresizingMaskIntoConstraints = false
        view.addSubview(label)
        NSLayoutConstraint.activate([
            label.centerXAnchor.constraint(equalTo: view.centerXAnchor),
            label.centerYAnchor.constraint(equalTo: view.centerYAnchor),
            label.widthAnchor.constraint(lessThanOrEqualTo: view.widthAnchor, constant: -48),
        ])
        window.contentView = view
    }

    private func installMenu() {
        let bar = NSMenu()
        let application = NSMenuItem()
        let studio = NSMenu()
        studio.addItem(withTitle: "Quit Studio", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        application.submenu = studio
        bar.addItem(application)

        let editing = NSMenuItem()
        let edit = NSMenu(title: "Edit")
        edit.addItem(withTitle: "Undo", action: Selector(("undo:")), keyEquivalent: "z")
        let redo = edit.addItem(withTitle: "Redo", action: Selector(("redo:")), keyEquivalent: "z")
        redo.keyEquivalentModifierMask = [.command, .shift]
        edit.addItem(.separator())
        edit.addItem(withTitle: "Cut", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "Paste", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editing.submenu = edit
        bar.addItem(editing)
        NSApp.mainMenu = bar
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo) async -> [URL]? {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.jpeg, .png, .webP]
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        return await panel.beginSheetModal(for: window) == .OK ? panel.urls : nil
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction) async -> WKNavigationActionPolicy {
        let url = action.request.url
        if url?.scheme == "http", url?.host == "127.0.0.1", url?.port == port {
            return .allow
        }
        if url?.scheme == "https", url?.host?.hasSuffix(".r2.cloudflarestorage.com") == true {
            return .download
        }
        return .cancel
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        NSLog("Studio loaded the local workspace.")
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if (error as NSError).code != NSURLErrorCancelled {
            showStatus("Studio could not load the workspace. Quit and reopen Studio to try again.")
        }
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String) async -> URL? {
        guard let directory = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask).first else {
            return nil
        }
        let filename = (suggestedFilename as NSString).lastPathComponent
        guard !filename.isEmpty, filename != ".", filename != ".." else {
            return nil
        }
        var destination = directory.appendingPathComponent(filename)
        if FileManager.default.fileExists(atPath: destination.path) {
            destination = directory.appendingPathComponent("\(UUID().uuidString)-\(filename)")
        }
        return destination
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        let alert = NSAlert()
        alert.messageText = "Download failed"
        alert.informativeText = "Try downloading the file again."
        alert.beginSheetModal(for: window)
    }
}

let app = NSApplication.shared
let studio = Studio()
app.delegate = studio
app.setActivationPolicy(.regular)
app.run()
