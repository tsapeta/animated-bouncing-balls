/**
 * Scene parameters, measured frame by frame from a reference screen recording (406 x 859 px):
 * - A burst of about 50 balls starts at the screen center every 4 s. There are 5 bursts (250 balls).
 * - Radius 12 to 25 px, speed 110 to 260 px/s, random direction, 6 colors.
 * - Straight lines, bounce off the screen edges. No gravity, no ball-to-ball collisions.
 *
 * Sizes and speeds scale with the screen width (406 px in the recording is the full screen width).
 * A fixed seed gives the same balls in both versions on the same device.
 */
export const SCENE = {
  referenceWidth: 406,
  burstSize: 50,
  burstCount: 5,
  burstIntervalMs: 4000,
  radius: [12, 25],
  speed: [110, 260],
  // Each axis needs a minimum speed, or its bounce period (and the Animated frame table) gets huge.
  minAxisSpeed: 20,
  seed: 20261126,
  background: '#F2F2F7',
  colors: ['#E24BB0', '#DD346F', '#1FECA4', '#2193AE', '#F4D478', '#9552DA'],
} as const;

/**
 * One axis of a ball's motion. `progress` goes from 0 to 1 once per bounce period and then
 * repeats. Interpolating `progress` with these ranges gives the position on the axis.
 */
export type AxisPath = {
  durationMs: number;
  inputRange: number[];
  outputRange: number[];
};

export type BallSpec = {
  id: number;
  color: string;
  size: number;
  x: AxisPath;
  y: AxisPath;
};

/**
 * Position over time for a ball that starts at `start`, moves at `velocity` (px/s), and bounces
 * between `min` and `max`. The motion is a triangle wave with period 2 * (max - min) / |velocity|.
 * The ranges put progress 0 (and 1) at the start point, with a breakpoint at each wall hit.
 */
export function axisPath(start: number, velocity: number, min: number, max: number): AxisPath {
  const span = max - min;
  const periodS = (2 * span) / Math.abs(velocity);

  // Triangle wave over one period: min at phase 0, max at phase 0.5, min again at phase 1.
  const wave = (phase: number) => {
    const u = phase - Math.floor(phase);
    return u <= 0.5 ? min + 2 * span * u : max - 2 * span * (u - 0.5);
  };
  const rising = (start - min) / (2 * span);
  const startPhase = velocity > 0 ? rising : 1 - rising;

  const wrap = (p: number) => p - Math.floor(p);
  const hitMax = wrap(0.5 - startPhase);
  const hitMin = wrap(1 - startPhase);
  const inner = [hitMax, hitMin].filter((p) => p > 1e-6 && p < 1 - 1e-6).sort((a, b) => a - b);
  const inputRange = [0, ...inner, 1];

  return {
    durationMs: periodS * 1000,
    inputRange,
    outputRange: inputRange.map((p) => wave(startPhase + p)),
  };
}

function mulberry32(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const lerp = (from: number, to: number, t: number) => from + (to - from) * t;

const atLeast = (value: number, minimum: number) =>
  (value < 0 ? -1 : 1) * Math.max(Math.abs(value), minimum);

/** All balls of the scene, in spawn order. Burst `n` is `balls.slice(n * burstSize, (n + 1) * burstSize)`. */
export function createBalls(width: number, height: number): BallSpec[] {
  const scale = width / SCENE.referenceWidth;
  const random = mulberry32(SCENE.seed);
  const balls: BallSpec[] = [];

  for (let id = 0; id < SCENE.burstSize * SCENE.burstCount; id++) {
    const radius = lerp(SCENE.radius[0], SCENE.radius[1], random()) * scale;
    const speed = lerp(SCENE.speed[0], SCENE.speed[1], random()) * scale;
    const angle = random() * 2 * Math.PI;
    const color = SCENE.colors[Math.floor(random() * SCENE.colors.length)];
    const size = radius * 2;
    const minAxisSpeed = SCENE.minAxisSpeed * scale;

    balls.push({
      id,
      color,
      size,
      x: axisPath(width / 2 - radius, atLeast(Math.cos(angle) * speed, minAxisSpeed), 0, width - size),
      y: axisPath(height / 2 - radius, atLeast(Math.sin(angle) * speed, minAxisSpeed), 0, height - size),
    });
  }
  return balls;
}

export function ballStyle(ball: BallSpec) {
  return {
    position: 'absolute' as const,
    left: 0,
    top: 0,
    width: ball.size,
    height: ball.size,
    borderRadius: ball.size / 2,
    backgroundColor: ball.color,
  };
}
