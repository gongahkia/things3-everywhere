// Touch ID approver for command-line assistants.
//
// The private key lives in the Secure Enclave and requires user presence
// (Touch ID or the Mac password) for every signature. The bridge verifies the
// signature with the public key; an assistant cannot produce one by itself.
//
//   things3e-approve init        create the key once; prints the public key
//   things3e-approve approve     JSON on stdin {title, detail, reason, payload(base64)}
//                                shows the details, asks for Touch ID, signs payload
//
// Exit codes: 0 approved, 3 declined, 4 canceled or timed out, 2 usage/setup error.

import AppKit
import CryptoKit
import Foundation
import LocalAuthentication
import Security

let folder = FileManager.default.homeDirectoryForCurrentUser
    .appendingPathComponent("Library/Application Support/Things3Everywhere/approval", isDirectory: true)
let blobURL = folder.appendingPathComponent("key.se")
let publicURL = folder.appendingPathComponent("key.pub")
let displaySeconds: TimeInterval = 120

func emit(_ object: [String: Any], _ code: Int32) -> Never {
    let data = try! JSONSerialization.data(withJSONObject: object, options: [.sortedKeys])
    FileHandle.standardOutput.write(data)
    FileHandle.standardOutput.write("\n".data(using: .utf8)!)
    exit(code)
}

func fail(_ code: String) -> Never { emit(["outcome": "error", "code": code], 2) }

func writePrivate(_ data: Data, _ url: URL) throws {
    let staging = url.appendingPathExtension("tmp")
    FileManager.default.createFile(atPath: staging.path, contents: data, attributes: [.posixPermissions: 0o600])
    _ = try FileManager.default.replaceItemAt(url, withItemAt: staging)
}

func initialize() -> Never {
    guard SecureEnclave.isAvailable else { fail("SECURE_ENCLAVE_UNAVAILABLE") }
    if let blob = try? Data(contentsOf: blobURL),
       let key = try? SecureEnclave.P256.Signing.PrivateKey(dataRepresentation: blob) {
        emit(["outcome": "ready", "public_key": key.publicKey.rawRepresentation.base64EncodedString()], 0)
    }
    do {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true,
                                                attributes: [.posixPermissions: 0o700])
        var error: Unmanaged<CFError>?
        guard let access = SecAccessControlCreateWithFlags(
            nil, kSecAttrAccessibleWhenUnlockedThisDeviceOnly, [.privateKeyUsage, .userPresence], &error) else {
            fail("ACCESS_CONTROL_UNAVAILABLE")
        }
        let key = try SecureEnclave.P256.Signing.PrivateKey(accessControl: access)
        try writePrivate(key.dataRepresentation, blobURL)
        try writePrivate(key.publicKey.rawRepresentation, publicURL)
        emit(["outcome": "created", "public_key": key.publicKey.rawRepresentation.base64EncodedString()], 0)
    } catch {
        fail("KEY_CREATION_FAILED")
    }
}

struct Request: Decodable {
    let title: String
    let detail: String
    let reason: String
    let payload: String
}

// Show the full request. Clicking Continue alone approves nothing: Touch ID follows.
func review(_ request: Request) -> Bool {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    app.activate(ignoringOtherApps: true)
    let alert = NSAlert()
    alert.messageText = request.title
    alert.informativeText = "Review the changes below. Touch ID is required next. Cancel writes nothing."
    alert.addButton(withTitle: "Continue to Touch ID")
    alert.addButton(withTitle: "Cancel")
    alert.buttons[1].keyEquivalent = "\u{1b}"
    alert.buttons[0].keyEquivalent = ""
    let scroll = NSScrollView(frame: NSRect(x: 0, y: 0, width: 460, height: 220))
    scroll.hasVerticalScroller = true
    scroll.borderType = .bezelBorder
    let text = NSTextView(frame: scroll.bounds)
    text.isEditable = false
    text.isSelectable = true
    text.font = NSFont.monospacedSystemFont(ofSize: 11, weight: .regular)
    text.string = request.detail
    text.autoresizingMask = [.width]
    scroll.documentView = text
    alert.accessoryView = scroll
    alert.window.level = .floating
    let timer = Timer(timeInterval: displaySeconds, repeats: false) { _ in app.abortModal() }
    RunLoop.main.add(timer, forMode: .modalPanel)
    let response = alert.runModal()
    timer.invalidate()
    return response == .alertFirstButtonReturn
}

func approve() -> Never {
    let input = FileHandle.standardInput.readDataToEndOfFile()
    guard input.count <= 200_000, let request = try? JSONDecoder().decode(Request.self, from: input),
          let payload = Data(base64Encoded: request.payload), !payload.isEmpty else {
        fail("INVALID_REQUEST")
    }
    guard let blob = try? Data(contentsOf: blobURL) else { fail("APPROVAL_NOT_SET_UP") }
    guard review(request) else { emit(["outcome": "declined"], 3) }

    let context = LAContext()
    context.touchIDAuthenticationAllowableReuseDuration = 0
    context.localizedCancelTitle = "Cancel"
    var policyError: NSError?
    guard context.canEvaluatePolicy(.deviceOwnerAuthentication, error: &policyError) else {
        fail("AUTHENTICATION_UNAVAILABLE")
    }
    let done = DispatchSemaphore(value: 0)
    var granted = false
    var canceled = false
    context.evaluatePolicy(.deviceOwnerAuthentication, localizedReason: request.reason) { ok, error in
        granted = ok
        if let error = error as? LAError, [.userCancel, .systemCancel, .appCancel].contains(error.code) {
            canceled = true
        }
        done.signal()
    }
    if done.wait(timeout: .now() + displaySeconds) == .timedOut {
        context.invalidate()
        emit(["outcome": "canceled"], 4)
    }
    guard granted else { emit(["outcome": canceled ? "canceled" : "declined"], canceled ? 4 : 3) }
    do {
        let key = try SecureEnclave.P256.Signing.PrivateKey(dataRepresentation: blob, authenticationContext: context)
        let signature = try key.signature(for: payload)
        emit(["outcome": "approved", "signature": signature.derRepresentation.base64EncodedString()], 0)
    } catch {
        fail("SIGNING_FAILED")
    }
}

switch CommandLine.arguments.dropFirst().first {
case "init": initialize()
case "approve": approve()
case "--version": emit(["protocol": 1], 0)
default: fail("USAGE")
}
