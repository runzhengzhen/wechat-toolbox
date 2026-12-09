// Generate a local QR image for an explicitly supplied link or text.
import Foundation
import AppKit
import CoreImage

func fail(_ message: String) -> Never {
    FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
    exit(1)
}
let arguments = CommandLine.arguments
if arguments.count != 3 { fail("Usage: make_qr TEXT_OR_URL NEW_OUTPUT.png") }
let target = URL(fileURLWithPath: arguments[2]).standardizedFileURL
if FileManager.default.fileExists(atPath: target.path) { fail("Output already exists; choose a new file") }
if !FileManager.default.fileExists(atPath: target.deletingLastPathComponent().path) { fail("Output parent directory must exist") }
umask(0o077)
guard let filter = CIFilter(name: "CIQRCodeGenerator") else { fail("QR filter unavailable") }
filter.setValue(arguments[1].data(using: .utf8), forKey: "inputMessage")
filter.setValue("M", forKey: "inputCorrectionLevel")
guard let image = filter.outputImage?.transformed(by: CGAffineTransform(scaleX: 8, y: 8)) else { fail("Could not encode QR") }
let context = CIContext(options: [.useSoftwareRenderer: true])
guard let rendered = context.createCGImage(image, from: image.extent) else { fail("Image renderer unavailable in this environment") }
let bitmap = NSBitmapImageRep(cgImage: rendered)
guard let data = bitmap.representation(using: .png, properties: [:]) else { fail("Could not render QR") }
do { try data.write(to: target, options: .withoutOverwriting) }
catch { fail("Could not write output") }
print("Created local QR PNG; verify the decoded content before sharing")
