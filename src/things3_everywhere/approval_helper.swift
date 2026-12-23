// Touch ID approver for command-line assistants.
//
// The private key lives in the Secure Enclave and requires user presence
// (Touch ID or the Mac password) for every signature. The bridge verifies the
// signature with the public key; an assistant cannot produce one by itself.
//
//   things3e-approve init        create the key once; prints the public key
//   things3e-approve approve     JSON on stdin {title, detail, reason, payload(base64), view?}
//                                shows the details, asks for Touch ID, signs payload
//   things3e-approve preview PNG [dark]
//                                draws the same panel to a PNG; never prompts or signs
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

struct Row: Decodable {
    let kind: String?
    let text: String
}

struct Display: Decodable {
    let kind: String
    let subtitle: String
    let rows: [Row]
    let footnote: String
    let action: String
}

struct Request: Decodable {
    let title: String
    let detail: String
    let reason: String
    let payload: String
    let view: Display?

    // Older callers send only `detail`; show it one row per line.
    var display: Display {
        view ?? Display(kind: "plan", subtitle: "An assistant asked to change Things.",
                        rows: detail.split(separator: "\n").map { Row(kind: nil, text: String($0)) },
                        footnote: "Cancel writes nothing.", action: "Continue")
    }
}

// MARK: - Approval panel

let panelWidth: CGFloat = 460
let rowInset = NSEdgeInsets(top: 11, left: 14, bottom: 11, right: 14)
let maxVisibleRows = 7
let maxListHeight: CGFloat = 300
let listPadding: CGFloat = 5  // above the first row and below the last

func symbol(for kind: String?) -> (String, NSColor) {
    switch kind ?? "" {
    case "create_tasks": return ("plus.circle.fill", .systemGreen)
    case "create_projects": return ("folder.fill.badge.plus", .systemBlue)
    case "create_areas": return ("square.stack.fill", .systemTeal)
    case "create_tags": return ("tag.fill", .systemOrange)
    case "edit_tasks", "edit_projects", "edit_areas", "edit_tags": return ("pencil.circle.fill", .systemBlue)
    case "schedule_tasks": return ("calendar.circle.fill", .systemRed)
    case "change_deadlines": return ("flag.fill", .systemRed)
    case "move_tasks", "move_projects": return ("arrow.right.circle.fill", .systemIndigo)
    case "complete_tasks", "complete_projects": return ("checkmark.circle.fill", .systemBlue)
    case "cancel_tasks", "cancel_projects": return ("xmark.circle.fill", .systemGray)
    case "reopen_tasks", "reopen_projects": return ("arrow.counterclockwise.circle.fill", .systemBlue)
    case "delete_tasks", "delete_projects": return ("trash.fill", .systemRed)
    case "restore_tasks", "restore_projects": return ("arrow.uturn.backward.circle.fill", .systemGreen)
    default: return ("circle.fill", .tertiaryLabelColor)
    }
}

// Item names arrive in straight quotes; show them in curly quotes and semibold.
func styled(_ text: String, size: CGFloat, color: NSColor = .labelColor) -> NSAttributedString {
    let text = text.replacingOccurrences(of: "'", with: "\u{2019}")
    let parts = text.components(separatedBy: "\"")
    let regular: [NSAttributedString.Key: Any] = [.font: NSFont.systemFont(ofSize: size), .foregroundColor: color]
    guard parts.count % 2 == 1 else { return NSAttributedString(string: text, attributes: regular) }
    let result = NSMutableAttributedString()
    for (index, part) in parts.enumerated() {
        if index % 2 == 1 {
            result.append(NSAttributedString(string: "\u{201C}\(part)\u{201D}", attributes: [
                .font: NSFont.systemFont(ofSize: size, weight: .semibold), .foregroundColor: color]))
        } else {
            result.append(NSAttributedString(string: part, attributes: regular))
        }
    }
    return result
}

func label(_ text: NSAttributedString, width: CGFloat) -> NSTextField {
    let field = NSTextField(labelWithAttributedString: text)
    field.lineBreakMode = .byWordWrapping
    field.maximumNumberOfLines = 0
    field.preferredMaxLayoutWidth = width
    field.isSelectable = true
    field.setContentCompressionResistancePriority(.required, for: .vertical)
    field.setContentHuggingPriority(.required, for: .vertical)
    return field
}

func symbolView(_ name: String, _ color: NSColor, size: CGFloat) -> NSImageView {
    let config = NSImage.SymbolConfiguration(pointSize: size, weight: .medium)
    let image = (NSImage(systemSymbolName: name, accessibilityDescription: nil)
                 ?? NSImage(systemSymbolName: "circle.fill", accessibilityDescription: nil)!)
        .withSymbolConfiguration(config)
    let view = NSImageView(image: image!)
    view.contentTintColor = color
    view.translatesAutoresizingMaskIntoConstraints = false
    NSLayoutConstraint.activate([view.widthAnchor.constraint(equalToConstant: size + 6)])
    view.setContentHuggingPriority(.required, for: .horizontal)
    return view
}

final class Background: NSView {
    override func draw(_ dirtyRect: NSRect) {
        NSColor.windowBackgroundColor.setFill()
        dirtyRect.fill()
    }
}

final class Flipped: NSView {
    override var isFlipped: Bool { true }
}

// A grouped-list card: rounded fill with a hairline border, drawn so it follows light/dark mode.
final class Card: NSView {
    override func draw(_ dirtyRect: NSRect) {
        let path = NSBezierPath(roundedRect: bounds.insetBy(dx: 0.25, dy: 0.25), xRadius: 10, yRadius: 10)
        NSColor.controlBackgroundColor.setFill()
        path.fill()
        NSColor.separatorColor.setStroke()
        path.lineWidth = 0.5
        path.stroke()
    }
}

func pin(_ child: NSView, in parent: NSView, leading: CGFloat = 0, vertical: CGFloat = 0) {
    child.translatesAutoresizingMaskIntoConstraints = false
    parent.addSubview(child)
    NSLayoutConstraint.activate([
        child.topAnchor.constraint(equalTo: parent.topAnchor, constant: vertical),
        child.bottomAnchor.constraint(equalTo: parent.bottomAnchor, constant: -vertical),
        child.leadingAnchor.constraint(equalTo: parent.leadingAnchor, constant: leading),
        child.trailingAnchor.constraint(equalTo: parent.trailingAnchor),
    ])
}

final class ApprovalPanel: NSObject {
    let panel: NSPanel
    private(set) var approved = false

    init(_ request: Request) {
        let display = request.display
        panel = NSPanel(contentRect: NSRect(x: 0, y: 0, width: panelWidth, height: 300),
                        styleMask: [.titled, .fullSizeContentView], backing: .buffered, defer: false)
        super.init()
        panel.titlebarAppearsTransparent = true
        panel.titleVisibility = .hidden
        panel.isMovableByWindowBackground = true
        panel.level = .floating
        panel.title = request.title
        let inner = panelWidth - 48

        // Header: Things icon, question, one-line explanation.
        let icon = NSImageView()
        if let app = NSWorkspace.shared.urlForApplication(withBundleIdentifier: "com.culturedcode.ThingsMac") {
            icon.image = NSWorkspace.shared.icon(forFile: app.path)
        } else {
            icon.image = NSImage(systemSymbolName: "checkmark.circle.fill", accessibilityDescription: nil)
        }
        icon.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([icon.widthAnchor.constraint(equalToConstant: 56),
                                     icon.heightAnchor.constraint(equalToConstant: 56)])
        let textWidth = inner - 56 - 12
        let title = label(NSAttributedString(string: request.title, attributes: [
            .font: NSFont.systemFont(ofSize: 15, weight: .semibold), .foregroundColor: NSColor.labelColor]), width: textWidth)
        let subtitle = label(styled(display.subtitle, size: 12, color: .secondaryLabelColor), width: textWidth)
        let headerText = NSStackView(views: [title, subtitle])
        headerText.orientation = .vertical
        headerText.alignment = .leading
        headerText.spacing = 4
        // Icon and text centred on each other; the header is exactly as tall as the taller one.
        let header = NSView()
        header.translatesAutoresizingMaskIntoConstraints = false
        headerText.translatesAutoresizingMaskIntoConstraints = false
        header.addSubview(icon)
        header.addSubview(headerText)
        let fit = header.heightAnchor.constraint(equalToConstant: 0)
        fit.priority = .defaultLow
        NSLayoutConstraint.activate([
            icon.leadingAnchor.constraint(equalTo: header.leadingAnchor),
            icon.centerYAnchor.constraint(equalTo: header.centerYAnchor),
            icon.topAnchor.constraint(greaterThanOrEqualTo: header.topAnchor),
            headerText.leadingAnchor.constraint(equalTo: icon.trailingAnchor, constant: 12),
            headerText.trailingAnchor.constraint(equalTo: header.trailingAnchor),
            headerText.centerYAnchor.constraint(equalTo: header.centerYAnchor),
            headerText.topAnchor.constraint(greaterThanOrEqualTo: header.topAnchor),
            header.widthAnchor.constraint(equalToConstant: inner),
            fit,
        ])

        // Rows: one per change or permission, in a rounded grouped list.
        let list = NSStackView()
        list.orientation = .vertical
        list.alignment = .leading
        list.spacing = 0
        var rowEnds: [CGFloat] = []  // where each row ends, its bottom inset included
        for (index, row) in display.rows.enumerated() {
            if index > 0 {
                let line = NSBox()
                line.boxType = .separator
                let holder = NSView()
                pin(line, in: holder, leading: rowInset.left + 22 + 10)
                holder.translatesAutoresizingMaskIntoConstraints = false
                NSLayoutConstraint.activate([holder.widthAnchor.constraint(equalToConstant: inner),
                                             holder.heightAnchor.constraint(equalToConstant: 1)])
                list.addArrangedSubview(holder)
            }
            // Explicit row layout: equal top/bottom inset, symbol centred on the first text line.
            let (name, color) = symbol(for: row.kind)
            let glyph = symbolView(name, color, size: 15)
            let text = label(styled(row.text, size: 13), width: inner - rowInset.left - 22 - 10 - rowInset.right)
            text.translatesAutoresizingMaskIntoConstraints = false
            let item = NSView()
            item.translatesAutoresizingMaskIntoConstraints = false
            item.addSubview(glyph)
            item.addSubview(text)
            let firstLine = ceil(NSFont.systemFont(ofSize: 13).boundingRectForFont.height)
            NSLayoutConstraint.activate([
                item.widthAnchor.constraint(equalToConstant: inner),
                glyph.leadingAnchor.constraint(equalTo: item.leadingAnchor, constant: rowInset.left),
                glyph.centerYAnchor.constraint(equalTo: text.topAnchor, constant: firstLine / 2),
                text.leadingAnchor.constraint(equalTo: glyph.trailingAnchor, constant: 10),
                text.trailingAnchor.constraint(lessThanOrEqualTo: item.trailingAnchor, constant: -rowInset.right),
                text.topAnchor.constraint(equalTo: item.topAnchor, constant: rowInset.top),
                text.bottomAnchor.constraint(equalTo: item.bottomAnchor, constant: -rowInset.bottom),
            ])
            list.addArrangedSubview(item)
            rowEnds.append((rowEnds.last.map { $0 + 1 } ?? 0) + item.fittingSize.height)
        }
        let card = Card()
        card.translatesAutoresizingMaskIntoConstraints = false
        let document = Flipped()
        pin(list, in: document)
        document.translatesAutoresizingMaskIntoConstraints = false
        document.widthAnchor.constraint(equalToConstant: inner).isActive = true
        let fullHeight = document.fittingSize.height
        if display.rows.count > maxVisibleRows {
            let scroll = NSScrollView()
            scroll.drawsBackground = false
            scroll.hasVerticalScroller = true
            scroll.autohidesScrollers = true
            scroll.documentView = document
            document.topAnchor.constraint(equalTo: scroll.contentView.topAnchor).isActive = true
            pin(scroll, in: card, vertical: listPadding)
            // End after a whole row and before its divider, so the last one visible is never cut off.
            let shown = rowEnds.prefix(maxVisibleRows).last { $0 <= maxListHeight } ?? maxListHeight
            card.heightAnchor.constraint(equalToConstant: min(fullHeight, shown - 1) + 2 * listPadding).isActive = true
        } else {
            pin(document, in: card, vertical: listPadding)
        }

        // Footnote and buttons. A clipped list says so: nothing is approved unseen without a hint.
        let overflow = display.rows.count > maxVisibleRows
        let footnote = (overflow ? "Scroll to review all \(display.rows.count) items. " : "") + display.footnote
        let note = NSStackView(views: [symbolView(overflow ? "arrow.up.and.down.circle" : "info.circle",
                                                  .secondaryLabelColor, size: 11),
                                       label(styled(footnote, size: 11, color: .secondaryLabelColor),
                                             width: inner - 17 - 6)])
        note.alignment = .firstBaseline
        note.spacing = 6
        let cancel = NSButton(title: "Cancel", target: nil, action: nil)
        cancel.keyEquivalent = "\u{1b}"
        let confirm = NSButton(title: display.action, target: nil, action: nil)
        confirm.image = NSImage(systemSymbolName: "touchid", accessibilityDescription: "Touch ID")
        confirm.imagePosition = .imageLeading
        confirm.keyEquivalent = "\r"
        for button in [cancel, confirm] {
            button.bezelStyle = .rounded
            button.controlSize = .large
            button.translatesAutoresizingMaskIntoConstraints = false
            button.widthAnchor.constraint(greaterThanOrEqualToConstant: 96).isActive = true
        }
        let spacer = NSView()
        spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let buttons = NSStackView(views: [spacer, cancel, confirm])
        buttons.spacing = 10
        buttons.translatesAutoresizingMaskIntoConstraints = false

        let root = NSStackView(views: [header, card, note, buttons])
        root.orientation = .vertical
        root.alignment = .leading
        root.spacing = 16
        // Keep a 16pt visible gap under the text, whether the icon or the text is the taller of the two.
        let iconSlack = max(0, (56 - headerText.fittingSize.height) / 2)
        root.setCustomSpacing(max(4, 16 - iconSlack), after: header)
        root.setCustomSpacing(12, after: card)
        root.setCustomSpacing(22, after: note)
        root.edgeInsets = NSEdgeInsets(top: 16, left: 24, bottom: 22, right: 24)
        root.translatesAutoresizingMaskIntoConstraints = false
        NSLayoutConstraint.activate([card.widthAnchor.constraint(equalToConstant: inner),
                                     buttons.widthAnchor.constraint(equalToConstant: inner)])
        let background = Background()
        background.addSubview(root)
        NSLayoutConstraint.activate([
            // Any extra height (the transparent title bar strip) becomes top margin, not stretched content.
            root.topAnchor.constraint(greaterThanOrEqualTo: background.topAnchor, constant: 4),
            root.leadingAnchor.constraint(equalTo: background.leadingAnchor),
            root.trailingAnchor.constraint(equalTo: background.trailingAnchor),
            root.bottomAnchor.constraint(equalTo: background.bottomAnchor),
            root.widthAnchor.constraint(equalToConstant: panelWidth),
        ])
        panel.contentView = background
        cancel.target = self
        cancel.action = #selector(decline)
        confirm.target = self
        confirm.action = #selector(accept)
        for stack in [root, headerText, note, buttons] {
            stack.setHuggingPriority(.required, for: .vertical)
        }
        for stack in [root, headerText, list] {
            stack.distribution = .fill  // exact spacing; the default treats spacing as a minimum
        }
        background.layoutSubtreeIfNeeded()
        panel.setContentSize(background.fittingSize)
        panel.initialFirstResponder = confirm
    }

    @objc func accept() { approved = true; NSApp.stopModal() }
    @objc func decline() { NSApp.stopModal() }

    func run() -> Bool {
        panel.center()
        NSApp.activate(ignoringOtherApps: true)
        panel.makeKeyAndOrderFront(nil)
        let timer = Timer(timeInterval: displaySeconds, repeats: false) { _ in NSApp.abortModal() }
        RunLoop.main.add(timer, forMode: .modalPanel)
        NSApp.runModal(for: panel)
        timer.invalidate()
        panel.orderOut(nil)
        return approved
    }

    // Draw the panel into a PNG without showing it: no Touch ID, nothing signed.
    func render(to url: URL, appearance: NSAppearance.Name) -> Bool {
        panel.appearance = NSAppearance(named: appearance)
        guard let view = panel.contentView else { return false }
        var ok = false
        panel.appearance!.performAsCurrentDrawingAppearance {
            view.layoutSubtreeIfNeeded()
            guard let rep = view.bitmapImageRepForCachingDisplay(in: view.bounds) else { return }
            view.cacheDisplay(in: view.bounds, to: rep)
            if let data = rep.representation(using: .png, properties: [:]) {
                ok = (try? data.write(to: url)) != nil
            }
        }
        return ok
    }
}

// Show the full request. Approving here alone signs nothing: Touch ID follows.
func review(_ request: Request) -> Bool {
    let app = NSApplication.shared
    app.setActivationPolicy(.accessory)
    return ApprovalPanel(request).run()
}

func preview(_ path: String, dark: Bool) -> Never {
    let input = FileHandle.standardInput.readDataToEndOfFile()
    guard input.count <= 200_000, let request = try? JSONDecoder().decode(Request.self, from: input) else {
        fail("INVALID_REQUEST")
    }
    NSApplication.shared.setActivationPolicy(.prohibited)
    let ok = ApprovalPanel(request).render(to: URL(fileURLWithPath: path), appearance: dark ? .darkAqua : .aqua)
    ok ? emit(["outcome": "rendered"], 0) : fail("RENDER_FAILED")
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
case "preview":
    let args = Array(CommandLine.arguments.dropFirst(2))
    guard let path = args.first else { fail("USAGE") }
    preview(path, dark: args.dropFirst().first == "dark")
case "--version": emit(["protocol": 1], 0)
default: fail("USAGE")
}
