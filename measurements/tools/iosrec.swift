// Records the screen of a USB-connected iPhone, the same way QuickTime Player does.
// Usage: iosrec <output.mov> <seconds>
// Prints "START <unix time>" when recording starts, so the recording can be aligned with other
// measurements. Runs as a normal AppKit app, so macOS can show the camera permission prompt.
import AppKit
import AVFoundation
import CoreMediaIO

setbuf(stdout, nil)

final class Recorder: NSObject, NSApplicationDelegate, AVCaptureFileOutputRecordingDelegate {
  let output: URL
  let seconds: Double
  let session = AVCaptureSession()
  let movie = AVCaptureMovieFileOutput()

  init(output: URL, seconds: Double) {
    self.output = output
    self.seconds = seconds
  }

  func applicationDidFinishLaunching(_ notification: Notification) {
    NSApp.activate(ignoringOtherApps: true)
    print("camera authorization:", AVCaptureDevice.authorizationStatus(for: .video).rawValue)
    AVCaptureDevice.requestAccess(for: .video) { granted in
      print("camera access granted:", granted)
      DispatchQueue.main.async {
        if granted { self.prepare(attempt: 0) } else { exit(1) }
      }
    }
  }

  func prepare(attempt: Int) {
    var address = CMIOObjectPropertyAddress(
      mSelector: CMIOObjectPropertySelector(kCMIOHardwarePropertyAllowScreenCaptureDevices),
      mScope: CMIOObjectPropertyScope(kCMIOObjectPropertyScopeGlobal),
      mElement: CMIOObjectPropertyElement(kCMIOObjectPropertyElementMain))
    var allow: UInt32 = 1
    CMIOObjectSetPropertyData(
      CMIOObjectID(kCMIOObjectSystemObject), &address, 0, nil, UInt32(MemoryLayout<UInt32>.size), &allow)

    let discovery = AVCaptureDevice.DiscoverySession(
      deviceTypes: [.external], mediaType: .muxed, position: .unspecified)
    guard let device = discovery.devices.first(where: { $0.modelID == "iOS Device" }) else {
      if attempt > 50 {
        print("ERROR no iOS screen capture device found")
        exit(1)
      }
      DispatchQueue.main.asyncAfter(deadline: .now() + 0.2) { self.prepare(attempt: attempt + 1) }
      return
    }
    print("device:", device.localizedName)
    do {
      let input = try AVCaptureDeviceInput(device: device)
      session.addInput(input)
      session.addOutput(movie)
    } catch {
      print("ERROR input:", error.localizedDescription)
      exit(1)
    }
    session.startRunning()
    try? FileManager.default.removeItem(at: output)
    // Give the device a moment to start streaming frames.
    DispatchQueue.main.asyncAfter(deadline: .now() + 1.5) {
      self.movie.startRecording(to: self.output, recordingDelegate: self)
      DispatchQueue.main.asyncAfter(deadline: .now() + self.seconds) { self.movie.stopRecording() }
    }
  }

  func fileOutput(_ output: AVCaptureFileOutput, didStartRecordingTo fileURL: URL, from connections: [AVCaptureConnection]) {
    print(String(format: "START %.3f", Date().timeIntervalSince1970))
  }

  func fileOutput(_ output: AVCaptureFileOutput, didFinishRecordingTo outputFileURL: URL, from connections: [AVCaptureConnection], error: Error?) {
    if let error { print("finish error:", error.localizedDescription) }
    print(String(format: "STOP %.3f", Date().timeIntervalSince1970))
    session.stopRunning()
    exit(error == nil ? 0 : 1)
  }
}

let args = CommandLine.arguments
guard args.count >= 3, let seconds = Double(args[2]) else {
  print("usage: iosrec <output.mov> <seconds>")
  exit(2)
}
let app = NSApplication.shared
app.setActivationPolicy(.regular)
let recorder = Recorder(output: URL(fileURLWithPath: args[1]), seconds: seconds)
app.delegate = recorder
app.run()
