import AppKit
import Darwin

private let scheme = "things3everywhere-callback"

private func deliver(_ url: URL) {
    guard url.absoluteString.utf8.count <= 4200,
          let parts = URLComponents(url: url, resolvingAgainstBaseURL: false),
          parts.scheme == scheme, parts.host == "ack", parts.port == nil,
          parts.user == nil, parts.password == nil, parts.fragment == nil else { return }
    let path = parts.percentEncodedPath
    guard path.range(of: #"^/things-callback/[0-9a-f]{64}/(success|error|cancel)$"#,
                     options: .regularExpression) != nil else { return }
    let nonce = path.split(separator: "/")[1]
    let target = path + (parts.percentEncodedQuery.map { "?" + $0 } ?? "")
    guard target.utf8.count <= 4096 else { return }
    // keep the rendezvous path in sync with AppCallbacks.address.
    let directory = "/tmp/things3e-\(getuid())-\(nonce)"
    let socketPath = directory + "/ack"
    var info = stat()
    guard lstat(directory, &info) == 0, info.st_uid == getuid(),
          info.st_mode & S_IFMT == S_IFDIR, info.st_mode & 0o777 == 0o700,
          lstat(socketPath, &info) == 0, info.st_uid == getuid(),
          info.st_mode & S_IFMT == S_IFSOCK else { return }

    let socketFD = socket(AF_UNIX, SOCK_DGRAM, 0)
    guard socketFD >= 0 else { return }
    defer { close(socketFD) }
    var bufferSize: Int32 = 8192
    guard fcntl(socketFD, F_SETFL, O_NONBLOCK) == 0,
          setsockopt(socketFD, SOL_SOCKET, SO_SNDBUF, &bufferSize, socklen_t(MemoryLayout<Int32>.size)) == 0 else {
        return
    }

    var address = sockaddr_un()
    let addressSize = MemoryLayout<sockaddr_un>.size
    let name = socketPath.utf8CString
    guard name.count <= MemoryLayout.size(ofValue: address.sun_path) else { return }
    address.sun_len = UInt8(addressSize)
    address.sun_family = sa_family_t(AF_UNIX)
    withUnsafeMutableBytes(of: &address.sun_path) { $0.copyBytes(from: name.map(UInt8.init(bitPattern:))) }
    _ = Data(target.utf8).withUnsafeBytes { bytes in
        withUnsafePointer(to: &address) { pointer in
            pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                sendto(socketFD, bytes.baseAddress, bytes.count, 0, $0, socklen_t(addressSize))
            }
        }
    }
}

@MainActor
private final class Callback: NSObject, NSApplicationDelegate {
    func application(_ application: NSApplication, open urls: [URL]) {
        urls.forEach(deliver)
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        DispatchQueue.main.asyncAfter(deadline: .now() + .seconds(2)) {
            NSApp.terminate(nil)
        }
    }
}

@main
struct CallbackApplication {
    @MainActor static func main() {
        if CommandLine.arguments.dropFirst() == ["--check"] {
            let probe = URL(string: "\(scheme)://ack/")!
            let selected = NSWorkspace.shared.urlForApplication(toOpen: probe)
            guard selected?.resolvingSymlinksInPath().path == Bundle.main.bundleURL.resolvingSymlinksInPath().path else {
                exit(1)
            }
            print("ready")
            return
        }
        let app = NSApplication.shared
        let delegate = Callback()
        app.delegate = delegate
        withExtendedLifetime(delegate) { app.run() }
    }
}
