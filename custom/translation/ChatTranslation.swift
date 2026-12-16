import Foundation
import NaturalLanguage
import SwiftUI
import Translation
import UIKit

// The C strings are borrowed for the duration of each call only.
public typealias ChatTranslationReply = @convention(c) (UInt64, UnsafePointer<CChar>?) -> Void

@_cdecl("og_chat_translate")
public func translateChat(_ json: UnsafePointer<CChar>, _ mode: UInt8,
                          _ id: UInt64, _ reply: @escaping ChatTranslationReply) {
    guard #available(iOS 18.0, *) else {
        "unsupported".withCString { reply(id, $0) }
        return
    }
    guard let texts = try? JSONDecoder().decode([String].self, from: Data(String(cString: json).utf8)) else {
        reply(id, nil)
        return
    }
    let code: String
    switch mode {
    case 0: code = "es"
    case 1: code = "ru"
    case 2: code = "en"
    case 3:
        guard texts.count == 1, let text = texts.first else {
            reply(id, nil)
            return
        }
        let recognizer = NLLanguageRecognizer()
        recognizer.languageConstraints = [.english, .spanish]
        recognizer.processString(text)
        code = recognizer.dominantLanguage == .english ? "en" : "es"
    default:
        reply(id, nil)
        return
    }
    Task { @MainActor in
        let source = Locale.Language(identifier: code)
        let target = Locale.Language(identifier: code == "ru" ? "es" : "ru")
        let configuration: TranslationSession.Configuration
        if #available(iOS 26.4, *) {
            let power = ProcessInfo.processInfo
            let constrained = power.isLowPowerModeEnabled || power.thermalState != .nominal
            let availability = LanguageAvailability(preferredStrategy: .highFidelity)
            let status = await availability.status(from: source, to: target)
            let strategy: TranslationSession.Strategy
            switch status {
            case .installed, .supported: strategy = constrained ? .lowLatency : .highFidelity
            default: strategy = .lowLatency
            }
            configuration = .init(source: source, target: target, preferredStrategy: strategy)
        } else {
            configuration = .init(source: source, target: target)
        }
        ChatTranslationJob(id: id, reply: reply).start(texts, configuration: configuration)
    }
}

@available(iOS 18.0, *)
@MainActor
private final class ChatTranslationJob {
    let id: UInt64
    private var reply: ChatTranslationReply?
    private weak var host: UIViewController?
    private var backgroundObserver: NSObjectProtocol?

    init(id: UInt64, reply: @escaping ChatTranslationReply) {
        self.id = id
        self.reply = reply
    }

    func start(_ texts: [String], configuration: TranslationSession.Configuration) {
        guard let window = UIApplication.shared.connectedScenes
            .compactMap({ $0 as? UIWindowScene })
            .first(where: { $0.activationState == .foregroundActive })?.keyWindow,
              var parent = window.rootViewController else {
            finish(nil)
            return
        }
        while let presented = parent.presentedViewController { parent = presented }

        // Keep Apple's download sheet attached to a live view. No separate
        // window, keyboard changes or hit targets over the conversation.
        let content = Color.clear.translationTask(configuration) { [self] session in
            do {
                let requests = texts.map { TranslationSession.Request(sourceText: $0) }
                let results = try await session.translations(from: requests)
                let data = try JSONEncoder().encode(results.map { $0.targetText })
                await self.finish(String(decoding: data, as: UTF8.self))
            } catch {
                await self.finish(nil)
            }
        }
        let controller = UIHostingController(rootView: content)
        host = controller
        parent.addChild(controller)
        controller.view.frame = CGRect(x: 0, y: 0, width: 1, height: 1)
        controller.view.backgroundColor = .clear
        controller.view.isUserInteractionEnabled = false
        controller.view.accessibilityElementsHidden = true
        parent.view.addSubview(controller.view)
        controller.didMove(toParent: parent)
        backgroundObserver = NotificationCenter.default.addObserver(forName: UIApplication.didEnterBackgroundNotification, object: nil, queue: .main) { [weak self] _ in
            Task { @MainActor in self?.finish(nil) }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 180) { [weak self] in
            self?.finish(nil)
        }
    }

    private func finish(_ result: String?) {
        guard let callback = reply else { return }
        reply = nil
        if let observer = backgroundObserver { NotificationCenter.default.removeObserver(observer) }
        backgroundObserver = nil
        host?.willMove(toParent: nil)
        host?.view.removeFromSuperview()
        host?.removeFromParent()
        if let result {
            result.withCString { callback(id, $0) }
        } else {
            callback(id, nil)
        }
    }
}
