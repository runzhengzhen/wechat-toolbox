import AppKit
import Vision
import CoreImage
let args = CommandLine.arguments
guard args.count == 2 else { fatalError("Pass a source image path") }
let folder = URL(fileURLWithPath: args[1]).deletingLastPathComponent()
let inputs = try FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil).filter { $0.lastPathComponent.hasSuffix("_source.png") }
for input in inputs {
let output = folder.appendingPathComponent(input.lastPathComponent.replacingOccurrences(of:"_source.png", with:"_cutout.png"))
let req = VNGeneratePersonSegmentationRequest()
req.qualityLevel = .accurate
req.outputPixelFormat = kCVPixelFormatType_OneComponent8
let handler = VNImageRequestHandler(url: input, options: [:])
try handler.perform([req])
guard let mask = req.results?.first?.pixelBuffer, let original = CIImage(contentsOf: input) else { fatalError("No mask") }
let maskImage = CIImage(cvPixelBuffer: mask)
let scaled = maskImage.transformed(by: CGAffineTransform(scaleX: original.extent.width / maskImage.extent.width, y: original.extent.height / maskImage.extent.height))
let clear = CIImage(color: CIColor(red: 0,green: 0,blue: 0,alpha: 0)).cropped(to: original.extent)
let result = original.applyingFilter("CIBlendWithMask", parameters: [kCIInputBackgroundImageKey: clear,kCIInputMaskImageKey: scaled])
let context = CIContext()
try context.writePNGRepresentation(of: result, to: output, format: .RGBA8, colorSpace: CGColorSpaceCreateDeviceRGB())
print(output.path)

}
