// Inspect native speech capabilities without requesting permission or reading audio.
import Foundation
import Speech

let requested = Array(CommandLine.arguments.dropFirst())
let locales = requested.isEmpty ? ["zh-CN", "en-US"] : requested
let rows: [[String: Any]] = locales.map { identifier in
    guard let recognizer = SFSpeechRecognizer(locale: Locale(identifier: identifier)) else {
        return ["locale": identifier, "recognizer_supported": false]
    }
    return ["locale": identifier, "recognizer_supported": true,
            "available": recognizer.isAvailable,
            "supports_on_device_recognition": recognizer.supportsOnDeviceRecognition]
}
let report: [String: Any] = [
    "authorization_status": SFSpeechRecognizer.authorizationStatus().rawValue,
    "locales": rows,
    "note": "Capability probe only; no authorization request, audio reading or transcription performed"
]
do {
    let data = try JSONSerialization.data(withJSONObject: report, options: [.prettyPrinted, .sortedKeys])
    FileHandle.standardOutput.write(data)
    print("")
} catch {
    FileHandle.standardError.write(Data("Could not encode capability report\n".utf8))
    exit(1)
}
