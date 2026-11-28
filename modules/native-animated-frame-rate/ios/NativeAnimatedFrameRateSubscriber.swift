import ExpoModulesCore
import ObjectiveC
import QuartzCore

/**
 Benchmark only. React Native's native driver creates its `CADisplayLink` with no preferred frame
 rate (`RCTNativeAnimatedNodesManager.mm`, `startAnimationLoopIfNeeded`). With the launch argument
 `-benchAnimatedFrameRate 120`, this subscriber wraps that method and asks the display link for up
 to 120 Hz, the same range that Reanimated's display link asks for. Without the argument, it does
 nothing.
 */
public class NativeAnimatedFrameRateSubscriber: ExpoAppDelegateSubscriber {
  public func application(
    _ application: UIApplication,
    didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil
  ) -> Bool {
    guard let value = UserDefaults.standard.string(forKey: "benchAnimatedFrameRate"),
          let maximum = Float(value), maximum > 60 else {
      return true
    }
    Self.requestFrameRate(CAFrameRateRange(minimum: 60, maximum: maximum, preferred: maximum))
    return true
  }

  private static func requestFrameRate(_ range: CAFrameRateRange) {
    let selector = NSSelectorFromString("startAnimationLoopIfNeeded")
    guard let managerClass = NSClassFromString("RCTNativeAnimatedNodesManager"),
          let method = class_getInstanceMethod(managerClass, selector) else {
      NSLog("[NativeAnimatedFrameRate] RCTNativeAnimatedNodesManager.startAnimationLoopIfNeeded not found")
      return
    }
    typealias Original = @convention(c) (AnyObject, Selector) -> Void
    let original = unsafeBitCast(method_getImplementation(method), to: Original.self)
    let replacement: @convention(block) (AnyObject) -> Void = { manager in
      original(manager, selector)
      // `_displayLink` is an instance variable; key-value coding reads it directly.
      if let displayLink = (manager as? NSObject)?.value(forKey: "displayLink") as? CADisplayLink {
        displayLink.preferredFrameRateRange = range
      }
    }
    method_setImplementation(method, imp_implementationWithBlock(replacement))
    NSLog("[NativeAnimatedFrameRate] native driver display link requests up to %.0f Hz", range.maximum)
  }
}
