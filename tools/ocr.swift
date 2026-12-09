import Foundation
import Vision
import AppKit
let paths=Array(CommandLine.arguments.dropFirst())
for path in paths {
 do {
  let url=URL(fileURLWithPath:path)
  let request=VNRecognizeTextRequest(); request.recognitionLevel = .accurate; request.recognitionLanguages=["zh-Hans","en-US"]; request.usesLanguageCorrection=true
  try VNImageRequestHandler(url:url).perform([request])
  let texts=(request.results ?? []).compactMap{$0.topCandidates(1).first?.string}
  let data=try JSONSerialization.data(withJSONObject:["path":path,"text":texts.joined(separator:"\n")],options:[.sortedKeys,.withoutEscapingSlashes])
  print(String(data:data,encoding:.utf8)!)
 } catch {print("{\"error\":\"OCR failed\"}")}
}
