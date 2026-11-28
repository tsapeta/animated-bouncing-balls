import type { Answer, Result, Sources } from './app.contract.d.ts';
import { type AxisPath, createBalls } from './shared/scene.ts';

export const grants = '';

/**
 * One axis as a CSS animation: `keyframe` moves 1px over one bounce period, and the linear()
 * timing function's outputs are the positions in px, with a stop at each wall hit. This is the
 * same path the React Native versions interpolate (axisPath in the repo's src/scene.ts).
 */
function animation(keyframe: string, path: AxisPath): string {
  const stops = path.outputRange
    .map((position, i) => `${position.toFixed(2)} ${(path.inputRange[i] * 100).toFixed(4)}%`)
    .join(', ');
  return `${keyframe} ${path.durationMs.toFixed(1)}ms linear(${stops}) infinite`;
}

const sources: Sources = {
  makeBalls: ([width, height]): Result<'makeBalls'> =>
    createBalls(width, height).map((ball) => ({
      id: String(ball.id),
      color: ball.color,
      size: ball.size,
      x: animation('moveX', ball.x),
      y: animation('moveY', ball.y),
    })),
};
export const answer: Answer = (source, args, store, storage, native) =>
  sources[source](args, store, storage, native);
