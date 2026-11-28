import { memo, useEffect, useMemo } from 'react';
import Animated, {
  cancelAnimation,
  Easing,
  interpolate,
  ReduceMotion,
  useAnimatedStyle,
  useSharedValue,
  withRepeat,
  withTiming,
} from 'react-native-reanimated';

import { ballStyle, type BallSpec } from './scene';

/**
 * Reanimated 4, with the same motion model as the core Animated version: each axis is a linear
 * timing from 0 to 1 that repeats forever, and `interpolate` turns progress into the bounce path.
 * The animations and the style mapper run on the UI thread; no JavaScript runs per frame.
 */
export const ReanimatedBall = memo(function ReanimatedBall({ ball }: { ball: BallSpec }) {
  const progressX = useSharedValue(0);
  const progressY = useSharedValue(0);

  useEffect(() => {
    progressX.set(repeatLinear(ball.x.durationMs));
    progressY.set(repeatLinear(ball.y.durationMs));
    return () => {
      cancelAnimation(progressX);
      cancelAnimation(progressY);
    };
  }, [ball, progressX, progressY]);

  const { x, y } = ball;
  const animatedStyle = useAnimatedStyle(() => ({
    transform: [
      { translateX: interpolate(progressX.get(), x.inputRange, x.outputRange) },
      { translateY: interpolate(progressY.get(), y.inputRange, y.outputRange) },
    ],
  }));

  const staticStyle = useMemo(() => ballStyle(ball), [ball]);

  return <Animated.View style={[staticStyle, animatedStyle]} />;
});

// This is a benchmark, so it ignores the system Reduce Motion setting. With the default
// (ReduceMotion.System), Reanimated stops these animations when Reduce Motion is on, but core
// Animated does not, and the two versions would no longer do the same work.
function repeatLinear(duration: number) {
  return withRepeat(
    withTiming(1, { duration, easing: Easing.linear, reduceMotion: ReduceMotion.Never }),
    -1,
    false,
    undefined,
    ReduceMotion.Never
  );
}
