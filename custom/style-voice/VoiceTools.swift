import Foundation
import AVFoundation
import Speech
import UIKit

public typealias VoiceToolsReply = @convention(c) (UInt64, UnsafePointer<CChar>?) -> Void

@_cdecl("og_voice_tools")
public func voiceTools(_ json: UnsafePointer<CChar>, _ id: UInt64, _ reply: @escaping VoiceToolsReply) {
    let data = Data(String(cString: json).utf8)
    guard let value = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any],
          let action = value["action"] as? String,
          let payload = value["payload"] as? [String: Any] else {
        reply(id, nil)
        return
    }
    Task { @MainActor in
        await VoiceTools.shared.handle(action, payload, id, reply)
    }
}

@MainActor
private func answer(_ id: UInt64, _ reply: VoiceToolsReply, _ value: [String: Any] = [:]) {
    guard let data = try? JSONSerialization.data(withJSONObject: value) else {
        reply(id, nil)
        return
    }
    String(decoding: data, as: UTF8.self).withCString { reply(id, $0) }
}

@MainActor
private final class VoiceTools {
    static let shared = VoiceTools()
    private var recorder: AVAudioRecorder?
    private var recordingURL: URL?
    private var owner: String?
    private var started: Date?
    private let maxBytes = 4 * 1024 * 1024

    private init() {}

    private func clean() {
        if recorder != nil {
            recorder?.stop()
            try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        }
        recorder = nil
        if let url = recordingURL { try? FileManager.default.removeItem(at: url) }
        recordingURL = nil
        started = nil
        owner = nil
    }

    func handle(_ action: String, _ payload: [String: Any], _ id: UInt64, _ reply: @escaping VoiceToolsReply) async {
        if action == "power" {
            let info = ProcessInfo.processInfo
            answer(id, reply, ["constrained": info.isLowPowerModeEnabled || info.thermalState != .nominal])
            return
        }
        if action == "theme" {
            let light = payload["light"] as? Bool ?? false
            for scene in UIApplication.shared.connectedScenes.compactMap({ $0 as? UIWindowScene }) {
                for window in scene.windows {
                    window.overrideUserInterfaceStyle = light ? .light : .dark
                    window.rootViewController?.setNeedsStatusBarAppearanceUpdate()
                }
            }
            answer(id, reply)
            return
        }
        if action == "transcribe" {
            await transcribe(payload, id, reply)
            return
        }
        guard let token = payload["owner"] as? String, UUID(uuidString: token) != nil else {
            answer(id, reply, ["error": "invalid"])
            return
        }
        switch action {
        case "start":
            guard owner == nil else {
                answer(id, reply, ["error": "busy"])
                return
            }
            let allowed = await withCheckedContinuation { (continuation: CheckedContinuation<Bool, Never>) in
                AVAudioSession.sharedInstance().requestRecordPermission { continuation.resume(returning: $0) }
            }
            guard allowed else {
                answer(id, reply, ["error": "microphone"])
                return
            }
            guard UIApplication.shared.applicationState == .active else {
                answer(id, reply, ["error": "unavailable"])
                return
            }
            do {
                let url = FileManager.default.temporaryDirectory.appendingPathComponent("og-voice-" + UUID().uuidString + ".m4a")
                recordingURL = url
                let session = AVAudioSession.sharedInstance()
                try session.setCategory(.playAndRecord, mode: .default, options: [.defaultToSpeaker, .allowBluetooth])
                try session.setActive(true)
                let record = try AVAudioRecorder(url: url, settings: [
                    AVFormatIDKey: Int(kAudioFormatMPEG4AAC),
                    AVSampleRateKey: 32000,
                    AVNumberOfChannelsKey: 1,
                    AVEncoderBitRateKey: 64000,
                    AVEncoderAudioQualityKey: AVAudioQuality.medium.rawValue
                ])
                recorder = record
                owner = token
                record.isMeteringEnabled = true
                guard record.record(forDuration: 60) else { throw NSError(domain: "voice", code: 1) }
                started = Date()
                answer(id, reply)
            } catch {
                clean()
                try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
                answer(id, reply, ["error": "unavailable"])
            }
        case "level":
            guard owner == token, let record = recorder else {
                answer(id, reply, ["error": "unavailable"])
                return
            }
            record.updateMeters()
            let level = min(1.0, max(0.0, Double(record.averagePower(forChannel: 0) + 55) / 55))
            answer(id, reply, ["level": level, "recording": record.isRecording])
        case "stop":
            guard owner == token, let record = recorder, let url = recordingURL else {
                answer(id, reply, ["error": "unavailable"])
                return
            }
            record.stop()
            defer { clean() }
            do {
                let data = try Data(contentsOf: url)
                guard !data.isEmpty, data.count <= maxBytes else { throw NSError(domain: "voice", code: 2) }
                let playback = try AVAudioPlayer(data: data)
                let duration = Int(min(60, playback.duration) * 1000)
                guard duration > 0 else { throw NSError(domain: "voice", code: 3) }
                answer(id, reply, ["data": data.base64EncodedString(), "durationMs": duration])
            } catch {
                answer(id, reply, ["error": "unavailable"])
            }
        case "cancel":
            if owner == token { clean() }
            answer(id, reply)
        default:
            answer(id, reply, ["error": "invalid"])
        }
    }

    private func transcribe(_ payload: [String: Any], _ id: UInt64, _ reply: @escaping VoiceToolsReply) async {
        guard let encoded = payload["data"] as? String, encoded.count <= 6 * 1024 * 1024,
              let data = Data(base64Encoded: encoded), !data.isEmpty, data.count <= maxBytes,
              let language = payload["language"] as? String,
              let mime = payload["mime"] as? String else {
            answer(id, reply, ["error": "invalid"])
            return
        }
        let locales: [String]
        switch language {
        case "es": locales = ["es-AR", "es-ES", "es-MX"]
        case "en": locales = ["en-US", "en-GB"]
        case "ru": locales = ["ru-RU"]
        default:
            answer(id, reply, ["error": "invalid"]); return
        }
        let status = await withCheckedContinuation { (continuation: CheckedContinuation<SFSpeechRecognizerAuthorizationStatus, Never>) in
            SFSpeechRecognizer.requestAuthorization { continuation.resume(returning: $0) }
        }
        guard status == .authorized else {
            answer(id, reply, ["error": "speech-permission"])
            return
        }
        guard let recognizer = locales.compactMap({ SFSpeechRecognizer(locale: Locale(identifier: $0)) })
            .first(where: { $0.supportsOnDeviceRecognition && $0.isAvailable }) else {
            answer(id, reply, ["error": "unavailable"])
            return
        }
        let ext: String
        switch mime {
        case "audio/aac": ext = "aac"
        case "audio/mpeg", "audio/mp3": ext = "mp3"
        case "audio/wav", "audio/x-wav": ext = "wav"
        case "audio/mp4", "audio/m4a", "audio/x-m4a": ext = "m4a"
        default: answer(id, reply, ["error": "unavailable"]); return
        }
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("og-speech-" + UUID().uuidString + "." + ext)
        do {
            try data.write(to: url, options: [.atomic, .completeFileProtection])
            let job = SpeechJob(id: id, reply: reply, url: url, recognizer: recognizer)
            job.start()
        } catch {
            try? FileManager.default.removeItem(at: url)
            answer(id, reply, ["error": "unavailable"])
        }
    }
}

@MainActor
private final class SpeechJob {
    private let id: UInt64
    private var reply: VoiceToolsReply?
    private let url: URL
    private let recognizer: SFSpeechRecognizer
    private var task: SFSpeechRecognitionTask?
    init(id: UInt64, reply: @escaping VoiceToolsReply, url: URL, recognizer: SFSpeechRecognizer) {
        self.id = id; self.reply = reply; self.url = url; self.recognizer = recognizer
    }
    func start() {
        let request = SFSpeechURLRecognitionRequest(url: url)
        request.requiresOnDeviceRecognition = true
        request.shouldReportPartialResults = false
        task = recognizer.recognitionTask(with: request) { [self] result, error in
            let text = result?.isFinal == true ? result?.bestTranscription.formattedString : nil
            let failed = error != nil
            Task { @MainActor in
                if let text, !text.isEmpty { finish(["text": text]) }
                else if failed { finish(["error": "unavailable"]) }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 45) { [self] in
            finish(["error": "unavailable"])
        }
    }
    private func finish(_ result: [String: Any]) {
        guard let callback = reply else { return }
        reply = nil
        task?.cancel()
        task = nil
        try? FileManager.default.removeItem(at: url)
        answer(id, callback, result)
    }
}
