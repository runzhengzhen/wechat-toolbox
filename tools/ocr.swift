import Foundation
import Vision
import AppKit
let paths=Array(CommandLine.arguments.dropFirst())
if paths.isEmpty {
 FileHandle.standardError.write("Usage: ocr IMAGE [IMAGE ...]\n".data(using:.utf8)!)
 exit(2)
}
var failures=0
for path in paths {
 do {
  let url=URL(fileURLWithPath:path)
  let request=VNRecognizeTextRequest(); request.recognitionLevel = .accurate; request.recognitionLanguages=["zh-Hans","en-US"]; request.usesLanguageCorrection=true
  try VNImageRequestHandler(url:url).perform([request])
  let texts=(request.results ?? []).compactMap{$0.topCandidates(1).first?.string}
  let candidates=(request.results ?? []).compactMap{$0.topCandidates(1).first}
  let mean=candidates.isEmpty ? Float(0) : candidates.reduce(Float(0)){$0+$1.confidence}/Float(candidates.count)
  let data=try JSONSerialization.data(withJSONObject:["path":path,"text":texts.joined(separator:"\n"),"machine_ocr":true,"mean_confidence":mean],options:[.sortedKeys,.withoutEscapingSlashes])
  print(String(data:data,encoding:.utf8)!)
 } catch {
  failures += 1
  let data=try! JSONSerialization.data(withJSONObject:["path":path,"error":"OCR failed","machine_ocr":true],options:[.sortedKeys,.withoutEscapingSlashes])
  print(String(data:data,encoding:.utf8)!)
 }
}

if failures > 0 { exit(1) }
