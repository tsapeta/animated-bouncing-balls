import { memo, useEffect, useMemo } from 'react';
import { Animated, Easing, useAnimatedValue } from 'react-native';

import { ballStyle, type BallSpec } from './scene';

/**
 * React Native core Animated with the native driver.
 *
 * Each axis is a linear timing from 0 to 1 that loops forever. Because the animation is a single
 * native-driven timing, `Animated.loop` hands the loop to native code (`_startNativeLoop`), so
 * no JavaScript runs per frame or per bounce. `interpolate` turns progress into the bounce path.
 */
export const AnimatedBall = memo(function AnimatedBall({ ball }: { ball: BallSpec }) {
  const progressX = useAnimatedValue(0);
  const progressY = useAnimatedValue(0);

  useEffect(() => {
    const loops = [loop(progressX, ball.x.durationMs), loop(progressY, ball.y.durationMs)];
    loops.forEach((animation) => animation.start());
    return () => loops.forEach((animation) => animation.stop());
  }, [ball, progressX, progressY]);

  const style = useMemo(
    () => [
      ballStyle(ball),
      {
        transform: [
          {
            translateX: progressX.interpolate({
              inputRange: ball.x.inputRange,
              outputRange: ball.x.outputRange,
            }),
          },
          {
            translateY: progressY.interpolate({
              inputRange: ball.y.inputRange,
              outputRange: ball.y.outputRange,
            }),
          },
        ],
      },
    ],
    [ball, progressX, progressY]
  );

  return <Animated.View style={style} />;
});

function loop(progress: Animated.Value, duration: number) {
  return Animated.loop(
    Animated.timing(progress, {
      toValue: 1,
      duration,
      easing: Easing.linear,
      useNativeDriver: true,
    })
  );
}
